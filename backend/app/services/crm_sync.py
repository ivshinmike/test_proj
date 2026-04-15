from __future__ import annotations

import logging

from app.config import get_settings
from app.log_context import bind_order_id
from app.services.audit import write_audit_event


logger = logging.getLogger(__name__)


def sync_order_to_crm(order: dict[str, str]) -> dict[str, str]:
    """
    Try to sync the order to a CRM provider.

    Current implementation records the sync attempt and leaves a clear extension
    point for Airtable or Google Sheets providers.
    """
    settings = get_settings()
    order_id = str(order["id"])

    with bind_order_id(order_id):
        if settings.crm_provider == "none":
            logger.info("CRM sync skipped order_id=%s provider=%s", order_id, settings.crm_provider)
            write_audit_event(
                actor_type="system",
                action="crm_sync_skipped",
                entity_type="order",
                entity_id=order_id,
                status="skipped",
                details={"provider": settings.crm_provider},
                order_id=order_id,
            )
            return {
                "status": "skipped",
                "provider": settings.crm_provider,
            }

        logger.warning("CRM sync provider is configured but not implemented provider=%s", settings.crm_provider)
        write_audit_event(
            actor_type="system",
            action="crm_sync_failed",
            entity_type="order",
            entity_id=order_id,
            status="failed",
            details={
                "provider": settings.crm_provider,
                "reason": "provider_not_implemented",
            },
            order_id=order_id,
        )
        return {
            "status": "failed",
            "provider": settings.crm_provider,
        }
