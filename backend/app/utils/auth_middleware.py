from datetime import datetime, timezone
from functools import wraps
from flask import request, session, g
from app.extensions import db
from app.models import APIKey, User
from app.exceptions import AuthenticationError, AuthorizationError
from app.utils.security import hash_api_key


def require_session_or_api_key(permission: str = "read"):
    """Allow access via logged-in dashboard session OR valid Bearer API key."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user_id = session.get("user_id")
            if user_id:
                user = User.query.filter_by(id=user_id, is_active=True).first()
                if user:
                    g.current_user = user
                    g.actor = user.username
                    g.api_key = None
                    return fn(*args, **kwargs)

            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                raw_key = auth_header[7:].strip()
                key_hash = hash_api_key(raw_key)
                api_key = APIKey.query.filter_by(key_hash=key_hash, is_active=True).first()
                if not api_key:
                    raise AuthenticationError("Invalid or revoked API key.")
                if api_key.expires_at and api_key.expires_at < datetime.now(timezone.utc):
                    raise AuthenticationError("API key has expired.")
                perms = api_key.permissions or []
                if permission not in perms and "admin" not in perms:
                    raise AuthorizationError(f"API key lacks '{permission}' permission.")
                api_key.last_used_at = datetime.now(timezone.utc)
                db.session.commit()
                g.current_user = None
                g.actor = f"api_key:{api_key.name}"
                g.api_key = api_key
                return fn(*args, **kwargs)

            raise AuthenticationError("Authentication required.")

        return wrapper

    return decorator
