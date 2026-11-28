import json
import os
from datetime import datetime, timezone
from google.auth.exceptions import RefreshError, TransportError
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import Flow
from requests.exceptions import RequestException
from flask import current_app
from app.exceptions import ValidationError, AuthenticationError, GmailAPIError

# Minimum required scopes for sending, spam rescue (gmail.modify), and identifying the Gmail profile
GMAIL_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
]


def _client_config() -> dict:
    client_id = current_app.config.get("GOOGLE_CLIENT_ID") or os.getenv("GOOGLE_CLIENT_ID", "")
    client_secret = current_app.config.get("GOOGLE_CLIENT_SECRET") or os.getenv("GOOGLE_CLIENT_SECRET", "")
    redirect_uri = current_app.config.get("OAUTH_REDIRECT_URI") or os.getenv(
        "OAUTH_REDIRECT_URI", "http://localhost:5000/api/oauth/callback"
    )
    if not client_id or not client_secret:
        raise ValidationError(
            "Google OAuth client credentials are not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env."
        )
    return {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [redirect_uri],
        }
    }


def create_oauth_flow(state: str | None = None, redirect_uri: str | None = None) -> Flow:
    """Create a Google OAuth 2.0 Web Application Flow."""
    uri = redirect_uri or current_app.config.get("OAUTH_REDIRECT_URI") or os.getenv(
        "OAUTH_REDIRECT_URI", "http://localhost:5000/api/oauth/callback"
    )
    flow = Flow.from_client_config(
        _client_config(),
        scopes=GMAIL_SCOPES,
        state=state,
    )
    flow.redirect_uri = uri
    return flow


def get_authorization_url(state: str, redirect_uri: str | None = None) -> str:
    """Generate the Google OAuth 2.0 authorization URL requesting offline access."""
    flow = create_oauth_flow(state=state, redirect_uri=redirect_uri)
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    return auth_url


def exchange_code_for_credentials(code: str, state: str, redirect_uri: str | None = None) -> Credentials:
    """Exchange the authorization code for OAuth credentials."""
    flow = create_oauth_flow(state=state, redirect_uri=redirect_uri)
    try:
        flow.fetch_token(code=code)
    except Exception as exc:
        raise AuthenticationError(f"Failed to exchange OAuth authorization code: {exc}") from exc
    return flow.credentials


def build_credentials(
    refresh_token: str,
    access_token: str | None = None,
    token_expiry: datetime | None = None,
    scopes: list[str] | None = None,
) -> Credentials:
    """Reconstruct google.oauth2.credentials.Credentials from stored tokens."""
    cfg = _client_config()["web"]
    expiry_naive = token_expiry.replace(tzinfo=None) if token_expiry and token_expiry.tzinfo else token_expiry
    return Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri=cfg["token_uri"],
        client_id=cfg["client_id"],
        client_secret=cfg["client_secret"],
        scopes=scopes or GMAIL_SCOPES,
        expiry=expiry_naive,
    )


def _is_transient_refresh_error(exc: Exception) -> bool:
    """Return True if the refresh exception is a transient network/DNS/server issue."""
    if isinstance(exc, (TransportError, RequestException, OSError, TimeoutError)):
        return True
    msg = str(exc).lower()
    transient_markers = (
        "nameresolutionerror",
        "getaddrinfo failed",
        "max retries exceeded",
        "connectionerror",
        "timed out",
        "temporarily_unavailable",
        "temporary failure",
    )
    return any(marker in msg for marker in transient_markers)


def refresh_if_needed(creds: Credentials) -> bool:
    """Refresh credentials if expired or missing access token. Returns True if refreshed."""
    if creds.valid and creds.token:
        return False
    if not creds.refresh_token:
        raise AuthenticationError("No refresh token available; account must be reauthorized.")
    try:
        creds.refresh(Request())
        return True
    except RefreshError as exc:
        if _is_transient_refresh_error(exc):
            raise GmailAPIError(f"Temporary network error during token refresh: {exc}") from exc
        raise AuthenticationError(f"Token refresh failed (possibly revoked): {exc}") from exc
    except Exception as exc:
        if _is_transient_refresh_error(exc):
            raise GmailAPIError(f"Temporary network error during token refresh: {exc}") from exc
        raise AuthenticationError(f"Token refresh failed (possibly revoked): {exc}") from exc
