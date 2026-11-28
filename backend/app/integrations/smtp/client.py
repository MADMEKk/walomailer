import smtplib
import uuid
from email.message import EmailMessage as StdEmailMessage
from email.utils import make_msgid
from app.models import GmailAccount
from app.utils.crypto import decrypt_secret
from app.exceptions import GmailAPIError, AuthenticationError


class SMTPClient:
    """Reusable SMTP client for custom domain email accounts (e.g. LWS.fr)."""

    def __init__(self, account: GmailAccount):
        self.account = account

    def _connect(self):
        host = self.account.smtp_host or ""
        port = self.account.smtp_port or 465
        username = self.account.smtp_username or self.account.email
        password = decrypt_secret(self.account.encrypted_smtp_password or "")

        if not host or not password:
            raise AuthenticationError(f"SMTP host or password missing for {self.account.email}.")

        try:
            if port == 465:
                server = smtplib.SMTP_SSL(host, port, timeout=15)
            else:
                server = smtplib.SMTP(host, port, timeout=15)
                if self.account.smtp_use_tls:
                    server.starttls()
            server.login(username, password)
            return server
        except smtplib.SMTPAuthenticationError as exc:
            raise AuthenticationError(f"SMTP authentication failed for {self.account.email}: {exc}") from exc
        except Exception as exc:
            raise GmailAPIError(f"SMTP connection error for {self.account.email}: {exc}") from exc

    def test_connection(self) -> dict:
        server = self._connect()
        server.quit()
        return {"email": self.account.email, "provider": "smtp", "status": "ok"}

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
        # Build "Display Name <email>" From header when a display name is set
        from_addr = (
            f"{self.account.display_name} <{self.account.email}>"
            if self.account.display_name
            else self.account.email
        )
        msg = StdEmailMessage()
        msg["From"] = from_addr
        msg["To"] = to_email
        msg["Subject"] = subject
        msg_id = make_msgid()
        msg["Message-ID"] = msg_id
        if reply_to:
            msg["Reply-To"] = reply_to
        if list_unsubscribe:
            # RFC 2369 — helps spam filters recognize legitimate bulk mail
            msg["List-Unsubscribe"] = list_unsubscribe
            msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        for hdr_key, hdr_val in (extra_headers or {}).items():
            if hdr_val:
                msg[hdr_key] = hdr_val
        if cc_emails:
            msg["Cc"] = ", ".join(cc_emails)
        if bcc_emails:
            msg["Bcc"] = ", ".join(bcc_emails)

        if body_text and body_html:
            msg.set_content(body_text)
            msg.add_alternative(body_html, subtype="html")
        elif body_html:
            # Always include a plain-text alternative — missing plaintext raises spam score
            import re as _re
            plain_fallback = _re.sub(r"<[^>]+>", "", body_html).strip()
            msg.set_content(plain_fallback or body_html)
            msg.add_alternative(body_html, subtype="html")
        else:
            msg.set_content(body_text or "")

        server = self._connect()
        try:
            server.send_message(msg)
            return msg_id or str(uuid.uuid4())
        except Exception as exc:
            raise GmailAPIError(f"SMTP send failed for {self.account.email}: {exc}") from exc
        finally:
            server.quit()
