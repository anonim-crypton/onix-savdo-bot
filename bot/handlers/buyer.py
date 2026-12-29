from __future__ import annotations

import html
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InputMediaPhoto, Message

from bot.config import Config
from bot.db import Database
from bot.keyboards import (
    budget_filter_kb,
    buyer_carousel_kb,
    cancel_kb,
    deal_claim_kb,
    main_menu_kb,
)
from bot.utils import (
    format_account_caption,
    format_price_uzs,
    format_user_link,
    is_any_admin,
    tg_emoji,
)

router = Router()


class BuyStates(StatesGroup):
    waiting_keyword = State()
    browsing = State()


@router.message(F.text.in_({"Akkaunt sotib olish", "🛒 Akkaunt sotib olish"}))
async def start_buy(message: Message, state: FSMContext, db: Database) -> None:
    user = message.from_user
    if user:
        await db.upsert_user(user.id, user.username, user.full_name)
        db_user = await db.get_user(user.id)
        if db_user and db_user["is_banned"]:
            e_ban = tg_emoji("5404849629118378018", "⛔")
            await message.answer(f"{e_ban}\u00A0 Siz bloklangansiz.")
            return

    await state.clear()
    await message.answer(
        '<tg-emoji emoji-id="5409048419211682843">💵</tg-emoji> '
        "<b>Byudjetingizni tanlang yoki kalit so'z bilan qidiring:</b>",
        reply_markup=budget_filter_kb(),
    )


@router.callback_query(F.data == "b_filter")
async def back_to_filter(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if callback.message:
        await callback.message.answer(
            '<tg-emoji emoji-id="5409048419211682843">💵</tg-emoji> '
            "<b>Byudjetingizni tanlang:</b>",
            reply_markup=budget_filter_kb(),
        )
    await callback.answer()


@router.callback_query(F.data == "filter:kw")
async def ask_keyword(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(BuyStates.waiting_keyword)
    e_search = tg_emoji("5402277858536106240", "🔍")
    if callback.message:
        await callback.message.answer(
            f"{e_search}\u00A0 Qidirayotgan skin yoki parametr nomini yozing (masalan: <code>Lednik</code>, <code>M416</code>, <code>Mythic</code>):",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


async def _send_account_album(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    acc: dict,
    acc_idx: int,
    total_accs: int,
    fee_per_side: int,
) -> None:
    caption = format_account_caption(acc, fee_per_side=fee_per_side)
    kb = buyer_carousel_kb(acc_idx, total_accs, acc["id"])
    photos = acc["photos"][:10]

    if len(photos) == 1 and len(caption) <= 1024:
        sent_one = await bot.send_photo(
            chat_id=chat_id,
            photo=photos[0],
            caption=caption,
            parse_mode="HTML",
            reply_markup=kb,
        )
        await state.update_data(last_msg_ids=[sent_one.message_id])
        return

    if len(photos) == 1:
        sent_one = await bot.send_photo(chat_id=chat_id, photo=photos[0])
        album_ids = [sent_one.message_id]
    else:
        media = [InputMediaPhoto(media=fid) for fid in photos]
        sent_album = await bot.send_media_group(chat_id=chat_id, media=media)
        album_ids = [m.message_id for m in sent_album]

    ctrl_msg = await bot.send_message(
        chat_id=chat_id,
        text=caption,
        parse_mode="HTML",
        reply_markup=kb,
    )
    await state.update_data(last_msg_ids=album_ids + [ctrl_msg.message_id])


@router.message(BuyStates.waiting_keyword)
async def search_by_keyword(
    message: Message, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    kw = (message.text or "").strip()
    if len(kw) < 2:
        await message.answer("Kamida 2 ta harf kiriting.")
        return

    accounts = await db.list_approved_accounts(keyword=kw)
    adm = await is_any_admin(message.from_user.id, config, db) if message.from_user else False
    if not accounts:
        await state.clear()
        e_sad = tg_emoji("5974557361392590882", "😔")
        await message.answer(
            f"{e_sad}\u00A0 «{html.escape(kw)}» bo'yicha hozircha akkaunt topilmadi.",
            reply_markup=main_menu_kb(adm),
        )
        return

    await state.set_state(BuyStates.browsing)
    await state.update_data(browse_ids=[a["id"] for a in accounts])

    acc = accounts[0]
    e_search = tg_emoji("5402277858536106240", "🔎")
    await message.answer(
        f"{e_search}\u00A0 <b>{len(accounts)} ta mos akkaunt topildi:</b>",
        reply_markup=main_menu_kb(adm),
    )
    await _send_account_album(
        bot, message.chat.id, state, acc, 0, len(accounts), config.service_fee_per_side
    )


@router.callback_query(F.data.startswith("filter:"))
async def apply_budget_filter(
    callback: CallbackQuery, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    parts = callback.data.split(":")
    if len(parts) != 3:
        await callback.answer()
        return

    min_p = int(parts[1])
    max_p = int(parts[2])
    accounts = await db.list_approved_accounts(min_price=min_p, max_price=max_p)

    if not accounts:
        await callback.answer("Bu byudjetda hozircha akkaunt yo'q 😔", show_alert=True)
        return

    await state.set_state(BuyStates.browsing)
    await state.update_data(browse_ids=[a["id"] for a in accounts])
    await callback.answer()

    if callback.message:
        await _send_account_album(
            bot,
            callback.message.chat.id,
            state,
            accounts[0],
            0,
            len(accounts),
            config.service_fee_per_side,
        )


@router.callback_query(F.data.startswith("b_nav:"))
async def navigate_carousel(
    callback: CallbackQuery, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    parts = callback.data.split(":")
    if len(parts) < 2:
        await callback.answer()
        return

    acc_idx = int(parts[1])
    data = await state.get_data()
    browse_ids: list[int] = data.get("browse_ids", [])
    if not browse_ids:
        await callback.answer(
            "Sessiya yangilandi. Iltimos, byudjetni qaytadan tanlang.", show_alert=True
        )
        return

    acc_idx = acc_idx % len(browse_ids)
    acc = await db.get_account(browse_ids[acc_idx])
    if not acc or acc["status"] != "approved" or not acc["photos"]:
        await callback.answer("Bu akkaunt sotilgan yoki o'chirilgan.", show_alert=True)
        return

    await callback.answer()
    if callback.message:
        old_ids: list[int] = data.get("last_msg_ids", [])
        if old_ids:
            try:
                await bot.delete_messages(
                    chat_id=callback.message.chat.id,
                    message_ids=old_ids[:100],
                )
            except TelegramBadRequest:
                for mid in old_ids:
                    try:
                        await bot.delete_message(
                            chat_id=callback.message.chat.id, message_id=mid
                        )
                    except TelegramBadRequest:
                        pass
        await _send_account_album(
            bot,
            callback.message.chat.id,
            state,
            acc,
            acc_idx,
            len(browse_ids),
            config.service_fee_per_side,
        )


@router.callback_query(F.data.startswith("b_buy:"))
async def request_buy(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    user = callback.from_user
    if not user:
        return

    account_id = int(callback.data.split(":")[1])
    acc = await db.get_account(account_id)
    if not acc or acc["status"] != "approved":
        await callback.answer("Kechirasiz, bu akkaunt allaqachon sotilgan.", show_alert=True)
        return

    if acc["seller_id"] == user.id:
        await callback.answer("O'zingizning akkauntingizni sotib ololmaysiz!", show_alert=True)
        return

    if await db.has_active_deal(account_id, user.id):
        await callback.answer(
            "Siz bu akkaunt bo'yicha allaqachon so'rov yuborgansiz. Admin javobini kuting!",
            show_alert=True,
        )
        return

    await db.upsert_user(user.id, user.username, user.full_name)
    deal_id = await db.create_deal(
        account_id=account_id,
        buyer_id=user.id,
        seller_id=acc["seller_id"],
        fee_total_usd=config.total_service_fee,
    )

    buyer_row = await db.get_user(user.id)
    seller_row = await db.get_user(acc["seller_id"])
    e_title = tg_emoji("5465645565503123133", "🎮")
    e_safe = tg_emoji("5271586238556574482", "🛡")
    e_user = tg_emoji("5972291697424473566", "👤")
    e_ok = tg_emoji("5971815857997750999", "✅")
    admin_text = (
        f"🆕 <b>Yangi buyurtma #{deal_id}</b>\n\n"
        f"{e_title}\u00A0 <b>Akkaunt:</b> #{acc['id']} ({format_price_uzs(acc['price_usd'])} | {acc['level']} LVL)\n"
        f"{e_user}\u00A0 <b>Xaridor:</b> {format_user_link(user.id, buyer_row)}\n"
        f"{e_user}\u00A0 <b>Sotuvchi:</b> {format_user_link(acc['seller_id'], seller_row)}\n\n"
        "<i>Birinchi bo'lib tugmani bosgan admin buyurtmani oladi:</i>"
    )

    if config.admin_group_id:
        try:
            msg = await bot.send_message(
                chat_id=config.admin_group_id,
                text=admin_text,
                reply_markup=deal_claim_kb(deal_id),
            )
            await db.set_deal_group_message(deal_id, msg.message_id)
            await db.add_deal_message(deal_id, config.admin_group_id, msg.message_id)
        except Exception:
            pass
    else:
        for adm_id in await db.get_all_admin_ids(config.super_admin_ids):
            if adm_id == config.owner_id:
                continue
            try:
                msg = await bot.send_message(
                    chat_id=adm_id,
                    text=admin_text,
                    reply_markup=deal_claim_kb(deal_id),
                )
                await db.add_deal_message(deal_id, adm_id, msg.message_id)
            except Exception:
                pass

    await callback.answer("So'rovingiz adminlarga yuborildi!", show_alert=True)
    if callback.message:
        await callback.message.answer(
            f"{e_ok}\u00A0 <b>Buyurtma #{deal_id} yaratildi!</b>\n"
            f"Akkaunt: <b>#{acc['id']}</b> ({format_price_uzs(acc['price_usd'])})\n\n"
            "Bo'sh adminlardan biri tez orada siz bilan bog'lanadi va smena jarayonini boshlaydi.\n"
            f"{e_safe}\u00A0 Sifatli va xavfsiz smena qilib beramiz."
        )
