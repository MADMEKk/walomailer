import hashlib
import hmac
import secrets
import bleach

ALLOWED_HTML_TAGS = [
    "a", "abbr", "acronym", "b", "blockquote", "br", "code", "div", "em",
    "h1", "h2", "h3", "h4", "h5", "h6", "hr", "i", "img", "li", "ol", "p",
    "pre", "span", "strong", "table", "tbody", "td", "th", "thead", "tr", "u", "ul",
]
ALLOWED_HTML_ATTRS = {
    "*": ["style", "class"],
    "a": ["href", "title", "target", "rel"],
    "img": ["src", "alt", "width", "height"],
    "td": ["colspan", "rowspan", "align"],
    "th": ["colspan", "rowspan", "align"],
}


def sanitize_html(html_content: str) -> str:
    """Sanitize HTML email content to strip unsafe scripts/handlers."""
    if not html_content:
        return ""
    return bleach.clean(
        html_content,
        tags=ALLOWED_HTML_TAGS,
        attributes=ALLOWED_HTML_ATTRS,
        strip=True,
    )


def sanitize_csv_cell(value: str | None) -> str:
    """Prevent CSV formula injection by prefixing dangerous leading characters."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def hash_api_key(raw_key: str) -> str:
    """Hash an API key using SHA-256 for secure storage."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Generate a new API key, returning (raw_key, key_prefix, key_hash)."""
    raw_key = f"gm_{secrets.token_urlsafe(32)}"
    prefix = raw_key[:10]
    return raw_key, prefix, hash_api_key(raw_key)


def sign_webhook_payload(secret: str, payload_bytes: bytes) -> str:
    """Compute HMAC-SHA256 signature for outgoing webhook payloads."""
    return hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
