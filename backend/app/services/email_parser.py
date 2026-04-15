from __future__ import annotations

import json
from email import message_from_string
from email.message import Message

from pydantic import BaseModel, Field

from app.config import get_settings
from app.models import OrderItem, ParsedOrder
from app.services.openai_client import get_openai_client
from app.services.prompts import build_email_extraction_prompt


class ParsedEmail(BaseModel):
    sender: str | None = None
    subject: str | None = None
    body: str = ""


class EmailExtractionResponse(BaseModel):
    customer_name: str | None = None
    customer_email: str | None = None
    customer_phone: str | None = None
    shipping_address: str | None = None
    notes: str | None = None
    items: list[OrderItem] = Field(default_factory=list)


def _decode_email_bytes(payload: bytes, charset: str | None) -> str:
    encoding = charset or "utf-8"
    try:
        return payload.decode(encoding, errors="ignore")
    except LookupError:
        return payload.decode("utf-8", errors="ignore")


def _extract_email_body(message: Message) -> str:
    if message.is_multipart():
        parts: list[str] = []
        for part in message.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    parts.append(_decode_email_bytes(payload, part.get_content_charset()))
        return "\n".join(parts).strip()

    payload = message.get_payload(decode=True)
    if isinstance(payload, bytes):
        return _decode_email_bytes(payload, message.get_content_charset()).strip()

    return str(message.get_payload()).strip()


def parse_raw_email(raw_email: str) -> ParsedEmail:
    """Split raw RFC822 email into sender, subject and body."""
    parsed_message = message_from_string(raw_email)
    return ParsedEmail(
        sender=parsed_message.get("From"),
        subject=parsed_message.get("Subject"),
        body=_extract_email_body(parsed_message),
    )


def parse_order_from_email(raw_email: str) -> ParsedOrder:
    """Use OpenAI to extract order data from a raw email."""
    settings = get_settings()
    client = get_openai_client()
    parsed_email = parse_raw_email(raw_email)

    response = client.chat.completions.create(
        model=settings.openai_chat_model,
        temperature=0.1,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": "Extract structured order data from customer emails. Return valid JSON only.",
            },
            {
                "role": "user",
                "content": build_email_extraction_prompt(
                    parsed_email.sender,
                    parsed_email.subject,
                    parsed_email.body,
                ),
            },
        ],
    )

    content = response.choices[0].message.content or "{}"
    extracted = EmailExtractionResponse.model_validate(json.loads(content))

    return ParsedOrder(
        customer_name=extracted.customer_name,
        customer_email=extracted.customer_email,
        customer_phone=extracted.customer_phone,
        shipping_address=extracted.shipping_address,
        notes=extracted.notes,
        items=extracted.items,
    )
