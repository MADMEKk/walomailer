from datetime import date, datetime, timezone
from app.extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class WarmupProfile(db.Model):
    """Per-account warmup configuration, daily progress, and health metrics."""

    __tablename__ = "warmup_profiles"

    id = db.Column(db.Integer, primary_key=True)
    account_id = db.Column(
        db.Integer,
        db.ForeignKey("gmail_accounts.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    is_enabled = db.Column(db.Boolean, default=False, nullable=False)
    mode = db.Column(
        db.String(24), default="gradual", nullable=False
    )  # gradual, aggressive, maintenance, recovery
    start_volume = db.Column(db.Integer, default=5, nullable=False)
    daily_increment = db.Column(db.Integer, default=3, nullable=False)
    max_daily_volume = db.Column(db.Integer, default=40, nullable=False)
    reply_rate_target = db.Column(db.Integer, default=35, nullable=False)  # percent 0-100
    current_day = db.Column(db.Integer, default=1, nullable=False)
    daily_sent = db.Column(db.Integer, default=0, nullable=False)
    daily_replied = db.Column(db.Integer, default=0, nullable=False)
    daily_counter_date = db.Column(db.Date, default=date.today, nullable=False)
    total_sent = db.Column(db.Integer, default=0, nullable=False)
    total_replied = db.Column(db.Integer, default=0, nullable=False)
    total_rescued = db.Column(db.Integer, default=0, nullable=False)
    health_score = db.Column(db.Integer, default=70, nullable=False)
    dns_status = db.Column(db.JSON, default=dict, nullable=False)
    started_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_run_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    account = db.relationship("GmailAccount", backref=db.backref("warmup_profile", uselist=False, cascade="all, delete-orphan"))

    def compute_today_target(self) -> int:
        """Calculate today's warmup sending cap based on mode and current warmup day."""
        if self.mode == "maintenance":
            return min(self.start_volume, self.max_daily_volume)
        if self.mode == "recovery":
            # Recovery mode stays conservative (half increment) to rebuild reputation safely
            step = max(1, self.daily_increment // 2)
            return min(self.start_volume + (self.current_day - 1) * step, max(15, self.max_daily_volume // 2))
        if self.mode == "aggressive":
            step = max(self.daily_increment, 5)
            return min(self.start_volume + (self.current_day - 1) * step, self.max_daily_volume)
        return min(self.start_volume + (self.current_day - 1) * self.daily_increment, self.max_daily_volume)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "account_id": self.account_id,
            "is_enabled": self.is_enabled,
            "mode": self.mode,
            "start_volume": self.start_volume,
            "daily_increment": self.daily_increment,
            "max_daily_volume": self.max_daily_volume,
            "reply_rate_target": self.reply_rate_target,
            "current_day": self.current_day,
            "today_target": self.compute_today_target(),
            "daily_sent": self.daily_sent,
            "daily_replied": self.daily_replied,
            "daily_counter_date": self.daily_counter_date.isoformat() if self.daily_counter_date else None,
            "total_sent": self.total_sent,
            "total_replied": self.total_replied,
            "total_rescued": self.total_rescued,
            "health_score": self.health_score,
            "dns_status": self.dns_status or {},
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "last_run_at": self.last_run_at.isoformat() if self.last_run_at else None,
        }


class WarmupSeedEmail(db.Model):
    """External seed inboxes (e.g. personal Gmail/Outlook/GMX) for P2P warmup diversity."""

    __tablename__ = "warmup_seed_emails"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    provider_label = db.Column(db.String(64), default="External", nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "email": self.email,
            "provider_label": self.provider_label,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class WarmupLog(db.Model):
    """Audit trail of every warmup email, thread reply, and spam rescue action."""

    __tablename__ = "warmup_logs"

    id = db.Column(db.Integer, primary_key=True)
    account_id = db.Column(db.Integer, db.ForeignKey("gmail_accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_email = db.Column(db.String(255), nullable=False)
    recipient_email = db.Column(db.String(255), nullable=False)
    subject = db.Column(db.String(500), nullable=False)
    action_type = db.Column(db.String(24), default="sent", nullable=False)  # sent, replied, rescued, failed
    message_id_header = db.Column(db.String(255), nullable=True)
    error_message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "account_id": self.account_id,
            "sender_email": self.sender_email,
            "recipient_email": self.recipient_email,
            "subject": self.subject,
            "action_type": self.action_type,
            "message_id_header": self.message_id_header,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
