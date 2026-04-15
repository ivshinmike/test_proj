from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


def build_main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="Новый заказ"),
                KeyboardButton(text="Последние заказы"),
            ],
            [
                KeyboardButton(text="Статус заказа"),
                KeyboardButton(text="Создать тестовые заказы"),
            ],
            [
                KeyboardButton(text="Помощь"),
                KeyboardButton(text="Отмена"),
            ],
        ],
        resize_keyboard=True,
        input_field_placeholder="Выберите действие",
    )
