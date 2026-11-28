import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Centralized application configuration loaded from environment variables."""

    APP_NAME: str = os.getenv("APP_NAME", "Gmail Manager")
    FLASK_ENV: str = os.getenv("FLASK_ENV", "development")
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")
    ENCRYPTION_KEY: str = os.getenv("ENCRYPTION_KEY", "")
    APP_TIMEZONE: str = os.getenv("APP_TIMEZONE", "UTC")
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "5000"))

    SQLALCHEMY_DATABASE_URI: str = os.getenv("DATABASE_URL", "sqlite:///gmail_manager.db")
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False
    MAX_CONTENT_LENGTH: int = 16 * 1024 * 1024  # 16 MB max upload

    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET: str = os.getenv("GOOGLE_CLIENT_SECRET", "")
    OAUTH_REDIRECT_URI: str = os.getenv(
        "OAUTH_REDIRECT_URI", "http://localhost:5000/api/oauth/callback"
    )

    ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "changeme123!")

    DEFAULT_DAILY_TARGET: int = int(os.getenv("DEFAULT_DAILY_TARGET", "10"))
    DEFAULT_MIN_DELAY_SECONDS: int = int(os.getenv("DEFAULT_MIN_DELAY_SECONDS", "5"))
    QUEUE_POLL_INTERVAL_SECONDS: int = int(os.getenv("QUEUE_POLL_INTERVAL_SECONDS", "5"))

    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    SESSION_COOKIE_SECURE: bool = os.getenv("FLASK_ENV", "development") == "production"
