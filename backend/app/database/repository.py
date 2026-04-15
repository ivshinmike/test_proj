from __future__ import annotations

from app.database.connection import get_connection
from app.models import AuditLogRecord, OrderMessageRecord, OrderRecord, QueueItem, now_iso


def create_order(database_path: str, order: OrderRecord) -> str:
    """Save an intake order."""
    with get_connection(database_path) as connection:
        connection.execute(
            """
            INSERT INTO orders (
                id, source_channel, customer_name, customer_email, customer_phone,
                shipping_address, items_json, notes, raw_payload, validation_json,
                clarification_questions_json, customer_reply_text, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order.id,
                order.source_channel,
                order.customer_name,
                order.customer_email,
                order.customer_phone,
                order.shipping_address,
                order.items_json,
                order.notes,
                order.raw_payload,
                order.validation_json,
                order.clarification_questions_json,
                order.customer_reply_text,
                order.status,
                order.created_at,
                order.updated_at,
            ),
        )
        connection.commit()
    return order.id


def enqueue_order(database_path: str, queue_item: QueueItem) -> int:
    """Put an order into the unified processing queue."""
    with get_connection(database_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO processing_queue (
                order_id, source_channel, payload_json, status,
                error_message, created_at, processed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                queue_item.order_id,
                queue_item.source_channel,
                queue_item.payload_json,
                queue_item.status,
                queue_item.error_message,
                queue_item.created_at,
                queue_item.processed_at,
            ),
        )
        connection.commit()
        return int(cursor.lastrowid)


def create_order_message(database_path: str, message: OrderMessageRecord) -> int:
    """Persist one inbound or outbound message in the order history."""
    with get_connection(database_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO order_messages (
                order_id, source_channel, direction, message_type, subject,
                body, delivery_status, metadata_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message.order_id,
                message.source_channel,
                message.direction,
                message.message_type,
                message.subject,
                message.body,
                message.delivery_status,
                message.metadata_json,
                message.created_at,
            ),
        )
        connection.commit()
        return int(cursor.lastrowid)


def create_audit_log(database_path: str, audit_log: AuditLogRecord) -> int:
    """Persist one audit event."""
    with get_connection(database_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO audit_logs (
                request_id, order_id, actor_type, action, entity_type,
                entity_id, status, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                audit_log.request_id,
                audit_log.order_id,
                audit_log.actor_type,
                audit_log.action,
                audit_log.entity_type,
                audit_log.entity_id,
                audit_log.status,
                audit_log.details_json,
                audit_log.created_at,
            ),
        )
        connection.commit()
        return int(cursor.lastrowid)


def list_audit_logs(
    database_path: str,
    order_id: str | None = None,
    actor_type: str | None = None,
    action: str | None = None,
    status: str | None = None,
    request_id: str | None = None,
) -> tuple[list[dict[str, str]], int]:
    """Return paginated audit events with optional filters."""
    return list_audit_logs_paginated(
        database_path=database_path,
        order_id=order_id,
        actor_type=actor_type,
        action=action,
        status=status,
        request_id=request_id,
        page=1,
        page_size=200,
    )


def list_audit_logs_paginated(
    database_path: str,
    order_id: str | None = None,
    actor_type: str | None = None,
    action: str | None = None,
    status: str | None = None,
    request_id: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[dict[str, str]], int]:
    """Return paginated audit events with optional filters."""
    query = """
        SELECT id, request_id, order_id, actor_type, action, entity_type,
               entity_id, status, details_json, created_at
        FROM audit_logs
    """
    count_query = "SELECT COUNT(*) AS total FROM audit_logs"
    conditions: list[str] = []
    params: list[object] = []

    if order_id:
        conditions.append("order_id = ?")
        params.append(order_id)
    if actor_type:
        conditions.append("actor_type = ?")
        params.append(actor_type)
    if action:
        conditions.append("action = ?")
        params.append(action)
    if status:
        conditions.append("status = ?")
        params.append(status)
    if request_id:
        conditions.append("request_id = ?")
        params.append(request_id)

    if conditions:
        where_clause = " WHERE " + " AND ".join(conditions)
        query += where_clause
        count_query += where_clause

    safe_page = max(page, 1)
    safe_page_size = min(max(page_size, 1), 200)
    offset = (safe_page - 1) * safe_page_size

    query += " ORDER BY id DESC LIMIT ? OFFSET ?"

    with get_connection(database_path) as connection:
        total_row = connection.execute(count_query, tuple(params)).fetchone()
        rows = connection.execute(query, tuple(params + [safe_page_size, offset])).fetchall()

    total = int(total_row["total"]) if total_row else 0
    return [dict(row) for row in rows], total


def list_orders(
    database_path: str,
    search: str | None = None,
    status: str | None = None,
    source_channel: str | None = None,
) -> list[dict[str, str]]:
    """Return filtered intake orders."""
    rows, _total = list_orders_paginated(
        database_path=database_path,
        search=search,
        status=status,
        source_channel=source_channel,
        page=1,
        page_size=200,
    )
    return rows


def list_orders_paginated(
    database_path: str,
    search: str | None = None,
    status: str | None = None,
    source_channel: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[dict[str, str]], int]:
    """Return paginated intake orders with filters and search."""
    query = """
        SELECT id, source_channel, customer_name, customer_email, customer_phone,
               shipping_address, items_json, notes, validation_json,
               clarification_questions_json, customer_reply_text, status, created_at, updated_at
        FROM orders
    """
    count_query = "SELECT COUNT(*) AS total FROM orders"
    conditions: list[str] = []
    params: list[object] = []

    if search:
        pattern = f"%{search}%"
        conditions.append(
            "(id LIKE ? OR customer_name LIKE ? OR customer_email LIKE ? OR customer_phone LIKE ? OR shipping_address LIKE ?)"
        )
        params.extend([pattern, pattern, pattern, pattern, pattern])
    if status:
        conditions.append("status = ?")
        params.append(status)
    if source_channel:
        conditions.append("source_channel = ?")
        params.append(source_channel)

    if conditions:
        where_clause = " WHERE " + " AND ".join(conditions)
        query += where_clause
        count_query += where_clause

    safe_page = max(page, 1)
    safe_page_size = min(max(page_size, 1), 200)
    offset = (safe_page - 1) * safe_page_size

    query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"

    with get_connection(database_path) as connection:
        total_row = connection.execute(count_query, tuple(params)).fetchone()
        rows = connection.execute(query, tuple(params + [safe_page_size, offset])).fetchall()

    total = int(total_row["total"]) if total_row else 0
    return [dict(row) for row in rows], total


def get_order_statistics(database_path: str) -> dict[str, object]:
    """Return summary statistics for the manager dashboard."""
    with get_connection(database_path) as connection:
        total_row = connection.execute("SELECT COUNT(*) AS total FROM orders").fetchone()
        status_rows = connection.execute(
            """
            SELECT status, COUNT(*) AS count
            FROM orders
            GROUP BY status
            ORDER BY count DESC
            """
        ).fetchall()
        channel_rows = connection.execute(
            """
            SELECT source_channel, COUNT(*) AS count
            FROM orders
            GROUP BY source_channel
            ORDER BY count DESC
            """
        ).fetchall()

    total_orders = int(total_row["total"]) if total_row else 0
    by_status = {str(row["status"]): int(row["count"]) for row in status_rows}
    by_channel = {str(row["source_channel"]): int(row["count"]) for row in channel_rows}
    needs_clarification = by_status.get("needs_clarification", 0)
    processed = by_status.get("processed", 0)

    return {
        "total_orders": total_orders,
        "needs_clarification": needs_clarification,
        "processed_orders": processed,
        "clarification_rate": round((needs_clarification / total_orders) * 100, 2) if total_orders else 0,
        "processing_rate": round((processed / total_orders) * 100, 2) if total_orders else 0,
        "by_status": by_status,
        "by_channel": by_channel,
    }


def get_order_by_id(database_path: str, order_id: str) -> dict[str, str] | None:
    """Return a single order by id."""
    with get_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT id, source_channel, customer_name, customer_email, customer_phone,
                   shipping_address, items_json, notes, validation_json,
                   clarification_questions_json, customer_reply_text, status, created_at, updated_at
            FROM orders
            WHERE id = ?
            """,
            (order_id,),
        ).fetchone()

    return dict(row) if row else None


def list_queue_items(database_path: str) -> list[dict[str, str]]:
    """Return the current processing queue."""
    with get_connection(database_path) as connection:
        rows = connection.execute(
            """
            SELECT id, order_id, source_channel, status, error_message, created_at, processed_at
            FROM processing_queue
            ORDER BY id DESC
            """
        ).fetchall()

    return [dict(row) for row in rows]


def list_order_messages(database_path: str, order_id: str) -> list[dict[str, str]]:
    """Return the full message history for one order."""
    with get_connection(database_path) as connection:
        rows = connection.execute(
            """
            SELECT id, order_id, source_channel, direction, message_type, subject,
                   body, delivery_status, metadata_json, created_at
            FROM order_messages
            WHERE order_id = ?
            ORDER BY id ASC
            """,
            (order_id,),
        ).fetchall()

    return [dict(row) for row in rows]


def get_next_pending_queue_item(database_path: str) -> dict[str, str] | None:
    """Fetch the oldest pending queue item."""
    with get_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT id, order_id, source_channel, payload_json, status, error_message, created_at, processed_at
            FROM processing_queue
            WHERE status = 'pending'
            ORDER BY id ASC
            LIMIT 1
            """
        ).fetchone()

    return dict(row) if row else None


def update_queue_item_status(
    database_path: str,
    queue_item_id: int,
    status: str,
    error_message: str | None = None,
    processed: bool = False,
) -> None:
    """Update queue item processing status."""
    processed_at = now_iso() if processed else None
    with get_connection(database_path) as connection:
        connection.execute(
            """
            UPDATE processing_queue
            SET status = ?, error_message = ?, processed_at = ?
            WHERE id = ?
            """,
            (status, error_message, processed_at, queue_item_id),
        )
        connection.commit()


def update_order_status(database_path: str, order_id: str, status: str) -> None:
    """Update the current order status."""
    with get_connection(database_path) as connection:
        connection.execute(
            """
            UPDATE orders
            SET status = ?, updated_at = ?
            WHERE id = ?
            """,
            (status, now_iso(), order_id),
        )
        connection.commit()
