import csv
import io
import re
from app.extensions import db
from app.models import Contact, ContactGroup, ContactGroupMember
from app.utils.security import sanitize_csv_cell
from app.utils.lead_cleaner import clean_lead, combine_column_values
from app.exceptions import NotFoundError, ValidationError

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email(email: str) -> str:
    cleaned = (email or "").strip().lower()
    if not cleaned or not EMAIL_RE.match(cleaned):
        raise ValidationError(f"Invalid email address: {email}")
    return cleaned


def create_or_update_contact(data: dict, update_existing: bool = False) -> tuple[Contact, bool]:
    email = validate_email(data.get("email", ""))
    existing = Contact.query.filter_by(email=email).first()
    if existing:
        if not update_existing:
            return existing, False
        for field in ("first_name", "last_name", "company", "source", "consent_status", "suppressed_reason"):
            if field in data and data[field] is not None:
                setattr(existing, field, data[field])
        if "custom_fields" in data and isinstance(data["custom_fields"], dict):
            merged = dict(existing.custom_fields or {})
            merged.update(data["custom_fields"])
            existing.custom_fields = merged
        db.session.commit()
        return existing, False

    contact = Contact(
        email=email,
        first_name=data.get("first_name"),
        last_name=data.get("last_name"),
        company=data.get("company"),
        custom_fields=data.get("custom_fields") or {},
        source=data.get("source") or "manual",
        consent_status=data.get("consent_status") or "subscribed",
        suppressed_reason=data.get("suppressed_reason"),
    )
    db.session.add(contact)
    db.session.commit()
    return contact, True


def import_contacts_csv(
    csv_text: str,
    group_id: int | None = None,
    source: str = "csv_import",
    column_mapping: dict[str, str | list[str] | None] | None = None,
    column_modes: dict[str, str] | None = None,
    skip_missing_email: bool = True,
    ignore_unmapped: bool = True,
    smart_clean: bool = True,
) -> dict:
    """Import contacts from CSV text with advanced mapping and lead cleaning.

    Supports:
    - Multiple CSV columns per app field with fallback or combine modes
    - Smart clinic vs doctor separation and automatic deduplication
    - Generating German salutation tags for email templates
    - Skipping empty email rows without error spam
    - Ignoring unmapped columns
    """
    reader = csv.DictReader(io.StringIO(csv_text))
    created = 0
    duplicates = 0
    skipped_no_email = 0
    errors: list[str] = []
    valid_emails: list[str] = []
    seen_emails: set[str] = set()
    standard_cols = {"email", "first_name", "last_name", "company", "consent_status"}

    headers_original: list[str] = reader.fieldnames or []
    lower_to_original: dict[str, str] = {h.strip().lower(): h for h in headers_original}

    def _get_mapped_cols(field: str) -> list[str]:
        if not column_mapping:
            orig = lower_to_original.get(field.lower(), field)
            return [orig] if orig in headers_original else []
        val = column_mapping.get(field)
        if not val:
            return []
        if isinstance(val, list):
            return [c for c in val if c]
        return [val] if val else []

    all_mapped_cols: set[str] = set()
    if column_mapping:
        for val in column_mapping.values():
            if isinstance(val, list):
                all_mapped_cols.update(c for c in val if c)
            elif val:
                all_mapped_cols.add(val)

    def _pick(row: dict, app_field: str, is_email: bool = False) -> str:
        cols = _get_mapped_cols(app_field)
        if not cols:
            if not column_mapping:
                return (row.get(lower_to_original.get(app_field, app_field)) or "").strip()
            return ""

        default_mode = "fallback" if is_email or app_field in ("first_name", "last_name") else "combine"
        mode = (column_modes or {}).get(app_field, default_mode)

        if mode == "fallback":
            for col in cols:
                val = (row.get(col) or row.get(lower_to_original.get(col.lower(), "")) or "").strip()
                if val:
                    return val
            return ""

        values: list[str] = []
        for col in cols:
            val = (row.get(col) or row.get(lower_to_original.get(col.lower(), "")) or "").strip()
            if val:
                values.append(val)
        return combine_column_values(values)

    for idx, row in enumerate(reader, start=2):
        raw_email = _pick(row, "email", is_email=True)
        if not raw_email and column_mapping is None:
            raw_email = (row.get("contact:email") or "").strip()
        if not raw_email:
            if skip_missing_email:
                skipped_no_email += 1
                continue
            errors.append(f"Row {idx}: missing email")
            continue
        try:
            first_name = _pick(row, "first_name") or None
            last_name = _pick(row, "last_name") or None
            company = _pick(row, "company") or None
            consent = _pick(row, "consent_status") or "subscribed"

            custom: dict = {}
            if not ignore_unmapped:
                custom = {
                    k: v.strip()
                    for k, v in row.items()
                    if k and k not in all_mapped_cols and k.strip().lower() not in standard_cols and (v or "").strip()
                }

            if smart_clean:
                cleaned_lead = clean_lead(first_name, last_name, company)
                first_name = cleaned_lead["first_name"]
                last_name = cleaned_lead["last_name"]
                company = cleaned_lead["company"]
                custom.update(cleaned_lead["custom_fields"])

            contact, is_new = create_or_update_contact(
                {
                    "email": raw_email,
                    "first_name": first_name,
                    "last_name": last_name,
                    "company": company,
                    "consent_status": consent,
                    "custom_fields": custom,
                    "source": source,
                },
                update_existing=False,
            )
            if is_new:
                created += 1
            else:
                duplicates += 1
            if contact.email not in seen_emails:
                seen_emails.add(contact.email)
                valid_emails.append(contact.email)
            if group_id:
                exists = ContactGroupMember.query.filter_by(group_id=group_id, contact_id=contact.id).first()
                if not exists:
                    db.session.add(ContactGroupMember(group_id=group_id, contact_id=contact.id))
        except ValidationError as exc:
            errors.append(f"Row {idx}: {exc.message}")

    db.session.commit()
    return {
        "created": created,
        "duplicates": duplicates,
        "skipped_no_email": skipped_no_email,
        "errors": errors,
        "emails": valid_emails,
    }


def export_contacts_csv(contacts: list[Contact]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["email", "first_name", "last_name", "company", "consent_status", "source"])
    for c in contacts:
        writer.writerow([
            sanitize_csv_cell(c.email),
            sanitize_csv_cell(c.first_name),
            sanitize_csv_cell(c.last_name),
            sanitize_csv_cell(c.company),
            sanitize_csv_cell(c.consent_status),
            sanitize_csv_cell(c.source),
        ])
    return output.getvalue()


def get_contact_by_id(contact_id: int) -> Contact:
    c = db.session.get(Contact, contact_id)
    if not c:
        raise NotFoundError(f"Contact {contact_id} not found.")
    return c


def create_group(name: str, description: str | None = None) -> ContactGroup:
    if not name or not name.strip():
        raise ValidationError("Group name is required.")
    if ContactGroup.query.filter_by(name=name.strip()).first():
        raise ValidationError(f"Group '{name}' already exists.")
    group = ContactGroup(name=name.strip(), description=description)
    db.session.add(group)
    db.session.commit()
    return group


def delete_all_contacts() -> int:
    """Delete all contacts and their group memberships from the database.

    Returns the count of deleted contacts.
    """
    count = Contact.query.count()
    ContactGroupMember.query.delete()
    Contact.query.delete()
    db.session.commit()
    return count

