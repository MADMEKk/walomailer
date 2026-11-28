import re
from app.extensions import db
from app.models import EmailTemplate, Contact
from app.utils.security import sanitize_html
from app.exceptions import NotFoundError, ValidationError

VAR_PATTERN = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")


def extract_variables(*texts: str | None) -> list[str]:
    found: set[str] = set()
    for text in texts:
        if text:
            found.update(VAR_PATTERN.findall(text))
    return sorted(found)


def render_template_text(text: str | None, context: dict[str, str]) -> str | None:
    if text is None:
        return None

    def _replace(match: re.Match) -> str:
        key = match.group(1)
        return str(context.get(key, ""))

    return VAR_PATTERN.sub(_replace, text)


def build_contact_context(contact: Contact) -> dict[str, str]:
    ctx = {
        "email": contact.email or "",
        "first_name": contact.first_name or "",
        "last_name": contact.last_name or "",
        "company": contact.company or "",
    }
    for k, v in (contact.custom_fields or {}).items():
        ctx[k] = str(v) if v is not None else ""
    return ctx


def create_template(data: dict) -> EmailTemplate:
    name = (data.get("name") or "").strip()
    subject = (data.get("subject") or "").strip()
    if not name or not subject:
        raise ValidationError("Template name and subject are required.")
    body_html = sanitize_html(data.get("body_html") or "") if data.get("body_html") else None
    body_text = data.get("body_text")
    variables = extract_variables(subject, body_html, body_text)
    tpl = EmailTemplate(
        name=name,
        subject=subject,
        body_html=body_html,
        body_text=body_text,
        variables=variables,
    )
    db.session.add(tpl)
    db.session.commit()
    return tpl


def update_template(template_id: int, data: dict) -> EmailTemplate:
    tpl = get_template_by_id(template_id)
    if "name" in data and data["name"]:
        tpl.name = data["name"].strip()
    if "subject" in data and data["subject"]:
        tpl.subject = data["subject"].strip()
    if "body_html" in data:
        tpl.body_html = sanitize_html(data["body_html"] or "") if data["body_html"] else None
    if "body_text" in data:
        tpl.body_text = data["body_text"]
    tpl.variables = extract_variables(tpl.subject, tpl.body_html, tpl.body_text)
    db.session.commit()
    return tpl


def duplicate_template(template_id: int) -> EmailTemplate:
    orig = get_template_by_id(template_id)
    return create_template(
        {
            "name": f"{orig.name} (Copy)",
            "subject": orig.subject,
            "body_html": orig.body_html,
            "body_text": orig.body_text,
        }
    )


def get_template_by_id(template_id: int) -> EmailTemplate:
    tpl = db.session.get(EmailTemplate, template_id)
    if not tpl:
        raise NotFoundError(f"Template {template_id} not found.")
    return tpl


def seed_default_templates() -> None:
    if EmailTemplate.query.count() > 0:
        return
    defaults = [
        {
            "name": "Welcome & Introduction",
            "subject": "Hello {{first_name}}, welcome to {{company}}!",
            "body_text": "Hi {{first_name}},\n\nThank you for connecting with us. Let us know if you have any questions.\n\nBest regards,",
            "body_html": "<p>Hi {{first_name}},</p><p>Thank you for connecting with us. Let us know if you have any questions.</p><p>Best regards,</p>",
        },
        {
            "name": "Quick Follow-Up",
            "subject": "Following up, {{first_name}}",
            "body_text": "Hi {{first_name}},\n\nI wanted to follow up on my previous note regarding {{company}}.\n\nBest,",
            "body_html": "<p>Hi {{first_name}},</p><p>I wanted to follow up on my previous note regarding <strong>{{company}}</strong>.</p><p>Best,</p>",
        },
    ]
    for item in defaults:
        create_template(item)
