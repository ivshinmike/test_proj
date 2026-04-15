from __future__ import annotations

import asyncio
import json
import logging

from app.config import get_settings
from app.database.repository import (
    get_order_by_id,
    get_next_pending_queue_item,
    update_order_status,
    update_queue_item_status,
)
from app.log_context import bind_order_id
from app.services.audit import write_audit_event
from app.services.crm_sync import sync_order_to_crm


logger = logging.getLogger(__name__)


def process_next_queue_item() -> bool:
    """
    Process one queue item.

    Returns True when an item was processed, otherwise False.
    """
    settings = get_settings()
    queue_item = get_next_pending_queue_item(settings.database_path)
    if queue_item is None:
        return False

    queue_item_id = int(queue_item["id"])
    order_id = str(queue_item["order_id"])

    with bind_order_id(order_id):
        try:
            order_before = get_order_by_id(settings.database_path, order_id)
            final_order_status = "needs_clarification" if order_before and order_before["status"] == "needs_clarification" else "processed"

            update_queue_item_status(settings.database_path, queue_item_id, "processing")
            update_order_status(settings.database_path, order_id, "processing")

            payload = str(queue_item["payload_json"] or "")
            source_channel = str(queue_item["source_channel"])

            # The worker validates payload structure and simulates the next business step.
            if source_channel == "web_form":
                json.loads(payload)
            elif source_channel == "email":
                if not payload.strip():
                    raise ValueError("Email payload is empty")

            if final_order_status == "processed" and order_before is not None:
                sync_order_to_crm(order_before)

            update_order_status(settings.database_path, order_id, final_order_status)
            update_queue_item_status(settings.database_path, queue_item_id, "processed", processed=True)
            logger.info("Processed queue item %s for order %s", queue_item_id, order_id)
            return True
        except Exception as error:
            update_queue_item_status(
                settings.database_path,
                queue_item_id,
                "failed",
                error_message=str(error),
                processed=True,
            )
            update_order_status(settings.database_path, order_id, "failed")
            write_audit_event(
                actor_type="system",
                action="queue_processing_failed",
                entity_type="processing_queue",
                entity_id=str(queue_item_id),
                status="failed",
                details={"error": str(error)},
                order_id=order_id,
            )
            logger.exception("Queue processing failed for item %s", queue_item_id)
            return True


async def run_queue_worker(stop_event: asyncio.Event) -> None:
    """Continuously process queue items in the background."""
    settings = get_settings()
    logger.info("Queue worker started with interval %s sec", settings.worker_poll_interval)

    while not stop_event.is_set():
        processed_any = process_next_queue_item()
        if not processed_any:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=settings.worker_poll_interval)
            except asyncio.TimeoutError:
                continue
