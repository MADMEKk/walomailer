from app.extensions import db
from app.models.user import utcnow


class EmailTemplate(db.Model):
    __tablename__ = "email_templates"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    subject = db.Column(db.String(500), nullable=False)
    body_html = db.Column(db.Text, nullable=True)
    body_text = db.Column(db.Text, nullable=True)
    variables = db.Column(db.JSON, default=list, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "subject": self.subject,
            "body_html": self.body_html,
            "body_text": self.body_text,
            "variables": self.variables or [],
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class Campaign(db.Model):
    __tablename__ = "campaigns"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    template_id = db.Column(db.Integer, db.ForeignKey("email_templates.id"), nullable=True)
    group_id = db.Column(db.Integer, db.ForeignKey("contact_groups.id"), nullable=True)
    assignment_mode = db.Column(
        db.String(32), default="round_robin", nullable=False
    )  # manual, round_robin, selected, auto
    selected_account_ids = db.Column(db.JSON, default=list, nullable=False)
    status = db.Column(
        db.String(32), default="draft", nullable=False, index=True
    )  # draft, scheduled, running, paused, completed, cancelled, failed
    scheduled_at = db.Column(db.DateTime(timezone=True), nullable=True)
    daily_target = db.Column(db.Integer, default=100, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    template = db.relationship("EmailTemplate")
    recipients = db.relationship(
        "CampaignRecipient", back_populates="campaign", cascade="all, delete-orphan"
    )

    def to_dict(self, stats: dict | None = None) -> dict:
        data = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "template_id": self.template_id,
            "group_id": self.group_id,
            "assignment_mode": self.assignment_mode,
            "selected_account_ids": self.selected_account_ids or [],
            "status": self.status,
            "scheduled_at": self.scheduled_at.isoformat() if self.scheduled_at else None,
            "daily_target": self.daily_target,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if stats is not None:
            data["stats"] = stats
        return data


class CampaignRecipient(db.Model):
    __tablename__ = "campaign_recipients"

    id = db.Column(db.Integer, primary_key=True)
    campaign_id = db.Column(db.Integer, db.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    contact_id = db.Column(db.Integer, db.ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    assigned_account_id = db.Column(db.Integer, db.ForeignKey("gmail_accounts.id"), nullable=True)
    status = db.Column(
        db.String(32), default="pending", nullable=False, index=True
    )  # pending, queued, submitted, failed, skipped
    skip_reason = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (db.UniqueConstraint("campaign_id", "contact_id", name="uq_campaign_contact"),)

    campaign = db.relationship("Campaign", back_populates="recipients")
    contact = db.relationship("Contact")
