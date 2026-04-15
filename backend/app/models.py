from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field


IntakeChannel = Literal["email", "web_form"]
OrderStatus = Literal["received", "queued", "needs_clarification", "processing", "processed", "failed"]
QueueStatus = Literal["pending", "processing", "processed", "failed"]
MessageDirection = Literal["inbound", "outbound"]
DeliveryStatus = Literal["stored", "sent", "failed"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return str(uuid4())


class OrderItem(BaseModel):
    name: str = Field(min_length=1)
    quantity: int = Field(default=1, ge=1)


class ParsedOrder(BaseModel):
    customer_name: str | None = None
    customer_email: str | None = None
    customer_phone: str | None = None
    shipping_address: str | None = None
    notes: str | None = None
    items: list[OrderItem] = Field(default_factory=list)


class ValidationResult(BaseModel):
    is_valid: bool
    missing_fields: list[str] = Field(default_factory=list)
    invalid_fields: list[str] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)
    customer_reply_text: str | None = None


class EmailIntakeRequest(BaseModel):
    raw_email: str = Field(min_length=1)


class WebOrderRequest(BaseModel):
    customer_name: str = Field(min_length=1)
    customer_email: str = Field(min_length=3)
    customer_phone: str | None = None
    shipping_address: str = Field(min_length=1)
    notes: str | None = None
    items: str = Field(min_length=1, description="One item per line: name, quantity")


class ClarificationSendRequest(BaseModel):
    message_text: str | None = None


class OrderRecord(BaseModel):
    id: str = Field(default_factory=new_id)
    source_channel: IntakeChannel
    customer_name: str | None = None
    customer_email: str | None = None
    customer_phone: str | None = None
    shipping_address: str | None = None
    items_json: str
    notes: str | None = None
    raw_payload: str
    validation_json: str = "{}"
    clarification_questions_json: str = "[]"
    customer_reply_text: str | None = None
    status: OrderStatus = "received"
    created_at: str = Field(default_factory=now_iso)
    updated_at: str = Field(default_factory=now_iso)


class QueueItem(BaseModel):
    id: int | None = None
    order_id: str
    source_channel: IntakeChannel
    payload_json: str
    status: QueueStatus = "pending"
    error_message: str | None = None
    created_at: str = Field(default_factory=now_iso)
    processed_at: str | None = None


class OrderMessageRecord(BaseModel):
    id: int | None = None
    order_id: str
    source_channel: IntakeChannel
    direction: MessageDirection
    message_type: str
    subject: str | None = None
    body: str
    delivery_status: DeliveryStatus = "stored"
    metadata_json: str = "{}"
    created_at: str = Field(default_factory=now_iso)


class AuditLogRecord(BaseModel):
    id: int | None = None
    request_id: str
    order_id: str | None = None
    actor_type: str
    action: str
    entity_type: str
    entity_id: str | None = None
    status: str
    details_json: str = "{}"
    created_at: str = Field(default_factory=now_iso)
