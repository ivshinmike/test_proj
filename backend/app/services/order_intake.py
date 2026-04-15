from __future__ import annotations

import json
import logging
from pathlib import Path

from pydantic import ValidationError

from app.config import get_settings
from app.database.repository import create_order, create_order_message, enqueue_order, get_order_statistics, list_audit_logs, list_audit_logs_paginated, list_order_messages, list_orders, list_orders_paginated, list_queue_items
from app.log_context import bind_order_id
from app.models import IntakeChannel, OrderItem, OrderMessageRecord, OrderRecord, ParsedOrder, QueueItem, ValidationResult, WebOrderRequest, new_id
from app.services.email_parser import parse_order_from_email, parse_raw_email
from app.services.order_validation import generate_clarification, validate_parsed_order


logger = logging.getLogger(__name__)

DEMO_WEB_ORDERS = [
    WebOrderRequest(
        customer_name="ООО Альфа Demo",
        customer_email="ops@alpha-demo.example",
        customer_phone="+7 999 101 10 10",
        shipping_address="Москва, Пресненская набережная, 8",
        notes="Тестовый заказ из демо-магазина: комплект для отдела продаж.",
        items="Офисное кресло Pro, 4\nСтол Lite 140, 2",
    ),
    WebOrderRequest(
        customer_name="ИП Смирнова Demo",
        customer_email="smirnova.demo@example.com",
        customer_phone="+7 999 202 20 20",
        shipping_address="Казань, улица Баумана, 12",
        notes="Тестовый заказ из демо-магазина: рабочие места для новой команды.",
        items="Лампа Smart LED, 6\nТумба Box 3, 3",
    ),
    WebOrderRequest(
        customer_name="ООО Северный Офис",
        customer_email="buyer@nord-office.example",
        customer_phone="+7 999 303 30 30",
        shipping_address="Екатеринбург, улица Малышева, 51",
        notes="Тестовый заказ из демо-магазина: быстрая проверка dashboard и очереди.",
        items="Стол Lite 140, 5\nОфисное кресло Pro, 5\nЛампа Smart LED, 5",
    ),
]


def _items_to_json(items: list[OrderItem]) -> str:
    return json.dumps([item.model_dump() for item in items], ensure_ascii=False)


def _validation_to_json(validation: ValidationResult) -> str:
    return json.dumps(
        {
            "is_valid": validation.is_valid,
            "missing_fields": validation.missing_fields,
            "invalid_fields": validation.invalid_fields,
        },
        ensure_ascii=False,
    )


def _clarification_questions_to_json(validation: ValidationResult) -> str:
    return json.dumps(validation.clarification_questions, ensure_ascii=False)


def _resolve_order_status(validation: ValidationResult) -> str:
    return "queued" if validation.is_valid else "needs_clarification"


def _build_order_record(
    order_id: str,
    source_channel: IntakeChannel,
    parsed_order: ParsedOrder,
    validation: ValidationResult,
    raw_payload: str,
) -> OrderRecord:
    return OrderRecord(
        id=order_id,
        source_channel=source_channel,
        customer_name=parsed_order.customer_name,
        customer_email=str(parsed_order.customer_email) if parsed_order.customer_email else None,
        customer_phone=parsed_order.customer_phone,
        shipping_address=parsed_order.shipping_address,
        items_json=_items_to_json(parsed_order.items),
        notes=parsed_order.notes,
        raw_payload=raw_payload,
        validation_json=_validation_to_json(validation),
        clarification_questions_json=_clarification_questions_to_json(validation),
        customer_reply_text=validation.customer_reply_text,
        status=_resolve_order_status(validation),
    )


def intake_email_order(raw_email: str) -> dict[str, object]:
    """Parse email, create an order and push it to the queue."""
    settings = get_settings()
    order_id = new_id()
    with bind_order_id(order_id):
        parsed_email = parse_raw_email(raw_email)
        logger.info(
            "Email intake started sender=%s subject=%s",
            parsed_email.sender,
            parsed_email.subject,
        )
        parsed_order = parse_order_from_email(raw_email)
        validation = generate_clarification(parsed_order, validate_parsed_order(parsed_order))
        order = _build_order_record(order_id, "email", parsed_order, validation, raw_email)

        create_order(settings.database_path, order)
        create_order_message(
            settings.database_path,
            OrderMessageRecord(
                order_id=order.id,
                source_channel="email",
                direction="inbound",
                message_type="customer_email",
                subject=parsed_email.subject,
                body=parsed_email.body or raw_email,
                metadata_json=json.dumps({"from": parsed_email.sender}, ensure_ascii=False),
            ),
        )
        queue_id = enqueue_order(
            settings.database_path,
            QueueItem(
                order_id=order.id,
                source_channel="email",
                payload_json=order.raw_payload,
            ),
        )
        logger.info(
            "Email intake stored order_id=%s queue_id=%s status=%s valid=%s",
            order.id,
            queue_id,
            order.status,
            validation.is_valid,
        )

    return {
        "order": order.model_dump(),
        "queue_item_id": queue_id,
        "validation": validation.model_dump(),
    }


def intake_email_file(filename: str, raw_bytes: bytes) -> dict[str, object]:
    """Decode an uploaded .eml file and reuse the raw email intake flow."""
    if Path(filename).suffix.lower() != ".eml":
        raise ValueError("Only .eml files are supported")

    logger.info("Email file intake started filename=%s size_bytes=%s", filename, len(raw_bytes))
    for encoding in ("utf-8", "utf-8-sig", "cp1251", "latin-1"):
        try:
            logger.info("Email file decoded filename=%s encoding=%s", filename, encoding)
            return intake_email_order(raw_bytes.decode(encoding))
        except UnicodeDecodeError:
            continue

    raise ValueError("Could not decode uploaded .eml file")


def intake_web_order(payload: WebOrderRequest) -> dict[str, object]:
    """Create an order from the web form and push it to the queue."""
    settings = get_settings()
    order_id = new_id()
    with bind_order_id(order_id):
        logger.info(
            "Web form intake started customer_name=%s customer_email=%s",
            payload.customer_name,
            payload.customer_email,
        )
        items, item_invalid_fields = parse_items_text(payload.items)
        parsed_order = ParsedOrder(
            customer_name=payload.customer_name,
            customer_email=payload.customer_email,
            customer_phone=payload.customer_phone,
            shipping_address=payload.shipping_address,
            notes=payload.notes,
            items=items,
        )

        raw_payload = payload.model_dump_json()
        validation = validate_parsed_order(parsed_order)
        if item_invalid_fields:
            validation = validation.model_copy(
                update={
                    "is_valid": False,
                    "invalid_fields": sorted(set(validation.invalid_fields + item_invalid_fields)),
                }
            )
        validation = generate_clarification(parsed_order, validation)
        order = _build_order_record(order_id, "web_form", parsed_order, validation, raw_payload)

        create_order(settings.database_path, order)
        create_order_message(
            settings.database_path,
            OrderMessageRecord(
                order_id=order.id,
                source_channel="web_form",
                direction="inbound",
                message_type="web_form_submission",
                body=raw_payload,
                metadata_json=json.dumps(
                    {
                        "customer_name": payload.customer_name,
                        "customer_email": payload.customer_email,
                    },
                    ensure_ascii=False,
                ),
            ),
        )
        queue_id = enqueue_order(
            settings.database_path,
            QueueItem(
                order_id=order.id,
                source_channel="web_form",
                payload_json=raw_payload,
            ),
        )
        logger.info(
            "Web form intake stored order_id=%s queue_id=%s status=%s valid=%s",
            order.id,
            queue_id,
            order.status,
            validation.is_valid,
        )

    return {
        "order": order.model_dump(),
        "queue_item_id": queue_id,
        "validation": validation.model_dump(),
    }


def seed_demo_orders() -> dict[str, object]:
    """Create several valid demo orders for dashboards and QA checks."""
    created_orders = [intake_web_order(payload) for payload in DEMO_WEB_ORDERS]
    logger.info("Seeded demo orders count=%s", len(created_orders))
    return {
        "created": len(created_orders),
        "orders": created_orders,
    }


def parse_items_text(items_text: str) -> tuple[list[OrderItem], list[str]]:
    """Convert textarea items into structured order lines."""
    parsed_items: list[OrderItem] = []
    invalid_fields: list[str] = []
    for line in items_text.splitlines():
        cleaned = line.strip()
        if not cleaned:
            continue

        if "," in cleaned:
            name, quantity = cleaned.rsplit(",", 1)
            try:
                parsed_items.append(OrderItem(name=name.strip(), quantity=int(quantity.strip())))
            except (ValueError, ValidationError):
                invalid_fields.append("items_format")
        else:
            try:
                parsed_items.append(OrderItem(name=cleaned, quantity=1))
            except ValidationError:
                invalid_fields.append("items_format")

    if invalid_fields:
        logger.warning("Web form item parsing detected invalid item format")
    return parsed_items, invalid_fields


def get_orders(
    search: str | None = None,
    status: str | None = None,
    source_channel: str | None = None,
) -> list[dict[str, str]]:
    settings = get_settings()
    return list_orders(
        settings.database_path,
        search=search,
        status=status,
        source_channel=source_channel,
    )


def get_orders_page(
    search: str | None = None,
    status: str | None = None,
    source_channel: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, object]:
    settings = get_settings()
    items, total = list_orders_paginated(
        settings.database_path,
        search=search,
        status=status,
        source_channel=source_channel,
        page=page,
        page_size=page_size,
    )
    return {
        "items": items,
        "total": total,
        "page": max(page, 1),
        "page_size": min(max(page_size, 1), 200),
    }


def get_queue() -> list[dict[str, str]]:
    settings = get_settings()
    return list_queue_items(settings.database_path)


def get_manager_statistics() -> dict[str, object]:
    settings = get_settings()
    return get_order_statistics(settings.database_path)


def get_order_messages(order_id: str) -> list[dict[str, str]]:
    settings = get_settings()
    return list_order_messages(settings.database_path, order_id)


def get_audit_logs(
    order_id: str | None = None,
    actor_type: str | None = None,
    action: str | None = None,
    status: str | None = None,
    request_id: str | None = None,
) -> list[dict[str, str]]:
    settings = get_settings()
    items, _total = list_audit_logs(
        settings.database_path,
        order_id=order_id,
        actor_type=actor_type,
        action=action,
        status=status,
        request_id=request_id,
    )
    return items


def get_audit_logs_page(
    order_id: str | None = None,
    actor_type: str | None = None,
    action: str | None = None,
    status: str | None = None,
    request_id: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, object]:
    settings = get_settings()
    items, total = list_audit_logs_paginated(
        settings.database_path,
        order_id=order_id,
        actor_type=actor_type,
        action=action,
        status=status,
        request_id=request_id,
        page=page,
        page_size=page_size,
    )
    return {
        "items": items,
        "total": total,
        "page": max(page, 1),
        "page_size": min(max(page_size, 1), 200),
    }
