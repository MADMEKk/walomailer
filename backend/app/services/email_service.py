from datetime import datetime, timezone
from app.extensions import db
from app.models import EmailMessage, SendingJob, SendingAttempt, GmailAccount
from app.integrations.gmail.client import GmailClient
from app.integrations.smtp.client import SMTPClient
from app.services.account_service import get_account_by_id, get_eligible_accounts, reset_daily_counter_if_needed
from app.services.contact_service import validate_email
from app.utils.security import sanitize_html
from app.exceptions import (
    AccountDisconnectedError,
    AuthenticationError,
    GmailAPIError,
    NotFoundError,
    QuotaExceededError,
    ValidationError,
)


def create_message_and_job(
    to_email: str,
    subject: str,
    body_text: str | None = None,
    body_html: str | None = None,
    account_id: int | None = None,
    cc_emails: list[str] | None = None,
    bcc_emails: list[str] | None = None,
    attachments: list[dict] | None = None,
    campaign_id: int | None = None,
    scheduled_at: datetime | None = None,
    as_draft: bool = False,
    approval_required: bool = False,
    idempotency_key: str | None = None,
) -> tuple[EmailMessage, SendingJob | None]:
    """Unified email creation used by Composer, Campaigns, Scheduler, and n8n API."""
    if idempotency_key:
        existing = EmailMessage.query.filter_by(idempotency_key=idempotency_key).first()
        if existing:
            job = SendingJob.query.filter_by(message_id=existing.id).first()
            return existing, job

    clean_to = validate_email(to_email)
    if not subject or not subject.strip():
        raise ValidationError("Email subject is required.")
    if not body_text and not body_html:
        raise ValidationError("Email body (text or HTML) is required.")

    clean_html = sanitize_html(body_html) if body_html else None

    if account_id is not None:
        acc = get_account_by_id(account_id)
        if not as_draft and (acc.connection_status != "connected" or not acc.is_enabled):
            raise AccountDisconnectedError(f"Account {acc.email} is not connected or enabled.")
    elif not as_draft and not approval_required:
        eligible = get_eligible_accounts()
        if not eligible:
            raise ValidationError("No eligible connected Gmail accounts available for sending.")
        account_id = eligible[0].id

    status = "draft" if as_draft else ("pending_approval" if approval_required else "queued")
    msg = EmailMessage(
        campaign_id=campaign_id,
        account_id=account_id,
        to_email=clean_to,
        cc_emails=cc_emails or [],
        bcc_emails=bcc_emails or [],
        subject=subject.strip(),
        body_text=body_text,
        body_html=clean_html,
        attachments=attachments or [],
        status=status,
        approval_required=approval_required,
        idempotency_key=idempotency_key,
    )
    db.session.add(msg)
    db.session.flush()

    job = None
    if status == "queued":
        job = SendingJob(
            message_id=msg.id,
            account_id=account_id,
            campaign_id=campaign_id,
            status="pending",
            scheduled_at=scheduled_at or datetime.now(timezone.utc),
        )
        db.session.add(job)

    db.session.commit()
    return msg, job


def approve_and_queue_message(message_id: int, approved_by: str = "admin") -> SendingJob:
    msg = db.session.get(EmailMessage, message_id)
    if not msg:
        raise NotFoundError(f"Message {message_id} not found.")
    if msg.status not in ("draft", "pending_approval"):
        raise ValidationError(f"Message {message_id} cannot be approved from status '{msg.status}'.")

    if not msg.account_id:
        eligible = get_eligible_accounts()
        if not eligible:
            raise ValidationError("No eligible Gmail accounts available.")
        msg.account_id = eligible[0].id

    msg.status = "queued"
    msg.approved_by = approved_by
    job = SendingJob(
        message_id=msg.id,
        account_id=msg.account_id,
        campaign_id=msg.campaign_id,
        status="pending",
        scheduled_at=datetime.now(timezone.utc),
    )
    db.session.add(job)
    db.session.commit()
    return job


def execute_sending_job(job: SendingJob) -> bool:
    """Execute a single SendingJob via GmailClient. Returns True on success."""
    msg = job.message
    account = db.session.get(GmailAccount, job.account_id) if job.account_id else None
    if not account or account.connection_status != "connected" or not account.is_enabled:
        job.status = "paused"
        job.last_error = "Assigned account is disconnected or disabled."
        db.session.commit()
        return False

    reset_daily_counter_if_needed(account)
    if account.daily_sent_count >= account.daily_target:
        job.status = "paused"
        job.last_error = "Account daily operational target reached."
        db.session.commit()
        return False

    now = datetime.now(timezone.utc)
    job.status = "processing"
    job.started_at = now
    msg.status = "sending"
    db.session.commit()

    client = SMTPClient(account) if account.provider == "smtp" else GmailClient(account)
    attempt_num = job.retry_count + 1

    # Build List-Unsubscribe using the sender's email so recipients can opt-out.
    # This header is required by Gmail/Yahoo bulk-sender guidelines (2024).
    unsubscribe_header = f"<mailto:{account.email}?subject=Unsubscribe>"

    try:
        gmail_id = client.send_message(
            to_email=msg.to_email,
            subject=msg.subject,
            body_text=msg.body_text,
            body_html=msg.body_html,
            cc_emails=msg.cc_emails,
            bcc_emails=msg.bcc_emails,
            attachments=msg.attachments,
            reply_to=account.email,          # explicit Reply-To keeps threads clean
            list_unsubscribe=unsubscribe_header,
        )
        attempt = SendingAttempt(
            job_id=job.id,
            attempt_number=attempt_num,
            status="success",
            gmail_message_id=gmail_id,
        )
        db.session.add(attempt)
        job.status = "completed"
        job.completed_at = datetime.now(timezone.utc)
        job.last_error = None
        msg.status = "submitted"
        msg.gmail_message_id = gmail_id
        account.daily_sent_count += 1
        account.last_sent_at = datetime.now(timezone.utc)
        db.session.commit()
        return True
    except QuotaExceededError as exc:
        db.session.add(
            SendingAttempt(
                job_id=job.id,
                attempt_number=attempt_num,
                status="temporary_error",
                error_message=str(exc),
            )
        )
        job.status = "paused"
        job.last_error = str(exc)
        account.last_error = str(exc)
        db.session.commit()
        return False
    except (AccountDisconnectedError, AuthenticationError) as exc:
        db.session.add(
            SendingAttempt(
                job_id=job.id,
                attempt_number=attempt_num,
                status="permanent_error",
                error_message=str(exc),
            )
        )
        job.status = "failed"
        job.last_error = str(exc)
        msg.status = "failed"
        db.session.commit()
        return False
    except GmailAPIError as exc:
        db.session.add(
            SendingAttempt(
                job_id=job.id,
                attempt_number=attempt_num,
                status="temporary_error",
                error_message=str(exc),
            )
        )
        job.retry_count += 1
        job.last_error = str(exc)
        if job.retry_count >= job.max_retries:
            job.status = "failed"
            msg.status = "failed"
        else:
            job.status = "pending"
        db.session.commit()
        return False
