from flask import Blueprint, jsonify, request
from app.services.warmup_service import (
    add_seed_email,
    delete_seed_email,
    get_warmup_overview,
    refresh_account_dns,
    rescue_spam_for_account,
    run_rescue_cycle,
    run_warmup_cycle,
    run_warmup_for_account,
    update_warmup_profile,
)
from app.services.queue_service import pause_warmup_scheduler, resume_warmup_scheduler
from app.utils.auth_middleware import require_session_or_api_key

warmup_bp = Blueprint("warmup", __name__, url_prefix="/api/v1/warmup")


@warmup_bp.get("/overview")
@require_session_or_api_key("read")
def warmup_overview():
    return jsonify(get_warmup_overview())


@warmup_bp.put("/accounts/<int:account_id>")
@require_session_or_api_key("write")
def warmup_update_account(account_id: int):
    data = request.get_json(silent=True) or {}
    profile = update_warmup_profile(account_id, data)
    return jsonify({"profile": profile.to_dict()})


@warmup_bp.post("/accounts/<int:account_id>/run")
@require_session_or_api_key("write")
def warmup_run_account(account_id: int):
    data = request.get_json(silent=True) or {}
    batch_limit = max(1, min(2, int(data.get("batch_limit", 2))))
    result = run_warmup_for_account(account_id, batch_limit=batch_limit, enforce_cooldown=True)
    return jsonify(result)


@warmup_bp.post("/accounts/<int:account_id>/rescue")
@require_session_or_api_key("write")
def warmup_rescue_account(account_id: int):
    """Trigger a manual spam rescue scan for a single Gmail OAuth account."""
    result = rescue_spam_for_account(account_id)
    return jsonify(result)


@warmup_bp.post("/accounts/<int:account_id>/dns-check")
@require_session_or_api_key("read")
def warmup_dns_check(account_id: int):
    data = request.get_json(silent=True) or {}
    selector = (data.get("dkim_selector") or "").strip() or None
    result = refresh_account_dns(account_id, dkim_selector=selector)
    return jsonify(result)


@warmup_bp.post("/run-all")
@require_session_or_api_key("write")
def warmup_run_all():
    data = request.get_json(silent=True) or {}
    batch_limit = max(1, min(2, int(data.get("batch_limit", 1))))
    return jsonify(run_warmup_cycle(batch_per_account=batch_limit))


@warmup_bp.post("/rescue-all")
@require_session_or_api_key("write")
def warmup_rescue_all():
    """Scan all connected Gmail accounts for warmup emails stuck in spam."""
    return jsonify(run_rescue_cycle())


@warmup_bp.post("/auto/start")
@require_session_or_api_key("write")
def warmup_auto_start():
    """Resume the automatic background warmup scheduler."""
    return jsonify(resume_warmup_scheduler())


@warmup_bp.post("/auto/stop")
@require_session_or_api_key("write")
def warmup_auto_stop():
    """Pause the automatic background warmup scheduler."""
    return jsonify(pause_warmup_scheduler())


@warmup_bp.post("/seeds")
@require_session_or_api_key("write")
def warmup_add_seed():
    data = request.get_json(silent=True) or {}
    seed = add_seed_email(
        email=data.get("email", ""),
        provider_label=data.get("provider_label", "External"),
    )
    return jsonify({"seed": seed.to_dict()}), 201


@warmup_bp.delete("/seeds/<int:seed_id>")
@require_session_or_api_key("write")
def warmup_delete_seed(seed_id: int):
    delete_seed_email(seed_id)
    return jsonify({"status": "deleted"})
