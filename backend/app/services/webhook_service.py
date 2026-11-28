import json
import uuid
from datetime import datetime, timezone
import requests
from app.extensions import db
from app.models import WebhookEndpoint, WebhookEvent
from app.utils.security import sign_webhook_payload


def emit_webhook_event(
    event_name: str,
    object_id: int | str,
    status: str,
    metadata: dict | None = None,
) -> None:
    """Dispatch an outgoing webhook event to all matching active endpoints."""
    endpoints = WebhookEndpoint.query.filter_by(is_active=True).all()
    if not endpoints:
        return

    now = datetime.now(timezone.utc)
    for ep in endpoints:
        subscribed = ep.events or ["*"]
        if "*" not in subscribed and event_name not in subscribed:
            continue

        event_id = str(uuid.uuid4())
        payload = {
            "event": event_name,
            "event_id": event_id,
            "timestamp": now.isoformat(),
            "object_id": object_id,
            "status": status,
            "metadata": metadata or {},
        }
        event_row = WebhookEvent(
            event_id=event_id,
            endpoint_id=ep.id,
            event_name=event_name,
            payload=payload,
            status="pending",
        )
        db.session.add(event_row)
        db.session.flush()

        payload_bytes = json.dumps(payload).encode("utf-8")
        signature = sign_webhook_payload(ep.secret, payload_bytes)
        headers = {
            "Content-Type": "application/json",
            "X-GmailManager-Event": event_name,
            "X-GmailManager-Event-ID": event_id,
            "X-GmailManager-Signature": f"sha256={signature}",
        }
        try:
            resp = requests.post(ep.url, data=payload_bytes, headers=headers, timeout=5)
            event_row.response_code = resp.status_code
            if 200 <= resp.status_code < 300:
                event_row.status = "delivered"
                event_row.delivered_at = datetime.now(timezone.utc)
            else:
                event_row.status = "failed"
                event_row.last_error = f"HTTP {resp.status_code}"
        except Exception as exc:
            event_row.status = "failed"
            event_row.last_error = str(exc)

    db.session.commit()
