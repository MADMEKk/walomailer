from flask import Blueprint, jsonify, request
from app.services.auth_service import authenticate_user, logout_user, get_current_user, get_setting, set_setting
from app.utils.auth_middleware import require_session_or_api_key

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    user = authenticate_user(data.get("username", ""), data.get("password", ""))
    return jsonify({"user": user.to_dict()})


@auth_bp.route("/logout", methods=["POST"])
def logout():
    logout_user()
    return jsonify({"status": "ok"})


@auth_bp.route("/me", methods=["GET"])
def me():
    user = get_current_user()
    if not user:
        return jsonify({"user": None}), 401
    return jsonify({"user": user.to_dict()})


@auth_bp.route("/settings", methods=["GET", "PUT"])
@require_session_or_api_key("admin")
def app_settings():
    if request.method == "GET":
        return jsonify({
            "default_daily_target": get_setting("default_daily_target", "10"),
            "default_min_delay": get_setting("default_min_delay", "5"),
            "app_timezone": get_setting("app_timezone", "UTC"),
        })
    data = request.get_json(silent=True) or {}
    for k in ("default_daily_target", "default_min_delay", "app_timezone"):
        if k in data:
            set_setting(k, str(data[k]))
    return jsonify({"status": "ok"})
