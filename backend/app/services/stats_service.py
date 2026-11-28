from datetime import date, datetime, timezone
from app.models import GmailAccount, EmailMessage, SendingJob, Contact, Campaign


def get_overview_stats() -> dict:
    today_start = datetime.combine(date.today(), datetime.min.time(), tzinfo=timezone.utc)
    return {
        "connected_accounts": GmailAccount.query.filter_by(connection_status="connected").count(),
        "emails_sent_today": SendingJob.query.filter(
            SendingJob.status == "completed",
            SendingJob.completed_at >= today_start,
        ).count(),
        "emails_pending": SendingJob.query.filter_by(status="pending").count(),
        "emails_failed": SendingJob.query.filter_by(status="failed").count(),
        "scheduled_emails": EmailMessage.query.filter_by(status="queued").count(),
        "total_recipients": Contact.query.count(),
        "active_campaigns": Campaign.query.filter(Campaign.status.in_(["running", "scheduled"])).count(),
    }


def get_recent_activity(limit: int = 15) -> list[dict]:
    jobs = SendingJob.query.order_by(SendingJob.created_at.desc()).limit(limit).all()
    return [j.to_dict() for j in jobs]
