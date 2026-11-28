import base64
import mimetypes
import os
from email.message import EmailMessage as StdEmailMessage
from email.utils import make_msgid


def build_mime_message(
    sender_email: str,
    to_email: str,
    subject: str,
    body_text: str | None = None,
    body_html: str | None = None,
    cc_emails: list[str] | None = None,
    bcc_emails: list[str] | None = None,
    attachments: list[dict] | None = None,
    sender_display_name: str | None = None,
    reply_to: str | None = None,
    list_unsubscribe: str | None = None,
    extra_headers: dict[str, str] | None = None,
) -> dict:
    """Build a base64url-encoded Gmail API raw message payload.

    Extra headers (reply_to, list_unsubscribe, sender_display_name) improve
    deliverability: they signal to spam filters that this is legitimate bulk mail.
    """
    import re as _re

    # "Display Name <email>" improves recognition and trust
    from_addr = f"{sender_display_name} <{sender_email}>" if sender_display_name else sender_email

    msg = StdEmailMessage()
    msg["From"] = from_addr
    msg["To"] = to_email
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid()

    if reply_to:
        msg["Reply-To"] = reply_to
    if list_unsubscribe:
        # RFC 2369 — required by Gmail/Yahoo bulk-sender guidelines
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
        plain_fallback = _re.sub(r"<[^>]+>", "", body_html).strip()
        msg.set_content(plain_fallback or body_html)
        msg.add_alternative(body_html, subtype="html")
    else:
        msg.set_content(body_text or "")

    for att in attachments or []:
        path = att.get("path")
        filename = att.get("filename") or (os.path.basename(path) if path else "attachment")
        if path and os.path.isfile(path):
            ctype, _ = mimetypes.guess_type(path)
            maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
            with open(path, "rb") as f:
                msg.add_attachment(
                    f.read(),
                    maintype=maintype,
                    subtype=subtype,
                    filename=filename,
                )

    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
    return {"raw": raw}
