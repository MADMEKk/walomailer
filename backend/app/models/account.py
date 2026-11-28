from datetime import date
from app.extensions import db
from app.models.user import utcnow


class GmailAccount(db.Model):
    __tablename__ = "gmail_accounts"

    id = db.Column(db.Integer, primary_key=True)
    provider = db.Column(db.String(16), default="gmail", nullable=False)  # gmail, smtp
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    display_name = db.Column(db.String(255), nullable=True)
    profile_picture = db.Column(db.String(512), nullable=True)
    smtp_host = db.Column(db.String(255), nullable=True)
    smtp_port = db.Column(db.Integer, nullable=True)
    smtp_username = db.Column(db.String(255), nullable=True)
    smtp_use_tls = db.Column(db.Boolean, default=True, nullable=False)
    encrypted_smtp_password = db.Column(db.Text, nullable=True)
    connection_status = db.Column(
        db.String(32), default="connected", nullable=False
    )  # connected, disconnected, revoked, error
    is_enabled = db.Column(db.Boolean, default=True, nullable=False)
    daily_target = db.Column(db.Integer, default=10, nullable=False)
    daily_sent_count = db.Column(db.Integer, default=0, nullable=False)
    daily_counter_date = db.Column(db.Date, default=date.today, nullable=False)
    max_concurrent_jobs = db.Column(db.Integer, default=1, nullable=False)
    min_delay_seconds = db.Column(db.Integer, default=5, nullable=False)
    working_hours_start = db.Column(db.String(5), default="00:00", nullable=False)
    working_hours_end = db.Column(db.String(5), default="23:59", nullable=False)
    timezone = db.Column(db.String(64), default="UTC", nullable=False)
    last_auth_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_sent_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_error = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    credential = db.relationship(
        "OAuthCredential",
        back_populates="account",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def to_dict(self, pending_jobs: int = 0, failed_jobs: int = 0) -> dict:
        return {
            "id": self.id,
            "provider": self.provider,
            "email": self.email,
            "display_name": self.display_name,
            "profile_picture": self.profile_picture,
            "connection_status": self.connection_status,
            "is_enabled": self.is_enabled,
            "daily_target": self.daily_target,
            "daily_sent_count": self.daily_sent_count,
            "daily_counter_date": self.daily_counter_date.isoformat() if self.daily_counter_date else None,
            "max_concurrent_jobs": self.max_concurrent_jobs,
            "min_delay_seconds": self.min_delay_seconds,
            "working_hours_start": self.working_hours_start,
            "working_hours_end": self.working_hours_end,
            "timezone": self.timezone,
            "last_auth_at": self.last_auth_at.isoformat() if self.last_auth_at else None,
            "last_sent_at": self.last_sent_at.isoformat() if self.last_sent_at else None,
            "last_error": self.last_error,
            "token_valid": bool(self.credential and self.credential.is_valid),
            "pending_jobs": pending_jobs,
            "failed_jobs": failed_jobs,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class OAuthCredential(db.Model):
    __tablename__ = "oauth_credentials"

    id = db.Column(db.Integer, primary_key=True)
    account_id = db.Column(
        db.Integer, db.ForeignKey("gmail_accounts.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    encrypted_refresh_token = db.Column(db.Text, nullable=False)
    encrypted_access_token = db.Column(db.Text, nullable=True)
    token_expiry = db.Column(db.DateTime(timezone=True), nullable=True)
    scopes = db.Column(db.JSON, default=list, nullable=False)
    is_valid = db.Column(db.Boolean, default=True, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    account = db.relationship("GmailAccount", back_populates="credential")
