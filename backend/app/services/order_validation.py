from __future__ import annotations

import json
import logging
import re

from pydantic import BaseModel, Field

from app.config import get_settings
from app.models import ParsedOrder, ValidationResult
from app.services.openai_client import get_openai_client
from app.services.prompts import build_clarification_prompt


logger = logging.getLogger(__name__)


class ClarificationResponse(BaseModel):
    clarification_questions: list[str] = Field(default_factory=list)
    customer_reply_text: str | None = None


def _fallback_questions(missing_fields: list[str], invalid_fields: list[str]) -> ClarificationResponse:
    """Build clarification questions without OpenAI if needed."""
    questions: list[str] = []

    if "items" in missing_fields or "items_format" in invalid_fields:
        questions.append("Уточните, пожалуйста, какие товары и в каком количестве вам нужны?")
    if "customer_contact" in missing_fields:
        questions.append("Подскажите, пожалуйста, телефон или email для связи.")
    if "shipping_address" in missing_fields or "shipping_address" in invalid_fields:
        questions.append("Уточните, пожалуйста, полный адрес доставки.")
    if "customer_email" in invalid_fields:
        questions.append("Проверьте, пожалуйста, корректность email.")
    if "customer_phone" in invalid_fields:
        questions.append("Проверьте, пожалуйста, корректность номера телефона.")

    reply_text = " ".join(questions) if questions else "Пожалуйста, уточните данные по заказу."
    return ClarificationResponse(
        clarification_questions=questions,
        customer_reply_text=reply_text,
    )


def validate_parsed_order(parsed_order: ParsedOrder) -> ValidationResult:
    """Validate parsed order data before further processing."""
    missing_fields: list[str] = []
    invalid_fields: list[str] = []

    if not parsed_order.items:
        missing_fields.append("items")

    if not any([parsed_order.customer_name, parsed_order.customer_email, parsed_order.customer_phone]):
        missing_fields.append("customer_contact")

    if not parsed_order.shipping_address:
        missing_fields.append("shipping_address")
    elif len(parsed_order.shipping_address.strip()) < 5:
        invalid_fields.append("shipping_address")

    if parsed_order.customer_email and "@" not in parsed_order.customer_email:
        invalid_fields.append("customer_email")

    if parsed_order.customer_phone:
        digits = re.sub(r"\D", "", parsed_order.customer_phone)
        if len(digits) < 10:
            invalid_fields.append("customer_phone")

    result = ValidationResult(
        is_valid=not missing_fields and not invalid_fields,
        missing_fields=missing_fields,
        invalid_fields=invalid_fields,
    )
    logger.info(
        "Order validation finished valid=%s missing=%s invalid=%s",
        result.is_valid,
        result.missing_fields,
        result.invalid_fields,
    )
    return result


def generate_clarification(parsed_order: ParsedOrder, validation: ValidationResult) -> ValidationResult:
    """Use OpenAI to prepare clarification questions for the client."""
    if validation.is_valid:
        return validation

    try:
        settings = get_settings()
        client = get_openai_client()
        response = client.chat.completions.create(
            model=settings.openai_chat_model,
            temperature=0.2,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": "Generate concise Russian clarification questions. Return valid JSON only.",
                },
                {
                    "role": "user",
                    "content": build_clarification_prompt(
                        parsed_order,
                        validation.missing_fields,
                        validation.invalid_fields,
                    ),
                },
            ],
        )
        content = response.choices[0].message.content or "{}"
        clarification = ClarificationResponse.model_validate(json.loads(content))
        logger.info(
            "Clarification generated with OpenAI questions=%s",
            len(clarification.clarification_questions),
        )
    except Exception:
        clarification = _fallback_questions(validation.missing_fields, validation.invalid_fields)
        logger.warning("Clarification generation fell back to local questions")

    return validation.model_copy(
        update={
            "clarification_questions": clarification.clarification_questions,
            "customer_reply_text": clarification.customer_reply_text,
        }
    )
