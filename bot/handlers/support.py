from __future__ import annotations

from datetime import datetime
import html
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot.config import Config
from bot.db import Database
from bot.keyboards import (
    cancel_kb,
    main_menu_kb,
    support_ticket_actions_kb,
    support_type_kb,
)
from bot.utils import format_user_link, is_any_admin, is_super_admin, tg_emoji

router = Router()


class SupportStates(StatesGroup):
    waiting_problem = State()
    waiting_problem_text_after_photo = State()
    waiting_admin_reply = State()


@router.message(F.text == "Yordam")
async def open_support_menu(message: Message, state: FSMContext, db: Database) -> None:
    user = message.from_user
    if user:
        await db.upsert_user(user.id, user.username, user.full_name)
        db_user = await db.get_user(user.id)
        if db_user and db_user["is_banned"]:
            e_ban = tg_emoji("5404849629118378018", "⛔")
            await message.answer(f"{e_ban}\u00A0 Siz bloklangansiz.")
            return

    await state.clear()
    e_help = tg_emoji("5974259690094206575", "🆘")
    await message.answer(
        f"{e_help}\u00A0 <b>Yordam bo'limi</b>\n\n"
        "Qaysi masala bo'yicha murojaat qilmoqchisiz? Tanlang:",
        reply_markup=support_type_kb(),
    )


@router.callback_query(F.data.startswith("supp_type:"))
async def select_support_type(callback: CallbackQuery, state: FSMContext) -> None:
    t_type = callback.data.split(":")[1]
    if t_type not in ("bot", "account"):
        await callback.answer()
        return

    await state.set_state(SupportStates.waiting_problem)
    await state.update_data(ticket_type=t_type, ticket_photo=None)
    e_prob = tg_emoji("5404557837630223195", "📝")
    label = "Bot bo'yicha muammo" if t_type == "bot" else "Akkaunt bo'yicha muammo"
    if callback.message:
        await callback.message.answer(
            f"{e_prob}\u00A0 <b>{label}</b>\n\n"
            "Muammoingizni batafsil yozing.\n"
            "<i>(Xohlasangiz muammo rasmini ham matn bilan birga yuboring — rasm majburiy emas.)</i>",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(SupportStates.waiting_problem, F.photo)
async def receive_problem_photo(
    message: Message, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    file_id = message.photo[-1].file_id
    caption = (message.caption or "").strip()
    if not caption:
        await state.update_data(ticket_photo=file_id)
        await state.set_state(SupportStates.waiting_problem_text_after_photo)
        await message.answer("Endi muammoingiz haqida matn yozib yuboring:")
        return

    await _submit_ticket(message, state, db, bot, config, caption, file_id)


@router.message(SupportStates.waiting_problem)
async def receive_problem_text(
    message: Message, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    text = (message.text or "").strip()
    if len(text) < 3:
        await message.answer("Iltimos, muammoni batafsilroq yozing (kamida 3 ta belgi).")
        return
    await _submit_ticket(message, state, db, bot, config, text, None)


@router.message(SupportStates.waiting_problem_text_after_photo)
async def receive_problem_text_after_photo(
    message: Message, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    text = (message.text or "").strip()
    if len(text) < 3:
        await message.answer("Iltimos, muammoni batafsilroq yozing.")
        return
    data = await state.get_data()
    photo_id = data.get("ticket_photo")
    await _submit_ticket(message, state, db, bot, config, text, photo_id)


async def _submit_ticket(
    message: Message,
    state: FSMContext,
    db: Database,
    bot: Bot,
    config: Config,
    text: str,
    photo_file_id: str | None,
) -> None:
    user = message.from_user
    if not user:
        return
    data = await state.get_data()
    ticket_type = data.get("ticket_type", "bot")
    await state.clear()

    ticket_id = await db.create_support_ticket(
        user_id=user.id,
        ticket_type=ticket_type,
        message_text=text[:1500],
        photo_file_id=photo_file_id,
    )

    adm = await is_any_admin(user.id, config, db)
    e_ok = tg_emoji("5404637341769839442", "✅")
    await message.answer(
        f"{e_ok}\u00A0 <b>Murojaatingiz #{ticket_id} adminga yuborildi!</b>\n"
        "Tez orada javob beriladi.",
        reply_markup=main_menu_kb(adm),
    )

    user_row = await db.get_user(user.id)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    type_label = (
        "Bot bo'yicha muammo" if ticket_type == "bot" else "Akkaunt bo'yicha muammo"
    )
    e_help = tg_emoji("5974259690094206575", "🆘")
    e_user = tg_emoji("5972291697424473566", "👤")
    e_date = tg_emoji("5974359633983186708", "📅")
    e_msg = tg_emoji("5404557837630223195", "📝")

    admin_text = (
        f"{e_help}\u00A0 <b>Yangi murojaat #{ticket_id}</b>\n"
        f"📌 <b>Turi:</b> {type_label}\n"
        f"{e_user}\u00A0 <b>Foydalanuvchi:</b> {format_user_link(user.id, user_row)}\n"
        f"{e_date}\u00A0 <b>Vaqt:</b> {now_str}\n\n"
        f"{e_msg}\u00A0 <b>Xabar:</b>\n{html.escape(text[:1000])}"
    )

    if ticket_type == "bot":
        targets = list(config.super_admin_ids)
    else:
        targets = await db.get_all_admin_ids(config.super_admin_ids)

    kb = support_ticket_actions_kb(ticket_id)
    for chat_id in targets:
        try:
            if photo_file_id:
                await bot.send_photo(
                    chat_id=chat_id,
                    photo=photo_file_id,
                    caption=admin_text,
                    reply_markup=kb,
                )
            else:
                await bot.send_message(
                    chat_id=chat_id,
                    text=admin_text,
                    reply_markup=kb,
                )
        except Exception:
            pass


@router.callback_query(F.data.startswith("supp_reply:"))
async def start_support_reply(
    callback: CallbackQuery, state: FSMContext, db: Database, config: Config
) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Ruxsat yo'q!", show_alert=True)
        return

    ticket_id = int(callback.data.split(":")[1])
    ticket = await db.get_support_ticket(ticket_id)
    if not ticket or ticket["status"] != "open":
        await callback.answer("Bu murojaatga allaqachon javob berilgan yoki rad etilgan.", show_alert=True)
        return

    if ticket["ticket_type"] == "bot" and not is_super_admin(user.id, config):
        await callback.answer("Bot bo'yicha murojaatlarga faqat Super Admin javob beradi.", show_alert=True)
        return

    await state.set_state(SupportStates.waiting_admin_reply)
    await state.update_data(reply_ticket_id=ticket_id)
    if callback.message:
        await callback.message.reply(
            f"✍️ <b>Murojaat #{ticket_id}</b> uchun javob matnini yozing:",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(SupportStates.waiting_admin_reply)
async def finish_support_reply(
    message: Message, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    admin = message.from_user
    if not admin or not await is_any_admin(admin.id, config, db):
        return

    reply_text = (message.text or "").strip()
    if len(reply_text) < 2:
        await message.answer("Javob matnini yozing.")
        return

    data = await state.get_data()
    ticket_id = data.get("reply_ticket_id")
    await state.clear()
    if not ticket_id:
        return

    ticket = await db.get_support_ticket(int(ticket_id))
    if not ticket:
        await message.answer("Murojaat topilmadi.", reply_markup=main_menu_kb(True))
        return

    ok = await db.close_support_ticket(int(ticket_id), admin.id, answered=True)
    if not ok:
        await message.answer(
            "Bu murojaatga boshqa admin allaqachon javob bergan.",
            reply_markup=main_menu_kb(True),
        )
        return

    e_head = tg_emoji("5402494419377111797", "💬")
    if is_super_admin(admin.id, config):
        sender_badge = f"{tg_emoji('5972291697424473566', '👑')}\u00A0 <b>Yuboruvchi:</b> Super Admin"
    else:
        sender_badge = f"{tg_emoji('5404416653465266769', '👨‍💼')}\u00A0 <b>Yuboruvchi:</b> Yordamchi Admin"

    user_msg = (
        f"{e_head}\u00A0 <b>Murojaatingiz (#{ticket_id}) bo'yicha javob:</b>\n\n"
        f"{html.escape(reply_text)}\n\n"
        f"{sender_badge}"
    )
    try:
        await bot.send_message(chat_id=ticket["user_id"], text=user_msg)
    except Exception:
        pass

    e_ok = tg_emoji("5404637341769839442", "✅")
    await message.answer(
        f"{e_ok}\u00A0 <b>Habaringiz foydalanuvchiga yuborildi!</b>",
        reply_markup=main_menu_kb(True),
    )


@router.callback_query(F.data.startswith("supp_reject:"))
async def reject_support_ticket(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    admin = callback.from_user
    if not admin or not await is_any_admin(admin.id, config, db):
        await callback.answer("Ruxsat yo'q!", show_alert=True)
        return

    ticket_id = int(callback.data.split(":")[1])
    ticket = await db.get_support_ticket(ticket_id)
    if not ticket or ticket["status"] != "open":
        await callback.answer("Bu murojaat allaqachon ko'rib chiqilgan.", show_alert=True)
        return

    if ticket["ticket_type"] == "bot" and not is_super_admin(admin.id, config):
        await callback.answer("Bot bo'yicha murojaatlarni faqat Super Admin rad eta oladi.", show_alert=True)
        return

    ok = await db.close_support_ticket(ticket_id, admin.id, answered=False)
    if not ok:
        await callback.answer("Bu murojaat allaqachon ko'rib chiqilgan.", show_alert=True)
        return

    e_no = tg_emoji("5971958979192962630", "❌")
    if callback.message:
        reject_text = f"{e_no}\u00A0 <b>Javob berish rad etildi.</b> (Murojaat #{ticket_id})"
        try:
            if callback.message.photo:
                await callback.message.edit_caption(caption=reject_text, reply_markup=None)
            else:
                await callback.message.edit_text(text=reject_text, reply_markup=None)
        except TelegramBadRequest:
            pass

    if is_super_admin(admin.id, config):
        sender_badge = f"{tg_emoji('5972291697424473566', '👑')}\u00A0 <b>Tomonidan:</b> Super Admin"
    else:
        sender_badge = f"{tg_emoji('5404416653465266769', '👨‍💼')}\u00A0 <b>Tomonidan:</b> Yordamchi Admin"

    try:
        await bot.send_message(
            chat_id=ticket["user_id"],
            text=(
                f"{e_no}\u00A0 <b>Murojaatingiz (#{ticket_id}) rad etildi.</b>\n\n"
                f"{sender_badge}"
            ),
        )
    except Exception:
        pass
    await callback.answer()
