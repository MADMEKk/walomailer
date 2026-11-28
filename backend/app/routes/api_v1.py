import csv
import io
from flask import Blueprint, jsonify, request, Response, g
from app.extensions import db
from app.models import (
    APIKey,
    Contact,
    ContactGroup,
    EmailMessage,
    EmailTemplate,
    Campaign,
    SendingJob,
    WebhookEndpoint,
)
from app.services import (
    account_service,
    campaign_service,
    contact_service,
    email_service,
    stats_service,
    template_service,
)
from app.services.auth_service import log_audit
from app.services.webhook_service import emit_webhook_event
from app.utils.auth_middleware import require_session_or_api_key
from app.utils.security import generate_api_key, sanitize_csv_cell
from app.exceptions import NotFoundError, ValidationError

api_v1_bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")


# --- Accounts ---
@api_v1_bp.route("/accounts", methods=["GET"])
@require_session_or_api_key("read")
def list_accounts():
    return jsonify({"accounts": account_service.list_accounts_with_counts()})


@api_v1_bp.route("/accounts/smtp", methods=["POST"])
@require_session_or_api_key("write")
def add_smtp_account():
    data = request.get_json(silent=True) or {}
    acc = account_service.add_smtp_account(data, actor=g.actor)
    return jsonify({"account": acc.to_dict()}), 201


@api_v1_bp.route("/accounts/<int:account_id>", methods=["GET", "PATCH", "DELETE"])
@require_session_or_api_key("read")
def account_detail(account_id: int):
    if request.method == "GET":
        acc = account_service.get_account_by_id(account_id)
        return jsonify({"account": acc.to_dict()})
    if request.method == "PATCH":
        data = request.get_json(silent=True) or {}
        acc = account_service.update_account_settings(account_id, data)
        return jsonify({"account": acc.to_dict()})
    acc = account_service.disconnect_account(account_id, actor=g.actor)
    emit_webhook_event("account.disconnected", acc.id, "disconnected", {"email": acc.email})
    return jsonify({"account": acc.to_dict()})


@api_v1_bp.route("/accounts/<int:account_id>/test", methods=["POST"])
@require_session_or_api_key("read")
def test_account(account_id: int):
    return jsonify(account_service.test_account_connection(account_id))


@api_v1_bp.route("/accounts/<int:account_id>/enable", methods=["POST"])
@require_session_or_api_key("write")
def enable_account(account_id: int):
    acc = account_service.set_account_enabled(account_id, True, actor=g.actor)
    return jsonify({"account": acc.to_dict()})


@api_v1_bp.route("/accounts/<int:account_id>/disable", methods=["POST"])
@require_session_or_api_key("write")
def disable_account(account_id: int):
    acc = account_service.set_account_enabled(account_id, False, actor=g.actor)
    return jsonify({"account": acc.to_dict()})


# --- Messages ---
@api_v1_bp.route("/messages", methods=["GET", "POST"])
@require_session_or_api_key("read")
def messages():
    if request.method == "GET":
        status = request.args.get("status")
        q = EmailMessage.query
        if status:
            q = q.filter_by(status=status)
        items = q.order_by(EmailMessage.created_at.desc()).limit(100).all()
        return jsonify({"messages": [m.to_dict() for m in items]})

    data = request.get_json(silent=True) or {}
    idem_key = request.headers.get("Idempotency-Key") or data.get("idempotency_key")
    msg, job = email_service.create_message_and_job(
        to_email=data.get("to_email", ""),
        subject=data.get("subject", ""),
        body_text=data.get("body_text"),
        body_html=data.get("body_html"),
        account_id=data.get("account_id"),
        cc_emails=data.get("cc_emails"),
        bcc_emails=data.get("bcc_emails"),
        as_draft=bool(data.get("as_draft", False)),
        approval_required=bool(data.get("approval_required", False)),
        idempotency_key=idem_key,
    )
    emit_webhook_event("message.created", msg.id, msg.status, {"to_email": msg.to_email})
    return jsonify({"message": msg.to_dict(), "job": job.to_dict() if job else None}), 201


@api_v1_bp.route("/messages/<int:message_id>", methods=["GET"])
@require_session_or_api_key("read")
def message_detail(message_id: int):
    msg = db.session.get(EmailMessage, message_id)
    if not msg:
        raise NotFoundError(f"Message {message_id} not found.")
    return jsonify({"message": msg.to_dict()})


@api_v1_bp.route("/messages/test", methods=["POST"])
@require_session_or_api_key("write")
def send_test_message():
    """Send a single test email with sample contact variables rendered."""
    data = request.get_json(silent=True) or {}
    to_email = (data.get("to_email") or "").strip()
    subject = (data.get("subject") or "").strip()
    body_text = data.get("body_text")
    body_html = data.get("body_html")
    if not to_email or not subject or (not body_text and not body_html):
        raise ValidationError("Test recipient email, subject, and body are required.")

    sample_ctx = {
        "email": to_email,
        "first_name": "Robert",
        "last_name": "Pollinger",
        "company": "Zahnarztpraxis Beispiel",
        "title": "Dr.",
        "salutation": "Sehr geehrte(r) Frau/Herr Dr. Pollinger",
    }
    rendered_subject = template_service.render_template_text(subject, sample_ctx) or subject
    rendered_text = template_service.render_template_text(body_text, sample_ctx)
    rendered_html = template_service.render_template_text(body_html, sample_ctx)

    msg, job = email_service.create_message_and_job(
        to_email=to_email,
        subject=rendered_subject,
        body_text=rendered_text,
        body_html=rendered_html,
        account_id=data.get("account_id"),
    )
    return jsonify({"message": msg.to_dict(), "job": job.to_dict() if job else None}), 201


@api_v1_bp.route("/messages/<int:message_id>/approve", methods=["POST"])
@require_session_or_api_key("write")
def approve_message(message_id: int):
    job = email_service.approve_and_queue_message(message_id, approved_by=g.actor)
    emit_webhook_event("message.queued", message_id, "queued", {"job_uid": job.job_uid})
    return jsonify({"job": job.to_dict()})


@api_v1_bp.route("/messages/<int:message_id>/cancel", methods=["POST"])
@require_session_or_api_key("write")
def cancel_message(message_id: int):
    msg = db.session.get(EmailMessage, message_id)
    if not msg:
        raise NotFoundError(f"Message {message_id} not found.")
    msg.status = "cancelled"
    SendingJob.query.filter_by(message_id=msg.id, status="pending").update({"status": "cancelled"})
    db.session.commit()
    return jsonify({"message": msg.to_dict()})


# --- Contacts & Groups ---
@api_v1_bp.route("/contacts", methods=["GET", "POST"])
@require_session_or_api_key("read")
def contacts():
    if request.method == "GET":
        search = request.args.get("q", "").strip()
        q = Contact.query
        if search:
            like = f"%{search}%"
            q = q.filter(
                (Contact.email.ilike(like))
                | (Contact.first_name.ilike(like))
                | (Contact.last_name.ilike(like))
                | (Contact.company.ilike(like))
            )
        items = q.order_by(Contact.created_at.desc()).limit(200).all()
        return jsonify({"contacts": [c.to_dict() for c in items]})

    data = request.get_json(silent=True) or {}
    contact, created = contact_service.create_or_update_contact(data, update_existing=True)
    return jsonify({"contact": contact.to_dict(), "created": created}), 201 if created else 200


@api_v1_bp.route("/contacts/<int:contact_id>", methods=["GET", "PATCH", "DELETE"])
@require_session_or_api_key("read")
def contact_detail(contact_id: int):
    c = contact_service.get_contact_by_id(contact_id)
    if request.method == "GET":
        return jsonify({"contact": c.to_dict()})
    if request.method == "PATCH":
        data = request.get_json(silent=True) or {}
        data["email"] = data.get("email", c.email)
        updated, _ = contact_service.create_or_update_contact(data, update_existing=True)
        return jsonify({"contact": updated.to_dict()})
    db.session.delete(c)
    db.session.commit()
    return jsonify({"status": "deleted"})


@api_v1_bp.route("/contacts/delete-all", methods=["POST", "DELETE"])
@require_session_or_api_key("write")
def delete_all_contacts():
    """Delete all contacts from the database."""
    count = contact_service.delete_all_contacts()
    return jsonify({"status": "deleted", "count": count})


@api_v1_bp.route("/contacts/filter", methods=["POST"])
@require_session_or_api_key("read")
def filter_contacts():
    """Filter saved contacts by preset segment (named, generic, specialized) or column rule."""
    data = request.get_json(silent=True) or {}
    preset = data.get("preset")  # "named" | "generic" | "specialized" | None
    column = data.get("column")  # "email" | "first_name" | "last_name" | "company"
    operator = data.get("operator")  # "is_not_empty" | "is_empty" | "contains" | "starts_with"
    value = (data.get("value") or "").strip()

    q = Contact.query.filter(Contact.consent_status == "subscribed")

    if preset == "named":
        q = q.filter((Contact.first_name.isnot(None) & (Contact.first_name != "")) | (Contact.last_name.isnot(None) & (Contact.last_name != "")))
    elif preset == "generic":
        q = q.filter((Contact.first_name.is_(None) | (Contact.first_name == "")) & (Contact.last_name.is_(None) | (Contact.last_name == "")))
    elif preset == "specialized":
        keywords = ("kieferorthop", "oralchirurg", "labor", "mvz", "zentrum", "klinik", "implantolog", "mkg")
        clauses = [Contact.company.ilike(f"%{kw}%") for kw in keywords]
        q = q.filter(db.or_(*clauses))
    elif column in ("email", "first_name", "last_name", "company"):
        col_attr = getattr(Contact, column)
        if operator == "is_not_empty":
            q = q.filter(col_attr.isnot(None) & (col_attr != ""))
        elif operator == "is_empty":
            q = q.filter(col_attr.is_(None) | (col_attr == ""))
        elif operator == "contains" and value:
            q = q.filter(col_attr.ilike(f"%{value}%"))
        elif operator == "starts_with" and value:
            q = q.filter(col_attr.ilike(f"{value}%"))

    items = q.order_by(Contact.id.asc()).all()
    return jsonify({
        "count": len(items),
        "contact_ids": [c.id for c in items],
        "emails": [c.email for c in items],
        "contacts": [c.to_dict() for c in items[:50]],
    })


@api_v1_bp.route("/contacts/parse-headers", methods=["POST"])
@require_session_or_api_key("read")
def parse_csv_headers():
    """Return all column headers + first 4 sample rows without importing anything.
    Accepts multipart file upload OR JSON {csv: "..."}.
    """
    import csv as _csv
    import io as _io

    if "file" in request.files:
        csv_text = request.files["file"].read().decode("utf-8-sig")
    else:
        body = request.get_json(silent=True) or {}
        csv_text = body.get("csv", "")
    if not csv_text:
        raise ValidationError("CSV content or file is required.")

    reader = _csv.DictReader(_io.StringIO(csv_text))
    headers: list[str] = reader.fieldnames or []
    sample_rows: list[dict] = []
    for row in reader:
        if len(sample_rows) >= 4:
            break
        # Keep only non-empty values so the UI table stays readable
        sample_rows.append({k: (v.strip() if v else "") for k, v in row.items() if k})

    return jsonify({"headers": list(headers), "sample_rows": sample_rows})


@api_v1_bp.route("/contacts/preview", methods=["POST"])
@require_session_or_api_key("read")
def preview_contacts():
    import csv as _csv
    import io as _io
    if "file" in request.files:
        csv_text = request.files["file"].read().decode("utf-8-sig")
    else:
        data = request.get_json(silent=True) or {}
        csv_text = data.get("csv", "")
    if not csv_text:
        raise ValidationError("CSV content or file is required.")

    reader = _csv.DictReader(_io.StringIO(csv_text))
    valid, duplicates, invalid = [], [], []
    seen_in_file: set[str] = set()
    for idx, row in enumerate(reader, start=2):
        norm = {k.strip().lower(): (v.strip() if v else "") for k, v in row.items() if k}
        raw_email = norm.get("email", "")
        try:
            clean = contact_service.validate_email(raw_email)
        except ValidationError:
            invalid.append({"row": idx, "email": raw_email, "reason": "Invalid email"})
            continue
        if clean in seen_in_file or Contact.query.filter_by(email=clean).first():
            duplicates.append({"row": idx, "email": clean})
            continue
        seen_in_file.add(clean)
        valid.append({
            "email": clean,
            "first_name": norm.get("first_name", ""),
            "last_name": norm.get("last_name", ""),
        })
    return jsonify({"valid": valid, "duplicates": duplicates, "invalid": invalid})


@api_v1_bp.route("/contacts/import", methods=["POST"])
@require_session_or_api_key("write")
def import_contacts():
    """Import contacts from a CSV.

    Accepts multipart file upload OR JSON body:
      {
        csv: str,
        column_mapping: {email: ["col1", "col2"], first_name: ["col3"], ...},
        column_modes: {email: "fallback", first_name: "fallback", company: "combine"},
        skip_missing_email: bool (default True),
        ignore_unmapped: bool (default True),
        smart_clean: bool (default True),
        group_id: int|null
      }
    """
    if "file" in request.files:
        csv_text = request.files["file"].read().decode("utf-8-sig")
        group_id = request.form.get("group_id", type=int)
        column_mapping = None
        column_modes = None
        skip_missing_email = True
        ignore_unmapped = True
        smart_clean = True
    else:
        data = request.get_json(silent=True) or {}
        csv_text = data.get("csv", "")
        group_id = data.get("group_id")
        column_mapping = data.get("column_mapping")
        column_modes = data.get("column_modes")
        skip_missing_email = data.get("skip_missing_email", True)
        ignore_unmapped = data.get("ignore_unmapped", True)
        smart_clean = data.get("smart_clean", True)
    if not csv_text:
        raise ValidationError("CSV content or file is required.")
    result = contact_service.import_contacts_csv(
        csv_text,
        group_id=group_id,
        column_mapping=column_mapping,
        column_modes=column_modes,
        skip_missing_email=bool(skip_missing_email),
        ignore_unmapped=bool(ignore_unmapped),
        smart_clean=bool(smart_clean),
    )
    return jsonify(result)


@api_v1_bp.route("/contacts/export", methods=["GET"])
@require_session_or_api_key("read")
def export_contacts():
    items = Contact.query.order_by(Contact.id.asc()).all()
    csv_data = contact_service.export_contacts_csv(items)
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=contacts.csv"},
    )


@api_v1_bp.route("/contact-groups", methods=["GET", "POST"])
@require_session_or_api_key("read")
def contact_groups():
    if request.method == "GET":
        groups = ContactGroup.query.order_by(ContactGroup.name.asc()).all()
        return jsonify({"groups": [grp.to_dict() for grp in groups]})
    data = request.get_json(silent=True) or {}
    grp = contact_service.create_group(data.get("name", ""), data.get("description"))
    return jsonify({"group": grp.to_dict()}), 201


# --- Templates ---
@api_v1_bp.route("/templates", methods=["GET", "POST"])
@require_session_or_api_key("read")
def templates():
    if request.method == "GET":
        items = EmailTemplate.query.order_by(EmailTemplate.updated_at.desc()).all()
        return jsonify({"templates": [t.to_dict() for t in items]})
    data = request.get_json(silent=True) or {}
    tpl = template_service.create_template(data)
    return jsonify({"template": tpl.to_dict()}), 201


@api_v1_bp.route("/templates/<int:template_id>", methods=["GET", "PUT", "DELETE"])
@require_session_or_api_key("read")
def template_detail(template_id: int):
    if request.method == "GET":
        return jsonify({"template": template_service.get_template_by_id(template_id).to_dict()})
    if request.method == "PUT":
        data = request.get_json(silent=True) or {}
        return jsonify({"template": template_service.update_template(template_id, data).to_dict()})
    tpl = template_service.get_template_by_id(template_id)
    db.session.delete(tpl)
    db.session.commit()
    return jsonify({"status": "deleted"})


@api_v1_bp.route("/templates/<int:template_id>/duplicate", methods=["POST"])
@require_session_or_api_key("write")
def duplicate_template(template_id: int):
    return jsonify({"template": template_service.duplicate_template(template_id).to_dict()}), 201


# --- Campaigns ---
@api_v1_bp.route("/campaigns", methods=["GET", "POST"])
@require_session_or_api_key("read")
def campaigns():
    if request.method == "GET":
        items = Campaign.query.order_by(Campaign.created_at.desc()).all()
        return jsonify({
            "campaigns": [c.to_dict(stats=campaign_service.get_campaign_stats(c.id)) for c in items]
        })
    data = request.get_json(silent=True) or {}
    c = campaign_service.create_campaign(data)
    return jsonify({"campaign": c.to_dict(stats=campaign_service.get_campaign_stats(c.id))}), 201


@api_v1_bp.route("/campaigns/distribute", methods=["POST"])
@require_session_or_api_key("write")
def distribute_blast():
    """Streamlined endpoint: write one or more email templates, preview or start automatic distribution."""
    data = request.get_json(silent=True) or {}
    raw_templates = data.get("templates") or []
    if not raw_templates:
        subject = (data.get("subject") or "").strip()
        body_text = data.get("body_text")
        body_html = data.get("body_html")
        if subject and (body_text or body_html):
            raw_templates = [{"subject": subject, "body_text": body_text, "body_html": body_html}]

    if not raw_templates or not all((t.get("subject") or "").strip() and (t.get("body_text") or t.get("body_html")) for t in raw_templates):
        raise ValidationError("At least one template with subject and body is required.")

    contact_ids: list[int] = list(data.get("contact_ids") or [])
    for raw_email in data.get("emails") or []:
        c, _ = contact_service.create_or_update_contact({"email": raw_email}, update_existing=False)
        if c.id not in contact_ids:
            contact_ids.append(c.id)

    if not contact_ids:
        raise ValidationError("At least one recipient is required.")

    mode = data.get("assignment_mode", "auto")
    selected_ids = [int(data["account_id"])] if mode == "manual" and data.get("account_id") else []
    eligible = account_service.get_eligible_accounts(selected_ids or None)
    if not eligible:
        raise ValidationError("No eligible connected Gmail accounts available.")

    delay_seconds = max(0, int(data.get("delay_seconds") or 0))

    if data.get("dry_run"):
        assignments = {}
        for idx, cid in enumerate(contact_ids):
            acc = eligible[idx % len(eligible)]
            assignments[acc.email] = assignments.get(acc.email, 0) + 1
        return jsonify({
            "total_recipients": len(contact_ids),
            "eligible_accounts": [a.email for a in eligible],
            "assignments": assignments,
            "template_count": len(raw_templates),
            "delay_seconds": delay_seconds,
        })

    created_templates = []
    for idx, t in enumerate(raw_templates):
        subj = (t.get("subject") or "").strip()
        created_templates.append(template_service.create_template({
            "name": data.get("name") or f"Blast ({idx + 1}): {subj[:35]}",
            "subject": subj,
            "body_text": t.get("body_text"),
            "body_html": t.get("body_html"),
        }))

    primary_tpl = created_templates[0]
    extra_tpls = created_templates[1:]
    camp = campaign_service.create_campaign({
        "name": data.get("name") or f"Blast: {primary_tpl.subject[:40]}",
        "template_id": primary_tpl.id,
        "contact_ids": contact_ids,
        "assignment_mode": mode,
        "selected_account_ids": selected_ids,
    })
    camp = campaign_service.start_campaign(camp.id, delay_seconds=delay_seconds, extra_templates=extra_tpls)
    return jsonify({"campaign": camp.to_dict(stats=campaign_service.get_campaign_stats(camp.id))}), 201


@api_v1_bp.route("/campaigns/<int:campaign_id>", methods=["GET"])
@require_session_or_api_key("read")
def campaign_detail(campaign_id: int):
    c = campaign_service.get_campaign_by_id(campaign_id)
    return jsonify({"campaign": c.to_dict(stats=campaign_service.get_campaign_stats(c.id))})


@api_v1_bp.route("/campaigns/<int:campaign_id>/start", methods=["POST"])
@require_session_or_api_key("write")
def start_campaign(campaign_id: int):
    c = campaign_service.start_campaign(campaign_id)
    return jsonify({"campaign": c.to_dict(stats=campaign_service.get_campaign_stats(c.id))})


@api_v1_bp.route("/campaigns/<int:campaign_id>/pause", methods=["POST"])
@require_session_or_api_key("write")
def pause_campaign(campaign_id: int):
    c = campaign_service.pause_campaign(campaign_id)
    return jsonify({"campaign": c.to_dict(stats=campaign_service.get_campaign_stats(c.id))})


@api_v1_bp.route("/campaigns/<int:campaign_id>/resume", methods=["POST"])
@require_session_or_api_key("write")
def resume_campaign(campaign_id: int):
    c = campaign_service.resume_campaign(campaign_id)
    return jsonify({"campaign": c.to_dict(stats=campaign_service.get_campaign_stats(c.id))})


@api_v1_bp.route("/campaigns/<int:campaign_id>/cancel", methods=["POST"])
@require_session_or_api_key("write")
def cancel_campaign(campaign_id: int):
    c = campaign_service.cancel_campaign(campaign_id)
    return jsonify({"campaign": c.to_dict(stats=campaign_service.get_campaign_stats(c.id))})


# --- Queue & History ---
@api_v1_bp.route("/queue", methods=["GET"])
@require_session_or_api_key("read")
def list_queue():
    status = request.args.get("status")
    account_id = request.args.get("account_id", type=int)
    q = SendingJob.query
    if status:
        q = q.filter_by(status=status)
    if account_id:
        q = q.filter_by(account_id=account_id)
    jobs = q.order_by(SendingJob.created_at.desc()).limit(200).all()
    return jsonify({"jobs": [j.to_dict() for j in jobs]})


@api_v1_bp.route("/queue/<int:job_id>", methods=["GET"])
@require_session_or_api_key("read")
def queue_detail(job_id: int):
    job = db.session.get(SendingJob, job_id)
    if not job:
        raise NotFoundError(f"Job {job_id} not found.")
    return jsonify({"job": job.to_dict()})


@api_v1_bp.route("/queue/<int:job_id>/cancel", methods=["POST"])
@require_session_or_api_key("write")
def cancel_job(job_id: int):
    job = db.session.get(SendingJob, job_id)
    if not job:
        raise NotFoundError(f"Job {job_id} not found.")
    job.status = "cancelled"
    if job.message:
        job.message.status = "cancelled"
    db.session.commit()
    return jsonify({"job": job.to_dict()})


@api_v1_bp.route("/history/export", methods=["GET"])
@require_session_or_api_key("read")
def export_history():
    jobs = SendingJob.query.order_by(SendingJob.created_at.desc()).limit(1000).all()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["job_uid", "account", "recipient", "subject", "status", "gmail_message_id", "created_at", "completed_at"])
    for j in jobs:
        d = j.to_dict()
        writer.writerow([
            sanitize_csv_cell(d["job_uid"]),
            sanitize_csv_cell(d["account_email"]),
            sanitize_csv_cell(d["to_email"]),
            sanitize_csv_cell(d["subject"]),
            sanitize_csv_cell(d["status"]),
            sanitize_csv_cell(d["gmail_message_id"]),
            sanitize_csv_cell(d["created_at"]),
            sanitize_csv_cell(d["completed_at"]),
        ])
    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=sending_history.csv"},
    )


# --- Statistics ---
@api_v1_bp.route("/statistics", methods=["GET"])
@require_session_or_api_key("read")
def statistics():
    return jsonify({
        "overview": stats_service.get_overview_stats(),
        "recent_activity": stats_service.get_recent_activity(),
    })


@api_v1_bp.route("/statistics/accounts", methods=["GET"])
@require_session_or_api_key("read")
def statistics_accounts():
    return jsonify({"accounts": account_service.list_accounts_with_counts()})


@api_v1_bp.route("/statistics/campaigns", methods=["GET"])
@require_session_or_api_key("read")
def statistics_campaigns():
    items = Campaign.query.all()
    return jsonify({
        "campaigns": [c.to_dict(stats=campaign_service.get_campaign_stats(c.id)) for c in items]
    })


# --- API Keys & Webhooks ---
@api_v1_bp.route("/api-keys", methods=["GET", "POST"])
@require_session_or_api_key("admin")
def api_keys():
    if request.method == "GET":
        keys = APIKey.query.order_by(APIKey.created_at.desc()).all()
        return jsonify({"api_keys": [k.to_dict() for k in keys]})
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        raise ValidationError("API key name is required.")
    raw_key, prefix, key_hash = generate_api_key()
    key = APIKey(
        name=name,
        key_prefix=prefix,
        key_hash=key_hash,
        permissions=data.get("permissions") or ["read", "write"],
    )
    db.session.add(key)
    db.session.commit()
    log_audit("api_key.created", actor=g.actor, resource_type="api_key", resource_id=key.id, details=name)
    return jsonify({"api_key": key.to_dict(), "raw_key": raw_key}), 201


@api_v1_bp.route("/api-keys/<int:key_id>/revoke", methods=["POST"])
@require_session_or_api_key("admin")
def revoke_api_key(key_id: int):
    key = db.session.get(APIKey, key_id)
    if not key:
        raise NotFoundError("API key not found.")
    key.is_active = False
    db.session.commit()
    log_audit("api_key.revoked", actor=g.actor, resource_type="api_key", resource_id=key.id)
    return jsonify({"api_key": key.to_dict()})


@api_v1_bp.route("/webhooks", methods=["GET", "POST"])
@require_session_or_api_key("admin")
def webhooks():
    if request.method == "GET":
        eps = WebhookEndpoint.query.order_by(WebhookEndpoint.created_at.desc()).all()
        return jsonify({"webhooks": [w.to_dict() for w in eps]})
    data = request.get_json(silent=True) or {}
    if not data.get("name") or not data.get("url"):
        raise ValidationError("Webhook name and url are required.")
    ep = WebhookEndpoint(
        name=data["name"],
        url=data["url"],
        events=data.get("events") or ["*"],
    )
    db.session.add(ep)
    db.session.commit()
    return jsonify({"webhook": ep.to_dict(), "secret": ep.secret}), 201


@api_v1_bp.route("/webhooks/<int:webhook_id>", methods=["DELETE"])
@require_session_or_api_key("admin")
def delete_webhook(webhook_id: int):
    ep = db.session.get(WebhookEndpoint, webhook_id)
    if not ep:
        raise NotFoundError("Webhook not found.")
    db.session.delete(ep)
    db.session.commit()
    return jsonify({"status": "deleted"})


@api_v1_bp.route("/openapi.json", methods=["GET"])
def openapi_spec():
    """Minimal OpenAPI 3.0 specification for n8n and AI agent integration."""
    return jsonify({
        "openapi": "3.0.3",
        "info": {"title": "Gmail Manager API", "version": "1.0.0"},
        "servers": [{"url": "/api/v1"}],
        "paths": {
            "/accounts": {"get": {"summary": "List connected Gmail accounts"}},
            "/messages": {"get": {"summary": "List messages"}, "post": {"summary": "Create/queue email message"}},
            "/messages/{id}/approve": {"post": {"summary": "Approve and queue a draft/pending message"}},
            "/campaigns": {"get": {"summary": "List campaigns"}, "post": {"summary": "Create campaign"}},
            "/campaigns/{id}/start": {"post": {"summary": "Start campaign"}},
            "/contacts": {"get": {"summary": "List contacts"}, "post": {"summary": "Create/update contact"}},
            "/statistics": {"get": {"summary": "Get dashboard & queue statistics"}},
            "/queue": {"get": {"summary": "List sending queue jobs"}},
        },
    })
