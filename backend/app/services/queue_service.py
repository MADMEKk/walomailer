from datetime import datetime, timezone
from flask import Flask
from app.extensions import db, scheduler
from app.models import SendingJob
from app.services.email_service import execute_sending_job
from app.services.webhook_service import emit_webhook_event


def recover_stuck_jobs() -> int:
    """Reset jobs left in 'processing' state after an unexpected restart."""
    stuck = SendingJob.query.filter_by(status="processing").all()
    for job in stuck:
        job.status = "pending"
    if stuck:
        db.session.commit()
    return len(stuck)


def process_due_jobs(app: Flask) -> None:
    """Poll the database for due pending jobs and execute them."""
    with app.app_context():
        now = datetime.now(timezone.utc)
        due_jobs = (
            SendingJob.query.filter(
                SendingJob.status == "pending",
                SendingJob.scheduled_at <= now,
            )
            .order_by(SendingJob.scheduled_at.asc())
            .limit(10)
            .all()
        )
        for job in due_jobs:
            success = execute_sending_job(job)
            event_name = "message.submitted" if success else (
                "quota.warning" if job.status == "paused" else "message.failed"
            )
            emit_webhook_event(
                event_name=event_name,
                object_id=job.message_id,
                status=job.message.status if job.message else job.status,
                metadata={"job_uid": job.job_uid, "account_id": job.account_id},
            )


def run_scheduled_warmup(app: Flask) -> None:
    """Trickle 1 warmup email per enabled account every 20 minutes."""
    from app.services.warmup_service import run_warmup_cycle
    with app.app_context():
        run_warmup_cycle(batch_per_account=1)


def run_scheduled_rescue(app: Flask) -> None:
    """Scan Gmail spam folders every 30 minutes and rescue stuck warmup messages.

    This is the most important step for building sender reputation: Gmail learns
    that messages from warming-up accounts belong in the inbox when they are
    repeatedly moved out of spam.
    """
    from app.services.warmup_service import run_rescue_cycle
    with app.app_context():
        run_rescue_cycle()


def get_warmup_scheduler_status() -> dict:
    """Return real APScheduler status for the automatic warmup job."""
    job = scheduler.get_job("warmup_worker") if scheduler.running else None
    if not job:
        return {"running": False, "paused": False, "next_run_at": None, "interval_minutes": 10}
    next_run = job.next_run_time.isoformat() if job.next_run_time else None
    return {
        "running": job.next_run_time is not None,
        "paused": job.next_run_time is None,
        "next_run_at": next_run,
        "interval_minutes": 10,
    }


def pause_warmup_scheduler() -> dict:
    """Pause the automatic warmup background job."""
    if scheduler.running and scheduler.get_job("warmup_worker"):
        scheduler.pause_job("warmup_worker")
    return get_warmup_scheduler_status()


def resume_warmup_scheduler() -> dict:
    """Resume the automatic warmup background job and schedule an immediate run."""
    from datetime import datetime, timedelta, timezone

    if scheduler.running and scheduler.get_job("warmup_worker"):
        scheduler.resume_job("warmup_worker")
        scheduler.modify_job(
            "warmup_worker",
            next_run_time=datetime.now(timezone.utc) + timedelta(seconds=5),
        )
    return get_warmup_scheduler_status()


def start_queue_worker(app: Flask) -> None:
    """Start APScheduler background worker and recover any interrupted jobs."""
    from datetime import datetime, timedelta, timezone

    with app.app_context():
        recover_stuck_jobs()
    if not scheduler.running:
        interval = app.config.get("QUEUE_POLL_INTERVAL_SECONDS", 5)
        scheduler.add_job(
            func=process_due_jobs,
            args=[app],
            trigger="interval",
            seconds=interval,
            id="queue_worker",
            replace_existing=True,
        )
        # Warmup trickle: 1 email per enabled account every 10 minutes, starting 15s after boot
        scheduler.add_job(
            func=run_scheduled_warmup,
            args=[app],
            trigger="interval",
            minutes=10,
            next_run_time=datetime.now(timezone.utc) + timedelta(seconds=15),
            id="warmup_worker",
            replace_existing=True,
        )
        # Spam rescue: pull warmup emails out of spam every 30 minutes
        scheduler.add_job(
            func=run_scheduled_rescue,
            args=[app],
            trigger="interval",
            minutes=30,
            id="rescue_worker",
            replace_existing=True,
        )
        scheduler.start()
