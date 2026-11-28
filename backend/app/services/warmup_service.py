from datetime import date, datetime, timedelta, timezone
import random
from app.extensions import db
from app.models.account import GmailAccount
from app.models.warmup import WarmupLog, WarmupProfile, WarmupSeedEmail
from app.integrations.gmail.client import GmailClient
from app.integrations.smtp.client import SMTPClient
from app.services.account_service import get_account_by_id
from app.services.warmup_content import pick_warmup_email, pick_warmup_reply
from app.utils.dns_checker import inspect_domain_deliverability
from app.exceptions import ValidationError

# Subjects from warmup_content.py — used to scope the spam-rescue search query
WARMUP_SUBJECT_KEYWORDS = [
    "Rückfrage", "Termin", "Meeting", "Zeitplan", "Planung",
    "Erreichbarkeit", "Projektnotizen", "follow-up", "Update",
    "Rückmeldung", "Abstimmung",
]

# Minimum seconds between two manual "Run Batch" calls to prevent sending bursts
MIN_BATCH_COOLDOWN_SECONDS = 300  # 5 minutes


def get_or_create_profile(account_id: int) -> WarmupProfile:
    """Return existing WarmupProfile for an account or initialize defaults."""
    get_account_by_id(account_id)
    profile = WarmupProfile.query.filter_by(account_id=account_id).first()
    if not profile:
        profile = WarmupProfile(account_id=account_id)
        db.session.add(profile)
        db.session.commit()
    return profile


def reset_warmup_daily_counter(profile: WarmupProfile) -> None:
    """Advance warmup day and reset daily counters when a new calendar day starts."""
    today = date.today()
    if profile.daily_counter_date != today:
        if profile.is_enabled and profile.daily_sent > 0:
            profile.current_day += 1
        profile.daily_sent = 0
        profile.daily_replied = 0
        profile.daily_counter_date = today
        db.session.commit()


def compute_health_score(profile: WarmupProfile) -> int:
    """Compute 0-100 account warmup health score from DNS, engagement, and age."""
    dns_score = int((profile.dns_status or {}).get("score", 50))
    dns_pts = int(dns_score * 0.4)

    if profile.total_sent > 0:
        actual_reply_pct = (profile.total_replied / profile.total_sent) * 100
        target = max(1, profile.reply_rate_target)
        reply_pts = min(30, int((actual_reply_pct / target) * 30))
    else:
        reply_pts = 15

    maturity_pts = min(30, profile.current_day * 2)
    return max(0, min(100, dns_pts + reply_pts + maturity_pts))


def refresh_account_dns(account_id: int, dkim_selector: str | None = None) -> dict:
    """Run live DNS inspection for the account's domain and persist on its WarmupProfile."""
    account = get_account_by_id(account_id)
    profile = get_or_create_profile(account_id)
    result = inspect_domain_deliverability(account.email, dkim_selector=dkim_selector)
    profile.dns_status = result
    profile.health_score = compute_health_score(profile)
    db.session.commit()
    return result


def update_warmup_profile(account_id: int, data: dict) -> WarmupProfile:
    """Update per-account warmup settings and recalculate health score."""
    account = get_account_by_id(account_id)
    profile = get_or_create_profile(account_id)

    for field in (
        "is_enabled",
        "mode",
        "start_volume",
        "daily_increment",
        "max_daily_volume",
        "reply_rate_target",
        "current_day",
    ):
        if field in data and data[field] is not None:
            setattr(profile, field, data[field])

    if profile.mode not in ("gradual", "aggressive", "maintenance", "recovery"):
        raise ValidationError("Invalid warmup mode.")
    profile.start_volume = max(1, min(100, int(profile.start_volume)))
    profile.daily_increment = max(0, min(25, int(profile.daily_increment)))
    profile.max_daily_volume = max(profile.start_volume, min(200, int(profile.max_daily_volume)))
    profile.reply_rate_target = max(0, min(100, int(profile.reply_rate_target)))
    profile.current_day = max(1, int(profile.current_day))

    if profile.is_enabled and not profile.started_at:
        profile.started_at = datetime.now(timezone.utc)
    if not profile.dns_status:
        profile.dns_status = inspect_domain_deliverability(account.email)

    profile.health_score = compute_health_score(profile)
    db.session.commit()
    return profile


def _collect_peer_pool(exclude_account_id: int) -> list[dict]:
    """Gather eligible peer recipients from other connected accounts and external seeds."""
    peers: list[dict] = []
    other_accounts = GmailAccount.query.filter(
        GmailAccount.id != exclude_account_id,
        GmailAccount.connection_status == "connected",
        GmailAccount.is_enabled.is_(True),
    ).all()
    for acc in other_accounts:
        peers.append({"email": acc.email, "account": acc})

    seeds = WarmupSeedEmail.query.filter_by(is_active=True).all()
    for seed in seeds:
        peers.append({"email": seed.email, "account": None})
    return peers


def _build_client(account: GmailAccount):
    return SMTPClient(account) if account.provider == "smtp" else GmailClient(account)


def _send_thread_reply(
    sender_acc: GmailAccount,
    recipient_email: str,
    original_subject: str,
    original_msg_id: str,
    profile: WarmupProfile,
) -> None:
    """Send a natural thread reply from a peer account to simulate human engagement."""
    reply_subj, reply_body = pick_warmup_reply(original_subject)
    client = _build_client(sender_acc)
    # In-Reply-To + References = real email thread; without these it looks like two separate emails
    headers = {"In-Reply-To": original_msg_id, "References": original_msg_id} if original_msg_id else None
    try:
        reply_id = client.send_message(
            to_email=recipient_email,
            subject=reply_subj,
            body_text=reply_body,
            extra_headers=headers,
        )
        profile.daily_replied += 1
        profile.total_replied += 1
        db.session.add(
            WarmupLog(
                account_id=profile.account_id,
                sender_email=sender_acc.email,
                recipient_email=recipient_email,
                subject=reply_subj,
                action_type="replied",
                message_id_header=reply_id,
            )
        )
    except Exception as exc:
        db.session.add(
            WarmupLog(
                account_id=profile.account_id,
                sender_email=sender_acc.email,
                recipient_email=recipient_email,
                subject=reply_subj,
                action_type="failed",
                error_message=f"Reply failed: {exc}",
            )
        )


def rescue_spam_for_account(account_id: int) -> dict:
    """Use Gmail API to pull warmup emails out of spam on a Gmail account.

    This is the most important step: teaching Gmail's filter that our sender is
    trusted by programmatically rescuing stuck warmup messages from the spam folder.
    Only works for Gmail OAuth accounts (not SMTP-only accounts).
    """
    account = get_account_by_id(account_id)
    if account.provider != "gmail":
        return {"account_id": account_id, "rescued": 0, "skipped": "SMTP accounts cannot be scanned for spam"}
    if account.connection_status != "connected":
        return {"account_id": account_id, "rescued": 0, "skipped": "Account disconnected"}
    scopes = (account.credential.scopes if account.credential else []) or []
    if "https://www.googleapis.com/auth/gmail.modify" not in scopes and "https://mail.google.com/" not in scopes:
        return {
            "account_id": account_id,
            "rescued": 0,
            "error": f"{account.email} is missing gmail.modify permission — reconnect this Gmail account to enable spam rescue.",
        }

    try:
        client = GmailClient(account)
        rescued = client.rescue_spam_inbox(search_subject_keywords=WARMUP_SUBJECT_KEYWORDS, max_rescue=25)
        profile = get_or_create_profile(account_id)
        profile.total_rescued += rescued
        profile.health_score = compute_health_score(profile)
        db.session.commit()
        if rescued > 0:
            db.session.add(
                WarmupLog(
                    account_id=account_id,
                    sender_email="[system]",
                    recipient_email=account.email,
                    subject=f"[Spam Rescue] Moved {rescued} message(s) to inbox",
                    action_type="rescued",
                )
            )
            db.session.commit()
        return {"account_id": account_id, "rescued": rescued}
    except Exception as exc:
        return {"account_id": account_id, "rescued": 0, "error": str(exc)}


def run_rescue_cycle() -> dict:
    """Run spam rescue across all connected Gmail OAuth accounts."""
    accounts = GmailAccount.query.filter(
        GmailAccount.provider == "gmail",
        GmailAccount.connection_status == "connected",
        GmailAccount.is_enabled.is_(True),
    ).all()
    results = []
    for acc in accounts:
        results.append(rescue_spam_for_account(acc.id))
    return {"processed": len(results), "results": results}


def run_warmup_for_account(account_id: int, batch_limit: int = 2, enforce_cooldown: bool = False) -> dict:
    """Execute one warmup batch for a single account respecting its daily ramp-up cap."""
    account = get_account_by_id(account_id)
    profile = get_or_create_profile(account_id)
    reset_warmup_daily_counter(profile)

    if not profile.is_enabled:
        return {"account_id": account_id, "sent": 0, "replied": 0, "skipped": "Warmup is disabled"}
    if account.connection_status != "connected" or not account.is_enabled:
        return {"account_id": account_id, "sent": 0, "replied": 0, "skipped": "Account disconnected or disabled"}

    today_target = profile.compute_today_target()
    remaining = max(0, today_target - profile.daily_sent)
    if remaining == 0:
        return {"account_id": account_id, "sent": 0, "replied": 0, "skipped": "Daily warmup target reached"}

    peers = _collect_peer_pool(account_id)
    if not peers:
        raise ValidationError(
            "No warmup peer recipients available. Connect another account or add an external seed email."
        )

    # Cap each batch to max 2 to avoid sudden volume spikes
    to_send = min(min(batch_limit, 2), remaining)
    client = _build_client(account)
    sent_count = 0
    replied_count = 0

    for _ in range(to_send):
        peer = random.choice(peers)
        subject, body = pick_warmup_email()
        try:
            msg_id = client.send_message(to_email=peer["email"], subject=subject, body_text=body)
            profile.daily_sent += 1
            profile.total_sent += 1
            sent_count += 1
            db.session.add(
                WarmupLog(
                    account_id=account.id,
                    sender_email=account.email,
                    recipient_email=peer["email"],
                    subject=subject,
                    action_type="sent",
                    message_id_header=msg_id,
                )
            )
            # Probabilistic threaded reply from a peer Gmail account to simulate engagement
            if peer["account"] is not None and random.randint(1, 100) <= profile.reply_rate_target:
                _send_thread_reply(peer["account"], account.email, subject, msg_id, profile)
                replied_count += 1
        except Exception as exc:
            db.session.add(
                WarmupLog(
                    account_id=account.id,
                    sender_email=account.email,
                    recipient_email=peer["email"],
                    subject=subject,
                    action_type="failed",
                    error_message=str(exc),
                )
            )

    profile.last_run_at = datetime.now(timezone.utc)
    profile.health_score = compute_health_score(profile)
    db.session.commit()
    return {"account_id": account_id, "sent": sent_count, "replied": replied_count, "today_target": today_target}


def run_warmup_cycle(batch_per_account: int = 1) -> dict:
    """Background trickle: 1 email per enabled account per scheduler tick (every 20 min).

    batch_per_account is intentionally capped at 1 here — spread across the day this
    produces a natural low-volume pattern that doesn't trigger burst detection.
    """
    profiles = WarmupProfile.query.filter_by(is_enabled=True).all()
    results = []
    for prof in profiles:
        try:
            # Background scheduler bypasses the manual-use cooldown
            res = run_warmup_for_account(prof.account_id, batch_limit=1, enforce_cooldown=False)
            results.append(res)
        except ValidationError as exc:
            results.append({"account_id": prof.account_id, "sent": 0, "error": exc.message})
    return {"processed": len(profiles), "results": results}


def _build_daily_chart(days: int = 14) -> list[dict]:
    start_dt = datetime.now(timezone.utc) - timedelta(days=days - 1)
    logs = WarmupLog.query.filter(WarmupLog.created_at >= start_dt).all()
    buckets: dict[str, dict] = {}
    for i in range(days):
        d = (date.today() - timedelta(days=days - 1 - i)).isoformat()
        buckets[d] = {"date": d, "sent": 0, "replied": 0, "rescued": 0, "failed": 0}
    for log in logs:
        key = log.created_at.date().isoformat() if log.created_at else None
        if key in buckets and log.action_type in buckets[key]:
            buckets[key][log.action_type] += 1
    return list(buckets.values())


def get_warmup_overview() -> dict:
    """Return complete warmup dashboard payload: KPIs, account profiles, seeds, chart, and logs."""
    accounts = GmailAccount.query.order_by(GmailAccount.id.asc()).all()
    account_items = []
    active_count = 0
    sent_today = 0
    target_today = 0
    replied_today = 0
    health_scores: list[int] = []

    for acc in accounts:
        prof = get_or_create_profile(acc.id)
        reset_warmup_daily_counter(prof)
        if prof.is_enabled:
            active_count += 1
            target_today += prof.compute_today_target()
        sent_today += prof.daily_sent
        replied_today += prof.daily_replied
        health_scores.append(prof.health_score)
        item = acc.to_dict()
        item["warmup"] = prof.to_dict()
        account_items.append(item)

    seeds = [s.to_dict() for s in WarmupSeedEmail.query.order_by(WarmupSeedEmail.id.desc()).all()]
    recent_logs = [
        log.to_dict()
        for log in WarmupLog.query.order_by(WarmupLog.created_at.desc()).limit(50).all()
    ]
    avg_health = round(sum(health_scores) / len(health_scores)) if health_scores else 0

    from app.services.queue_service import get_warmup_scheduler_status

    return {
        "auto_warmup": get_warmup_scheduler_status(),
        "summary": {
            "active_accounts": active_count,
            "total_accounts": len(accounts),
            "sent_today": sent_today,
            "target_today": target_today,
            "replied_today": replied_today,
            "avg_health_score": avg_health,
            "seed_count": len(seeds),
        },
        "accounts": account_items,
        "seeds": seeds,
        "daily_chart": _build_daily_chart(14),
        "recent_logs": recent_logs,
    }


def add_seed_email(email: str, provider_label: str = "External") -> WarmupSeedEmail:
    clean = (email or "").strip().lower()
    if "@" not in clean or "." not in clean.split("@")[-1]:
        raise ValidationError("Valid email address is required.")
    existing = WarmupSeedEmail.query.filter_by(email=clean).first()
    if existing:
        existing.is_active = True
        existing.provider_label = provider_label or existing.provider_label
        db.session.commit()
        return existing
    seed = WarmupSeedEmail(email=clean, provider_label=(provider_label or "External").strip())
    db.session.add(seed)
    db.session.commit()
    return seed


def delete_seed_email(seed_id: int) -> None:
    seed = db.session.get(WarmupSeedEmail, seed_id)
    if seed:
        db.session.delete(seed)
        db.session.commit()
