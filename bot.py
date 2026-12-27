import asyncio
import os
import sqlite3
import uuid
import qrcode
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
    FSInputFile
)

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

EMPLOYEES = ["Иванов И.И.", "Петров П.П.", "Сидорова А.В.", "Смирнов К.О."]


def init_db():
    conn = sqlite3.connect("inventory.db")
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS equipment (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            inv_number TEXT UNIQUE,
            name TEXT,
            model TEXT,
            serial TEXT,
            location TEXT,
            responsible TEXT
        )
    """)
    conn.commit()
    conn.close()


def add_item(inv_number, name, model, serial, location, responsible):
    conn = sqlite3.connect("inventory.db")
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO equipment (inv_number, name, model, serial, location, responsible) VALUES (?, ?, ?, ?, ?, ?)",
        (inv_number, name, model, serial, location, responsible)
    )
    conn.commit()
    conn.close()


def get_item(inv_number):
    conn = sqlite3.connect("inventory.db")
    cur = conn.cursor()
    cur.execute("SELECT * FROM equipment WHERE inv_number = ?", (inv_number,))
    row = cur.fetchone()
    conn.close()
    return row


def get_all_items():
    conn = sqlite3.connect("inventory.db")
    cur = conn.cursor()
    cur.execute("SELECT inv_number, name, location FROM equipment")
    rows = cur.fetchall()
    conn.close()
    return rows


def update_location(inv_number, new_location):
    conn = sqlite3.connect("inventory.db")
    cur = conn.cursor()
    cur.execute("UPDATE equipment SET location = ? WHERE inv_number = ?", (new_location, inv_number))
    conn.commit()
    conn.close()


class RegisterItem(StatesGroup):
    name = State()
    model = State()
    serial = State()
    location = State()
    responsible = State()


class EditLocation(StatesGroup):
    waiting_for_location = State()


main_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="➕ Добавить технику"), KeyboardButton(text="📋 Список техники")]
    ],
    resize_keyboard=True
)


def get_employees_kb():
    buttons = [[InlineKeyboardButton(text=emp, callback_data=f"emp_{emp}")] for emp in EMPLOYEES]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_card_kb(inv_number):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Изменить местоположение", callback_data=f"editloc_{inv_number}")],
        [InlineKeyboardButton(text="📱 Получить QR-код", callback_data=f"getqr_{inv_number}")]
    ])


def format_card(row):
    return (
        f"🖥 **Карточка оборудования**\n"
        f"🔢 Инв. номер: `{row[1]}`\n"
        f"📌 Название: {row[2]}\n"
        f"🏷 Модель: {row[3]}\n"
        f"🆔 Серийный номер: {row[4]}\n"
        f"📍 Местоположение: {row[5]}\n"
        f"👤 Ответственный: {row[6]}"
    )


async def send_qr(chat_id: int, inv_number: str):
    bot_info = await bot.get_me()
    link = f"https://t.me/{bot_info.username}?start={inv_number}"
    qr_path = f"qr_{inv_number}.png"

    img = qrcode.make(link)
    img.save(qr_path)

    photo = FSInputFile(qr_path)
    await bot.send_photo(
        chat_id=chat_id,
        photo=photo,
        caption=f"QR-код для {inv_number}\nСсылка: {link}"
    )
    os.remove(qr_path)
    bot_info = await bot.get_me()
    link = f"https://t.me/{bot_info.username}?start={inv_number}"
    qr_path = f"qr_{inv_number}.png"

    img = qrcode.make(link)
    img.save(qr_path)

    photo = FSInputFile(qr_path)
    await bot.send_photo(
        chat_id=chat_id,
        photo=photo,
        caption=f"QR-код для `{inv_number}`\nСсылка: {link}",
        parse_mode="Markdown"
    )
    os.remove(qr_path)


@dp.message(CommandStart())
async def cmd_start(message: types.Message, command: CommandObject):
    args = command.args
    if args and args.startswith("INV-"):
        item = get_item(args)
        if item:
            await message.answer(format_card(item), reply_markup=get_card_kb(item[1]), parse_mode="Markdown")
        else:
            await message.answer("❌ Оборудование с таким инвентарным номером не найдено.", reply_markup=main_kb)
    else:
        await message.answer(
            "Привет! Я бот для инвентаризации оборудования.\nВыберите действие в меню или отсканируйте QR-код на технике.",
            reply_markup=main_kb
        )


@dp.message(F.text == "📋 Список техники")
async def list_items(message: types.Message):
    items = get_all_items()
    if not items:
        await message.answer("База оборудования пока пуста.")
        return
    text = "📋 **Зарегистрированное оборудование:**\n\n"
    for inv, name, loc in items:
        text += f"• `{inv}` — {name} ({loc})\n"
    text += "\nЧтобы открыть карточку, отправьте инвентарный номер (например, `INV-A1B2C3`)."
    await message.answer(text, parse_mode="Markdown")


@dp.message(F.text == "➕ Добавить технику")
async def start_register(message: types.Message, state: FSMContext):
    await state.set_state(RegisterItem.name)
    await message.answer("Введите **название** устройства (например, Ноутбук):", parse_mode="Markdown")


@dp.message(RegisterItem.name)
async def reg_name(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text)
    await state.set_state(RegisterItem.model)
    await message.answer("Введите **модель** (например, Lenovo ThinkPad T14):", parse_mode="Markdown")


@dp.message(RegisterItem.model)
async def reg_model(message: types.Message, state: FSMContext):
    await state.update_data(model=message.text)
    await state.set_state(RegisterItem.serial)
    await message.answer("Введите **серийный номер**:", parse_mode="Markdown")


@dp.message(RegisterItem.serial)
async def reg_serial(message: types.Message, state: FSMContext):
    await state.update_data(serial=message.text)
    await state.set_state(RegisterItem.location)
    await message.answer("Введите **местоположение** (например, Кабинет 305):", parse_mode="Markdown")


@dp.message(RegisterItem.location)
async def reg_location(message: types.Message, state: FSMContext):
    await state.update_data(location=message.text)
    await state.set_state(RegisterItem.responsible)
    await message.answer("Выберите **ответственного сотрудника**:", reply_markup=get_employees_kb(), parse_mode="Markdown")


@dp.callback_query(RegisterItem.responsible, F.data.startswith("emp_"))
async def reg_responsible(callback: types.CallbackQuery, state: FSMContext):
    responsible = callback.data.split("_", 1)[1]
    data = await state.get_data()
    inv_number = f"INV-{uuid.uuid4().hex[:6].upper()}"

    add_item(
        inv_number=inv_number,
        name=data["name"],
        model=data["model"],
        serial=data["serial"],
        location=data["location"],
        responsible=responsible
    )
    await state.clear()
    await callback.message.delete()

    item = get_item(inv_number)
    await callback.message.answer("✅ Оборудование успешно зарегистрировано!", reply_markup=main_kb)
    await callback.message.answer(format_card(item), reply_markup=get_card_kb(inv_number), parse_mode="Markdown")
    await send_qr(callback.message.chat.id, inv_number)


@dp.callback_query(F.data.startswith("getqr_"))
async def cb_get_qr(callback: types.CallbackQuery):
    inv_number = callback.data.split("_", 1)[1]
    await send_qr(callback.message.chat.id, inv_number)
    await callback.answer()


@dp.callback_query(F.data.startswith("editloc_"))
async def cb_edit_loc(callback: types.CallbackQuery, state: FSMContext):
    inv_number = callback.data.split("_", 1)[1]
    await state.update_data(edit_inv=inv_number)
    await state.set_state(EditLocation.waiting_for_location)
    await callback.message.answer(f"Введите новое местоположение для `{inv_number}`:", parse_mode="Markdown")
    await callback.answer()


@dp.message(EditLocation.waiting_for_location)
async def save_new_loc(message: types.Message, state: FSMContext):
    data = await state.get_data()
    inv_number = data["edit_inv"]
    update_location(inv_number, message.text)
    await state.clear()

    item = get_item(inv_number)
    await message.answer("✅ Местоположение обновлено!")
    await message.answer(format_card(item), reply_markup=get_card_kb(inv_number), parse_mode="Markdown")


@dp.message(F.text.startswith("INV-"))
async def open_by_inv(message: types.Message):
    item = get_item(message.text.strip())
    if item:
        await message.answer(format_card(item), reply_markup=get_card_kb(item[1]), parse_mode="Markdown")
    else:
        await message.answer("Карточка не найдена.")


async def main():
    init_db()
    print("Бот запущен...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())