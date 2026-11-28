from datetime import datetime, timezone, timedelta
from app.extensions import db
from app.models import (
    Campaign,
    CampaignRecipient,
    Contact,
    ContactGroupMember,
    SendingJob,
)
from app.services.account_service import get_eligible_accounts
from app.services.template_service import get_template_by_id, render_template_text, build_contact_context
from app.services.email_service import create_message_and_job
from app.services.webhook_service import emit_webhook_event
from app.exceptions import NotFoundError, ValidationError


def get_campaign_by_id(campaign_id: int) -> Campaign:
    c = db.session.get(Campaign, campaign_id)
    if not c:
        raise NotFoundError(f"Campaign {campaign_id} not found.")
    return c


def get_campaign_stats(campaign_id: int) -> dict:
    recipients = CampaignRecipient.query.filter_by(campaign_id=campaign_id).all()
    total = len(recipients)
    queued = sum(1 for r in recipients if r.status == "queued")
    submitted = sum(1 for r in recipients if r.status == "submitted")
    failed = sum(1 for r in recipients if r.status == "failed")
    skipped = sum(1 for r in recipients if r.status == "skipped")
    pending = sum(1 for r in recipients if r.status == "pending")
    remaining = pending + queued
    progress = round(((submitted + failed + skipped) / total) * 100, 1) if total > 0 else 0.0
    return {
        "total_recipients": total,
        "queued": queued,
        "submitted": submitted,
        "failed": failed,
        "skipped": skipped,
        "remaining": remaining,
        "progress_percent": progress,
    }


def create_campaign(data: dict) -> Campaign:
    name = (data.get("name") or "").strip()
    if not name:
        raise ValidationError("Campaign name is required.")
    template_id = data.get("template_id")
    if template_id:
        get_template_by_id(template_id)

    campaign = Campaign(
        name=name,
        description=data.get("description"),
        template_id=template_id,
        group_id=data.get("group_id"),
        assignment_mode=data.get("assignment_mode", "round_robin"),
        selected_account_ids=data.get("selected_account_ids") or [],
        daily_target=int(data.get("daily_target") or 100),
        status="draft",
    )
    if data.get("scheduled_at"):
        campaign.scheduled_at = datetime.fromisoformat(data["scheduled_at"])
        campaign.status = "scheduled"

    db.session.add(campaign)
    db.session.flush()

    contact_ids: list[int] = list(data.get("contact_ids") or [])
    if campaign.group_id:
        members = ContactGroupMember.query.filter_by(group_id=campaign.group_id).all()
        contact_ids.extend(m.contact_id for m in members)

    seen: set[int] = set()
    for cid in contact_ids:
        if cid in seen:
            continue
        seen.add(cid)
        db.session.add(CampaignRecipient(campaign_id=campaign.id, contact_id=cid, status="pending"))

    db.session.commit()
    emit_webhook_event("campaign.created", campaign.id, campaign.status, {"name": campaign.name})
    return campaign


def start_campaign(
    campaign_id: int,
    delay_seconds: int = 0,
    extra_templates: list | None = None,
) -> Campaign:
    campaign = get_campaign_by_id(campaign_id)
    if not campaign.template_id:
        raise ValidationError("Campaign must have an email template before starting.")
    template = get_template_by_id(campaign.template_id)
    all_templates = [template] + (extra_templates or [])

    eligible = get_eligible_accounts(campaign.selected_account_ids or None)
    if not eligible:
        raise ValidationError("No eligible connected Gmail accounts available.")

    pending_recipients = CampaignRecipient.query.filter_by(
        campaign_id=campaign.id, status="pending"
    ).all()

    base_time = campaign.scheduled_at or datetime.now(timezone.utc)
    idx = 0
    for rec in pending_recipients:
        contact = db.session.get(Contact, rec.contact_id)
        if not contact or contact.consent_status != "subscribed":
            rec.status = "skipped"
            rec.skip_reason = f"Consent status: {contact.consent_status if contact else 'missing'}"
            continue

        account = eligible[idx % len(eligible)]
        tpl = all_templates[idx % len(all_templates)]
        scheduled_at = base_time + timedelta(seconds=idx * max(0, delay_seconds))
        idx += 1
        rec.assigned_account_id = account.id

        ctx = build_contact_context(contact)
        subject = render_template_text(tpl.subject, ctx) or tpl.subject
        body_text = render_template_text(tpl.body_text, ctx)
        body_html = render_template_text(tpl.body_html, ctx)

        create_message_and_job(
            to_email=contact.email,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
            account_id=account.id,
            campaign_id=campaign.id,
            scheduled_at=scheduled_at,
        )
        rec.status = "queued"

    campaign.status = "running"
    db.session.commit()
    emit_webhook_event("campaign.started", campaign.id, campaign.status, {"name": campaign.name})
    return campaign


def pause_campaign(campaign_id: int) -> Campaign:
    campaign = get_campaign_by_id(campaign_id)
    campaign.status = "paused"
    SendingJob.query.filter_by(campaign_id=campaign.id, status="pending").update({"status": "paused"})
    db.session.commit()
    emit_webhook_event("campaign.paused", campaign.id, campaign.status)
    return campaign


def resume_campaign(campaign_id: int) -> Campaign:
    campaign = get_campaign_by_id(campaign_id)
    campaign.status = "running"
    SendingJob.query.filter_by(campaign_id=campaign.id, status="paused").update({"status": "pending"})
    db.session.commit()
    return campaign


def cancel_campaign(campaign_id: int) -> Campaign:
    campaign = get_campaign_by_id(campaign_id)
    campaign.status = "cancelled"
    SendingJob.query.filter(
        SendingJob.campaign_id == campaign.id,
        SendingJob.status.in_(["pending", "paused"]),
    ).update({"status": "cancelled"}, synchronize_session=False)
    db.session.commit()
    return campaign
