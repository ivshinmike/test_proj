from __future__ import annotations

import json
import logging

from app.config import get_settings
from app.database.repository import create_order_message, get_order_by_id
from app.log_context import bind_order_id
from app.models import ClarificationSendRequest, OrderMessageRecord
from app.services.audit import write_audit_event


logger = logging.getLogger(__name__)


def _build_email_subject(order_id: str) -> str:
    return f"Уточнение по заказу {order_id}"


def send_clarification_to_channel(order_id: str, payload: ClarificationSendRequest) -> dict[str, object]:
    """
    Send a clarification message back to the original channel.

    Current implementation stores a delivery record and simulates channel delivery,
    which keeps the workflow closed until real channel integrations are added.
    """
    settings = get_settings()
    order = get_order_by_id(settings.database_path, order_id)
    if order is None:
        raise ValueError("Order not found")

    message_text = (payload.message_text or order.get("customer_reply_text") or "").strip()
    if not message_text:
        raise ValueError("Clarification message is empty")

    source_channel = str(order["source_channel"])
    subject = _build_email_subject(order_id) if source_channel == "email" else None

    delivery_metadata = {
        "simulated_delivery": True,
        "target_channel": source_channel,
        "customer_email": order.get("customer_email"),
    }

    with bind_order_id(order_id):
        message_id = create_order_message(
            settings.database_path,
            OrderMessageRecord(
                order_id=order_id,
                source_channel=source_channel,  # type: ignore[arg-type]
                direction="outbound",
                message_type="clarification",
                subject=subject,
                body=message_text,
                delivery_status="sent",
                metadata_json=json.dumps(delivery_metadata, ensure_ascii=False),
            ),
        )
        logger.info(
            "Clarification sent order_id=%s message_id=%s channel=%s simulated=%s",
            order_id,
            message_id,
            source_channel,
            True,
        )
        write_audit_event(
            actor_type="operator",
            action="send_clarification",
            entity_type="order_message",
            entity_id=str(message_id),
            status="sent",
            details={
                "channel": source_channel,
                "simulated_delivery": True,
                "subject": subject,
            },
            order_id=order_id,
        )

    return {
        "message_id": message_id,
        "order_id": order_id,
        "channel": source_channel,
        "delivery_status": "sent",
        "message_text": message_text,
        "subject": subject,
        "simulated_delivery": True,
    }
