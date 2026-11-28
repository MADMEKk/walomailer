import os
from flask import Flask, jsonify, send_from_directory
from app.config import Settings
from app.extensions import db, migrate, cors, limiter
from app.exceptions import AppError
from app.routes.auth import auth_bp
from app.routes.oauth import oauth_bp
from app.routes.api_v1 import api_v1_bp
from app.routes.warmup import warmup_bp
from app.services.auth_service import ensure_default_admin
from app.services.template_service import seed_default_templates
from app.services.queue_service import start_queue_worker


def create_app(config_override: dict | None = None, start_worker: bool = True) -> Flask:
    static_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist"))
    app = Flask(
        __name__,
        static_folder=static_dir if os.path.isdir(static_dir) else None,
        static_url_path="",
    )
    app.config.from_object(Settings)
    if config_override:
        app.config.update(config_override)

    db.init_app(app)
    migrate.init_app(app, db)
    cors.init_app(app, supports_credentials=True)
    limiter.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(oauth_bp)
    app.register_blueprint(api_v1_bp)
    app.register_blueprint(warmup_bp)

    @app.errorhandler(AppError)
    def handle_app_error(err: AppError):
        return jsonify({"error": err.code, "message": err.message}), err.status_code

    @app.errorhandler(404)
    def handle_not_found(err):
        if app.static_folder and os.path.isfile(os.path.join(app.static_folder, "index.html")):
            return send_from_directory(app.static_folder, "index.html")
        return jsonify({"error": "not_found", "message": "Resource not found."}), 404

    with app.app_context():
        from app import models  # noqa: F401
        db.create_all()
        ensure_default_admin(
            app.config.get("ADMIN_USERNAME", "admin"),
            app.config.get("ADMIN_PASSWORD", "changeme123!"),
        )
        seed_default_templates()

    if start_worker and not app.config.get("TESTING"):
        start_queue_worker(app)

    return app
