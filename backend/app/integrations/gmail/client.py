from datetime import timezone
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from app.extensions import db
from app.models import GmailAccount
from app.utils.crypto import decrypt_secret, encrypt_secret
from app.integrations.gmail.authentication import build_credentials, refresh_if_needed
from app.integrations.gmail.message_builder import build_mime_message
from app.exceptions import (
    AccountDisconnectedError,
    AuthenticationError,
    GmailAPIError,
    QuotaExceededError,
)


class GmailClient:
    """Reusable Gmail API client for a specific GmailAccount."""

    def __init__(self, account: GmailAccount):
        self.account = account

    def _get_credentials(self, allow_recovery: bool = False):
        cred = self.account.credential
        if not cred or (not cred.is_valid and not (allow_recovery and cred.encrypted_refresh_token)):
            raise AccountDisconnectedError(
                f"Account {self.account.email} is disconnected or has invalid credentials."
            )
        refresh_token = decrypt_secret(cred.encrypted_refresh_token)
        access_token = decrypt_secret(cred.encrypted_access_token) if cred.encrypted_access_token else None
        creds = build_credentials(
            refresh_token=refresh_token,
            access_token=access_token,
            token_expiry=cred.token_expiry,
            scopes=cred.scopes,
        )
        try:
            if refresh_if_needed(creds):
                cred.encrypted_access_token = encrypt_secret(creds.token or "")
                if creds.expiry:
                    cred.token_expiry = creds.expiry.replace(tzinfo=timezone.utc)
                db.session.commit()
        except AuthenticationError as exc:
            cred.is_valid = False
            self.account.connection_status = "revoked"
            self.account.last_error = str(exc)
            db.session.commit()
            raise
        return creds

    def send_message(
        self,
        to_email: str,
        subject: str,
        body_text: str | None = None,
        body_html: str | None = None,
        cc_emails: list[str] | None = None,
        bcc_emails: list[str] | None = None,
        attachments: list[dict] | None = None,
        reply_to: str | None = None,
        list_unsubscribe: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> str:
        """Send an email via the official Gmail API and return the Gmail message ID."""
        creds = self._get_credentials()
        service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        raw_payload = build_mime_message(
            sender_email=self.account.email,
            to_email=to_email,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
            cc_emails=cc_emails,
            bcc_emails=bcc_emails,
            attachments=attachments,
            sender_display_name=self.account.display_name or None,
            reply_to=reply_to,
            list_unsubscribe=list_unsubscribe,
            extra_headers=extra_headers,
        )
        try:
            result = service.users().messages().send(userId="me", body=raw_payload).execute()
            return result.get("id", "")
        except HttpError as exc:
            status = exc.resp.status if exc.resp else 500
            detail = str(exc)
            if status in (403, 429) and ("quota" in detail.lower() or "rate" in detail.lower() or status == 429):
                raise QuotaExceededError(f"Gmail quota/rate limit reached for {self.account.email}: {detail}") from exc
            if status == 401:
                self.account.connection_status = "revoked"
                if self.account.credential:
                    self.account.credential.is_valid = False
                db.session.commit()
                raise AuthenticationError(f"Gmail authorization revoked for {self.account.email}.") from exc
            raise GmailAPIError(f"Gmail API error ({status}): {detail}") from exc

    def rescue_spam_inbox(self, search_subject_keywords: list[str] | None = None, max_rescue: int = 20) -> int:
        """Find warmup emails stuck in spam, move them to inbox, and return count rescued.

        This is the core mechanism that makes warmup work: Gmail's algorithm learns
        'this sender is trusted' when messages are actively pulled OUT of spam.
        """
        creds = self._get_credentials()
        service = build("gmail", "v1", credentials=creds, cache_discovery=False)

        # Search spam folder for warmup-candidate emails
        query = "in:spam"
        if search_subject_keywords:
            subject_q = " OR ".join(f'subject:"{kw}"' for kw in search_subject_keywords)
            query = f"in:spam ({subject_q})"

        try:
            result = service.users().messages().list(
                userId="me", q=query, maxResults=max_rescue
            ).execute()
        except HttpError as exc:
            status = getattr(exc.resp, "status", "unknown")
            raise GmailAPIError(f"Gmail spam scan failed ({status}): {exc}") from exc

        messages = result.get("messages", [])
        rescued = 0
        for msg_ref in messages:
            try:
                # Remove SPAM label, add INBOX + IMPORTANT — signals active engagement
                service.users().messages().modify(
                    userId="me",
                    id=msg_ref["id"],
                    body={"removeLabelIds": ["SPAM"], "addLabelIds": ["INBOX", "IMPORTANT"]},
                ).execute()
                rescued += 1
            except HttpError:
                continue
        return rescued

    def test_connection(self) -> dict:
        """Verify credentials by refreshing if needed and fetching userinfo."""
        creds = self._get_credentials(allow_recovery=True)
        oauth2 = build("oauth2", "v2", credentials=creds, cache_discovery=False)
        info = oauth2.userinfo().get().execute()
        if self.account.credential and not self.account.credential.is_valid:
            self.account.credential.is_valid = True
        self.account.connection_status = "connected"
        self.account.last_error = None
        db.session.commit()
        return {
            "email": info.get("email"),
            "name": info.get("name"),
            "picture": info.get("picture"),
            "verified_email": info.get("verified_email", True),
        }
