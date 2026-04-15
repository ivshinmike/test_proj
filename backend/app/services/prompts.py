from __future__ import annotations

import json

from app.models import ParsedOrder


def build_email_extraction_prompt(sender: str | None, subject: str | None, body: str) -> str:
    """Prompt for extracting structured order data from email."""
    return f"""
Ты AI-модуль для приёма заказов e-commerce.
Извлеки из email структуру заказа и верни только JSON.

Верни поля:
- customer_name
- customer_email
- customer_phone
- shipping_address
- notes
- items: массив объектов {{ "name": string, "quantity": number }}

Если каких-то данных нет, верни null или пустой массив.

From: {sender}
Subject: {subject}
Body:
{body}
""".strip()


def build_clarification_prompt(
    parsed_order: ParsedOrder,
    missing_fields: list[str],
    invalid_fields: list[str],
) -> str:
    """Prompt for creating client-facing clarification questions."""
    parsed_json = json.dumps(parsed_order.model_dump(), ensure_ascii=False)
    issues_json = json.dumps(
        {
            "missing_fields": missing_fields,
            "invalid_fields": invalid_fields,
        },
        ensure_ascii=False,
    )
    return f"""
Ты AI-ассистент интернет-магазина.
На основе уже распознанного заказа и списка проблем составь ответ клиенту на русском языке.

Верни только JSON с полями:
- clarification_questions: массив коротких уточняющих вопросов
- customer_reply_text: один вежливый текст для клиента, в котором перечислены вопросы

Требования:
- не придумывай новых проблем
- вопросы должны быть короткими и конкретными
- если не хватает адреса, спроси адрес доставки
- если нет контактных данных, попроси телефон или email
- если не хватает товара, попроси перечислить товары и количество

Parsed order:
{parsed_json}

Validation issues:
{issues_json}
""".strip()
