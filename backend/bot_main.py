import asyncio
import json
import logging
import os

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message

from app.config import get_settings
from app.database.connection import init_db
from app.database.repository import get_order_by_id, list_orders_paginated
from app.keyboards import build_main_menu
from app.logging_config import setup_logging
from app.models import WebOrderRequest
from app.services.order_intake import intake_web_order, seed_demo_orders


logger = logging.getLogger(__name__)


class OrderCreationState(StatesGroup):
    customer_name = State()
    customer_email = State()
    customer_phone = State()
    shipping_address = State()
    items = State()
    notes = State()


class OrderLookupState(StatesGroup):
    order_id = State()


router = Router()


def _help_text() -> str:
    return (
        "Я помогу создать заказ.\n\n"
        "Команды:\n"
        "/start - показать приветствие\n"
        "/help - показать подсказку\n"
        "/new - оформить новый заказ\n"
        "/recent - показать последние заказы\n"
        "/status <id> - показать статус заказа по ID\n"
        "/demo - создать тестовые заказы\n"
        "/cancel - отменить текущий ввод\n\n"
        "Для поля 'Комментарий' можно отправить '-' если комментарий не нужен."
    )


def _format_items(items_json: str) -> str:
    try:
        items = json.loads(items_json)
    except json.JSONDecodeError:
        return "Товары не удалось прочитать."

    if not items:
        return "Товары не указаны."

    return "\n".join(
        f"- {item.get('name', 'Без названия')} x{item.get('quantity', 1)}"
        for item in items
    )


def _format_order_summary(order: dict[str, str]) -> str:
    return (
        f"ID: {order['id']}\n"
        f"Статус: {order.get('status') or '-'}\n"
        f"Канал: {order.get('source_channel') or '-'}\n"
        f"Клиент: {order.get('customer_name') or '-'}\n"
        f"Email: {order.get('customer_email') or '-'}\n"
        f"Телефон: {order.get('customer_phone') or '-'}\n"
        f"Адрес: {order.get('shipping_address') or '-'}\n"
        f"Создан: {order.get('created_at') or '-'}\n"
        f"Товары:\n{_format_items(str(order.get('items_json') or '[]'))}"
    )


async def _prompt_for_name(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(OrderCreationState.customer_name)
    await message.answer("Введите имя клиента или название компании.", reply_markup=build_main_menu())


async def _send_recent_orders(message: Message, limit: int = 5) -> None:
    settings = get_settings()
    orders, total = list_orders_paginated(settings.database_path, page=1, page_size=limit)
    if not orders:
        await message.answer("Заказов пока нет.", reply_markup=build_main_menu())
        return

    lines = [f"Последние заказы ({min(total, limit)} из {total}):"]
    for order in orders:
        lines.append(
            f"{order['id']} | {order.get('status') or '-'} | "
            f"{order.get('customer_name') or '-'} | {order.get('created_at') or '-'}"
        )
    lines.append("")
    lines.append("Нажмите кнопку 'Статус заказа', чтобы посмотреть детали по ID.")
    await message.answer("\n".join(lines), reply_markup=build_main_menu())


async def _send_order_status(message: Message, order_id: str) -> None:
    settings = get_settings()
    order = get_order_by_id(settings.database_path, order_id)
    if order is None:
        await message.answer(f"Заказ `{order_id}` не найден.", reply_markup=build_main_menu())
        return

    reply_lines = [_format_order_summary(order)]
    if order.get("customer_reply_text"):
        reply_lines.extend(["", f"Уточнение: {order['customer_reply_text']}"])
    await message.answer("\n".join(reply_lines), reply_markup=build_main_menu())


@router.message(CommandStart())
async def start_command(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(_help_text(), reply_markup=build_main_menu())


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(_help_text(), reply_markup=build_main_menu())


@router.message(Command("new"))
async def new_order_command(message: Message, state: FSMContext) -> None:
    await _prompt_for_name(message, state)


@router.message(Command("cancel"))
async def cancel_command(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Текущий ввод заказа отменён.", reply_markup=build_main_menu())


@router.message(Command("demo"))
async def demo_command(message: Message) -> None:
    result = seed_demo_orders()
    order_ids = ", ".join(item["order"]["id"] for item in result["orders"])
    await message.answer(
        f"Создано тестовых заказов: {result['created']}\n"
        f"ID: {order_ids}\n"
        "Открой `/operator` или `/manager`, чтобы увидеть новые записи.",
        reply_markup=build_main_menu(),
    )


@router.message(Command("recent"))
async def recent_orders_command(message: Message, command: CommandObject) -> None:
    limit = 5
    if command.args:
        try:
            limit = min(max(int(command.args.strip()), 1), 10)
        except ValueError:
            await message.answer("Использование: /recent или /recent 10", reply_markup=build_main_menu())
            return

    await _send_recent_orders(message, limit=limit)


@router.message(Command("status"))
async def status_command(message: Message, command: CommandObject) -> None:
    order_id = (command.args or "").strip()
    if not order_id:
        await message.answer("Использование: /status <id>", reply_markup=build_main_menu())
        return

    await _send_order_status(message, order_id)


@router.message(F.text == "Помощь")
async def help_button(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(_help_text(), reply_markup=build_main_menu())


@router.message(F.text == "Новый заказ")
async def new_order_button(message: Message, state: FSMContext) -> None:
    await _prompt_for_name(message, state)


@router.message(F.text == "Последние заказы")
async def recent_orders_button(message: Message, state: FSMContext) -> None:
    await state.clear()
    await _send_recent_orders(message)


@router.message(F.text == "Статус заказа")
async def status_button(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(OrderLookupState.order_id)
    await message.answer("Введите ID заказа, который нужно найти.", reply_markup=build_main_menu())


@router.message(F.text == "Создать тестовые заказы")
async def demo_button(message: Message, state: FSMContext) -> None:
    await state.clear()
    await demo_command(message)


@router.message(F.text == "Отмена")
async def cancel_button(message: Message, state: FSMContext) -> None:
    await cancel_command(message, state)


@router.message(OrderLookupState.order_id, F.text)
async def process_order_lookup(message: Message, state: FSMContext) -> None:
    order_id = message.text.strip()
    await state.clear()
    await _send_order_status(message, order_id)


@router.message(OrderCreationState.customer_name, F.text)
async def process_customer_name(message: Message, state: FSMContext) -> None:
    await state.update_data(customer_name=message.text.strip())
    await state.set_state(OrderCreationState.customer_email)
    await message.answer("Введите email клиента.", reply_markup=build_main_menu())


@router.message(OrderCreationState.customer_email, F.text)
async def process_customer_email(message: Message, state: FSMContext) -> None:
    await state.update_data(customer_email=message.text.strip())
    await state.set_state(OrderCreationState.customer_phone)
    await message.answer("Введите телефон клиента.", reply_markup=build_main_menu())


@router.message(OrderCreationState.customer_phone, F.text)
async def process_customer_phone(message: Message, state: FSMContext) -> None:
    await state.update_data(customer_phone=message.text.strip())
    await state.set_state(OrderCreationState.shipping_address)
    await message.answer("Введите адрес доставки.", reply_markup=build_main_menu())


@router.message(OrderCreationState.shipping_address, F.text)
async def process_shipping_address(message: Message, state: FSMContext) -> None:
    await state.update_data(shipping_address=message.text.strip())
    await state.set_state(OrderCreationState.items)
    await message.answer(
        "Введите товары, каждый с новой строки.\n"
        "Формат: `Название товара, 2`\n"
        "Например:\n"
        "Офисное кресло Pro, 2\n"
        "Лампа Smart LED, 1",
        reply_markup=build_main_menu(),
    )


@router.message(OrderCreationState.items, F.text)
async def process_items(message: Message, state: FSMContext) -> None:
    await state.update_data(items=message.text.strip())
    await state.set_state(OrderCreationState.notes)
    await message.answer("Введите комментарий к заказу или отправьте '-'.", reply_markup=build_main_menu())


@router.message(OrderCreationState.notes, F.text)
async def process_notes(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    notes = message.text.strip()

    payload = WebOrderRequest(
        customer_name=str(data["customer_name"]),
        customer_email=str(data["customer_email"]),
        customer_phone=str(data["customer_phone"]),
        shipping_address=str(data["shipping_address"]),
        items=str(data["items"]),
        notes=None if notes == "-" else notes,
    )
    result = intake_web_order(payload)
    await state.clear()

    validation = result["validation"]
    reply_lines = [
        f"Заказ создан: {result['order']['id']}",
        f"Статус: {result['order']['status']}",
        f"Queue item: {result['queue_item_id']}",
    ]
    if validation.get("customer_reply_text"):
        reply_lines.extend(["", "Уточнение для клиента:", str(validation["customer_reply_text"])])
    reply_lines.extend(["", "Чтобы создать ещё один заказ, отправьте /new"])
    await message.answer("\n".join(reply_lines), reply_markup=build_main_menu())


@router.message(F.text)
async def fallback_message(message: Message) -> None:
    await message.answer(
        "Используйте кнопки меню ниже или /help для списка команд.",
        reply_markup=build_main_menu(),
    )


async def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN is required")

    setup_logging()
    settings = get_settings()
    init_db(settings.database_path)

    bot = Bot(token=token)
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.include_router(router)

    logger.info("Starting Telegram bot polling")
    await bot.delete_webhook(drop_pending_updates=False)
    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
