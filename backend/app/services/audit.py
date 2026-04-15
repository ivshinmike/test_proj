from __future__ import annotations

import json
import logging

from app.config import get_settings
from app.database.repository import create_audit_log
from app.log_context import get_order_id, get_request_id
from app.models import AuditLogRecord


audit_logger = logging.getLogger("audit")


def write_audit_event(
    *,
    actor_type: str,
    action: str,
    entity_type: str,
    entity_id: str | None,
    status: str,
    details: dict[str, object] | None = None,
    order_id: str | None = None,
) -> int:
    """Write one audit event to both SQLite and a dedicated audit log."""
    settings = get_settings()
    resolved_order_id = order_id or get_order_id()
    request_id = get_request_id()
    details_json = json.dumps(details or {}, ensure_ascii=False)

    audit_log_id = create_audit_log(
        settings.database_path,
        AuditLogRecord(
            request_id=request_id,
            order_id=resolved_order_id if resolved_order_id != "-" else None,
            actor_type=actor_type,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            status=status,
            details_json=details_json,
        ),
    )

    audit_logger.info(
        "Audit event recorded",
        extra={
            "audit": True,
            "actor_type": actor_type,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "request_id": request_id,
            "order_id": resolved_order_id,
        },
    )
    return audit_log_id
