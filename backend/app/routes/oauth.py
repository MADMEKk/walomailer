import secrets
from flask import Blueprint, jsonify, redirect, request, session, current_app
from app.integrations.gmail.authentication import get_authorization_url, exchange_code_for_credentials
from app.services.account_service import connect_or_update_account
from app.services.webhook_service import emit_webhook_event
from app.utils.auth_middleware import require_session_or_api_key
from app.exceptions import AuthenticationError

oauth_bp = Blueprint("oauth", __name__, url_prefix="/api/oauth")


def _get_redirect_uri() -> str:
    """If accessing from localhost or 127.0.0.1, always use localhost callback.
    Otherwise, fallback to configured OAUTH_REDIRECT_URI or the request host."""
    host = request.host.split(":")[0].lower()
    if host in ("localhost", "127.0.0.1"):
        scheme = "http"
        return f"{scheme}://{request.host}/api/oauth/callback"
    
    configured = current_app.config.get("OAUTH_REDIRECT_URI")
    if configured:
        return configured
    scheme = "https" if request.is_secure else "http"
    return f"{scheme}://{request.host}/api/oauth/callback"


@oauth_bp.route("/connect", methods=["GET"])
@require_session_or_api_key("write")
def connect():
    state = secrets.token_urlsafe(32)
    session["oauth_state"] = state
    session["oauth_redirect_uri"] = _get_redirect_uri()
    auth_url = get_authorization_url(state, redirect_uri=session["oauth_redirect_uri"])
    return jsonify({"authorization_url": auth_url})


@oauth_bp.route("/callback", methods=["GET"])
def callback():
    error = request.args.get("error")
    if error:
        return redirect(f"/accounts?oauth_error={error}")

    state = request.args.get("state", "")
    expected_state = session.pop("oauth_state", None)
    if not expected_state or not secrets.compare_digest(state, expected_state):
        raise AuthenticationError("Invalid OAuth state parameter (CSRF check failed).")

    redirect_uri = session.pop("oauth_redirect_uri", _get_redirect_uri())
    code = request.args.get("code", "")
    creds = exchange_code_for_credentials(code, state, redirect_uri=redirect_uri)
    account = connect_or_update_account(creds, actor=session.get("username", "admin"))
    emit_webhook_event("account.connected", account.id, "connected", {"email": account.email})
    return redirect(f"/accounts?connected={account.email}")
