import uuid
from app.extensions import db
from app.models.user import utcnow


class EmailMessage(db.Model):
    __tablename__ = "email_messages"

    id = db.Column(db.Integer, primary_key=True)
    campaign_id = db.Column(db.Integer, db.ForeignKey("campaigns.id"), nullable=True, index=True)
    account_id = db.Column(db.Integer, db.ForeignKey("gmail_accounts.id"), nullable=True, index=True)
    to_email = db.Column(db.String(255), nullable=False, index=True)
    cc_emails = db.Column(db.JSON, default=list, nullable=False)
    bcc_emails = db.Column(db.JSON, default=list, nullable=False)
    subject = db.Column(db.String(500), nullable=False)
    body_text = db.Column(db.Text, nullable=True)
    body_html = db.Column(db.Text, nullable=True)
    attachments = db.Column(db.JSON, default=list, nullable=False)  # metadata: [{filename, content_type, path}]
    status = db.Column(
        db.String(32), default="draft", nullable=False, index=True
    )  # draft, pending_approval, queued, sending, submitted, failed, cancelled
    approval_required = db.Column(db.Boolean, default=False, nullable=False)
    approved_by = db.Column(db.String(120), nullable=True)
    idempotency_key = db.Column(db.String(128), unique=True, nullable=True, index=True)
    gmail_message_id = db.Column(db.String(128), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    account = db.relationship("GmailAccount")
    jobs = db.relationship("SendingJob", back_populates="message", cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "campaign_id": self.campaign_id,
            "account_id": self.account_id,
            "account_email": self.account.email if self.account else None,
            "to_email": self.to_email,
            "cc_emails": self.cc_emails or [],
            "bcc_emails": self.bcc_emails or [],
            "subject": self.subject,
            "status": self.status,
            "approval_required": self.approval_required,
            "approved_by": self.approved_by,
            "gmail_message_id": self.gmail_message_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class SendingJob(db.Model):
    __tablename__ = "sending_jobs"

    id = db.Column(db.Integer, primary_key=True)
    job_uid = db.Column(db.String(64), unique=True, default=lambda: str(uuid.uuid4()), nullable=False, index=True)
    message_id = db.Column(db.Integer, db.ForeignKey("email_messages.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = db.Column(db.Integer, db.ForeignKey("gmail_accounts.id"), nullable=True, index=True)
    campaign_id = db.Column(db.Integer, db.ForeignKey("campaigns.id"), nullable=True, index=True)
    status = db.Column(
        db.String(32), default="pending", nullable=False, index=True
    )  # pending, processing, completed, failed, paused, cancelled
    scheduled_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    started_at = db.Column(db.DateTime(timezone=True), nullable=True)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    retry_count = db.Column(db.Integer, default=0, nullable=False)
    max_retries = db.Column(db.Integer, default=3, nullable=False)
    last_error = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    message = db.relationship("EmailMessage", back_populates="jobs")
    account = db.relationship("GmailAccount")
    attempts = db.relationship("SendingAttempt", back_populates="job", cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "job_uid": self.job_uid,
            "message_id": self.message_id,
            "account_id": self.account_id,
            "account_email": self.account.email if self.account else None,
            "campaign_id": self.campaign_id,
            "to_email": self.message.to_email if self.message else None,
            "subject": self.message.subject if self.message else None,
            "gmail_message_id": self.message.gmail_message_id if self.message else None,
            "status": self.status,
            "scheduled_at": self.scheduled_at.isoformat() if self.scheduled_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "retry_count": self.retry_count,
            "max_retries": self.max_retries,
            "last_error": self.last_error,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class SendingAttempt(db.Model):
    __tablename__ = "sending_attempts"

    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey("sending_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    attempt_number = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(32), nullable=False)  # success, temporary_error, permanent_error
    gmail_message_id = db.Column(db.String(128), nullable=True)
    error_message = db.Column(db.Text, nullable=True)
    attempted_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    job = db.relationship("SendingJob", back_populates="attempts")
