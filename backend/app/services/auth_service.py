from datetime import datetime, timezone
from flask import session, request
from app.extensions import db
from app.models import User, AuditLog, ApplicationSetting
from app.exceptions import AuthenticationError, ValidationError


def log_audit(
    action: str,
    actor: str = "system",
    resource_type: str | None = None,
    resource_id: str | int | None = None,
    details: str | None = None,
    user_id: int | None = None,
) -> None:
    """Record an audit log entry for sensitive operations."""
    entry = AuditLog(
        user_id=user_id,
        actor=actor,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        details=details,
        ip_address=request.remote_addr if request else None,
    )
    db.session.add(entry)
    db.session.commit()


def ensure_default_admin(username: str, password: str) -> None:
    """Create the initial admin user if no users exist."""
    if User.query.count() == 0:
        user = User(username=username, is_admin=True, is_active=True)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()


def authenticate_user(username: str, password: str) -> User:
    """Verify username and password, update last_login_at, and set session."""
    if not username or not password:
        raise ValidationError("Username and password are required.")
    user = User.query.filter_by(username=username, is_active=True).first()
    if not user or not user.check_password(password):
        raise AuthenticationError("Invalid username or password.")
    user.last_login_at = datetime.now(timezone.utc)
    db.session.commit()
    session["user_id"] = user.id
    session["username"] = user.username
    log_audit("user.login", actor=user.username, resource_type="user", resource_id=user.id, user_id=user.id)
    return user


def logout_user() -> None:
    username = session.get("username", "unknown")
    user_id = session.get("user_id")
    session.clear()
    if user_id:
        log_audit("user.logout", actor=username, resource_type="user", resource_id=user_id, user_id=user_id)


def get_current_user() -> User | None:
    user_id = session.get("user_id")
    if not user_id:
        return None
    return User.query.filter_by(id=user_id, is_active=True).first()


def get_setting(key: str, default: str | None = None) -> str | None:
    row = ApplicationSetting.query.filter_by(key=key).first()
    return row.value if row else default


def set_setting(key: str, value: str, description: str | None = None) -> ApplicationSetting:
    row = ApplicationSetting.query.filter_by(key=key).first()
    if row:
        row.value = value
        if description:
            row.description = description
    else:
        row = ApplicationSetting(key=key, value=value, description=description)
        db.session.add(row)
    db.session.commit()
    return row
