from datetime import date, datetime, timezone
from googleapiclient.discovery import build
from app.extensions import db
from app.models import GmailAccount, OAuthCredential, SendingJob
from app.utils.crypto import encrypt_secret
from app.integrations.gmail.client import GmailClient
from app.integrations.smtp.client import SMTPClient
from app.services.auth_service import log_audit
from app.exceptions import NotFoundError, ValidationError


def connect_or_update_account(creds, actor: str = "admin") -> GmailAccount:
    """Fetch Google userinfo and create/update GmailAccount + encrypted OAuthCredential."""
    oauth2 = build("oauth2", "v2", credentials=creds, cache_discovery=False)
    info = oauth2.userinfo().get().execute()
    email = info.get("email")
    if not email:
        raise ValidationError("Could not retrieve email address from Google OAuth.")

    now = datetime.now(timezone.utc)
    account = GmailAccount.query.filter_by(email=email).first()
    if not account:
        account = GmailAccount(email=email)
        db.session.add(account)

    account.display_name = info.get("name") or email
    account.profile_picture = info.get("picture")
    account.connection_status = "connected"
    account.last_auth_at = now
    account.last_error = None
    db.session.flush()

    cred = account.credential
    if not cred:
        cred = OAuthCredential(account_id=account.id, encrypted_refresh_token="")
        db.session.add(cred)

    if creds.refresh_token:
        cred.encrypted_refresh_token = encrypt_secret(creds.refresh_token)
    cred.encrypted_access_token = encrypt_secret(creds.token or "")
    if creds.expiry:
        cred.token_expiry = creds.expiry.replace(tzinfo=timezone.utc)
    cred.scopes = list(creds.scopes or [])
    cred.is_valid = True

    db.session.commit()
    log_audit("account.connected", actor=actor, resource_type="gmail_account", resource_id=account.id, details=email)
    return account


def get_account_by_id(account_id: int) -> GmailAccount:
    account = db.session.get(GmailAccount, account_id)
    if not account:
        raise NotFoundError(f"Gmail account {account_id} not found.")
    return account


def list_accounts_with_counts() -> list[dict]:
    accounts = GmailAccount.query.order_by(GmailAccount.id.asc()).all()
    result = []
    for acc in accounts:
        pending = SendingJob.query.filter_by(account_id=acc.id, status="pending").count()
        failed = SendingJob.query.filter_by(account_id=acc.id, status="failed").count()
        result.append(acc.to_dict(pending_jobs=pending, failed_jobs=failed))
    return result


def disconnect_account(account_id: int, actor: str = "admin") -> GmailAccount:
    account = get_account_by_id(account_id)
    account.connection_status = "disconnected"
    account.is_enabled = False
    if account.credential:
        account.credential.is_valid = False
        account.credential.encrypted_refresh_token = ""
        account.credential.encrypted_access_token = ""
    db.session.commit()
    log_audit("account.disconnected", actor=actor, resource_type="gmail_account", resource_id=account.id, details=account.email)
    return account


def test_account_connection(account_id: int) -> dict:
    account = get_account_by_id(account_id)
    client = SMTPClient(account) if account.provider == "smtp" else GmailClient(account)
    info = client.test_connection()
    account.connection_status = "connected"
    account.last_error = None
    db.session.commit()
    return {"status": "ok", "account": account.to_dict(), "userinfo": info}


def add_smtp_account(data: dict, actor: str = "admin") -> GmailAccount:
    email = (data.get("email") or "").strip().lower()
    host = (data.get("smtp_host") or "").strip()
    port = int(data.get("smtp_port") or 465)
    username = (data.get("smtp_username") or email).strip()
    password = data.get("smtp_password") or ""
    if not email or not host or not password:
        raise ValidationError("Email, SMTP host, and password are required.")

    account = GmailAccount.query.filter_by(email=email).first()
    if not account:
        account = GmailAccount(email=email)
        db.session.add(account)

    account.provider = "smtp"
    account.display_name = data.get("display_name") or email
    account.smtp_host = host
    account.smtp_port = port
    account.smtp_username = username
    account.smtp_use_tls = bool(data.get("smtp_use_tls", True))
    account.encrypted_smtp_password = encrypt_secret(password)
    account.connection_status = "connected"
    account.is_enabled = True
    account.last_error = None
    db.session.commit()
    log_audit("account.smtp_added", actor=actor, resource_type="gmail_account", resource_id=account.id, details=email)
    return account


def set_account_enabled(account_id: int, enabled: bool, actor: str = "admin") -> GmailAccount:
    account = get_account_by_id(account_id)
    account.is_enabled = enabled
    db.session.commit()
    action = "account.enabled" if enabled else "account.disabled"
    log_audit(action, actor=actor, resource_type="gmail_account", resource_id=account.id, details=account.email)
    return account


def update_account_settings(account_id: int, data: dict) -> GmailAccount:
    account = get_account_by_id(account_id)
    for field in (
        "daily_target",
        "max_concurrent_jobs",
        "min_delay_seconds",
        "working_hours_start",
        "working_hours_end",
        "timezone",
        "is_enabled",
    ):
        if field in data and data[field] is not None:
            setattr(account, field, data[field])
    db.session.commit()
    return account


def reset_daily_counter_if_needed(account: GmailAccount) -> None:
    today = date.today()
    if account.daily_counter_date != today:
        account.daily_counter_date = today
        account.daily_sent_count = 0
        db.session.commit()


def get_eligible_accounts(account_ids: list[int] | None = None) -> list[GmailAccount]:
    """Return connected, enabled accounts that have remaining daily target capacity."""
    query = GmailAccount.query.filter_by(connection_status="connected", is_enabled=True)
    if account_ids:
        query = query.filter(GmailAccount.id.in_(account_ids))
    eligible = []
    for acc in query.order_by(GmailAccount.id.asc()).all():
        reset_daily_counter_if_needed(acc)
        if acc.daily_sent_count < acc.daily_target:
            eligible.append(acc)
    return eligible
