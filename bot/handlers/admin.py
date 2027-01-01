from __future__ import annotations

import asyncio
from datetime import datetime
import html
import math
import os
from pathlib import Path
import re
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Message,
    ReplyKeyboardRemove,
)

from bot.backup import create_daily_backup, list_backup_dates
from bot.config import Config
from bot.db import Database
from bot.keyboards import (
    admin_group_detail_kb,
    admin_groups_list_kb,
    admin_panel_kb,
    admin_sold_accounts_kb,
    approval_mode_kb,
    approved_account_back_kb,
    approved_accounts_list_kb,
    assign_admin_group_kb,
    backup_calendar_kb,
    broadcast_buttons_step_kb,
    broadcast_confirm_kb,
    build_custom_url_kb,
    cancel_kb,
    channel_confirm_kb,
    channels_manage_kb,
    deal_claimed_kb,
    deal_manage_kb,
    helper_admin_detail_kb,
    helper_admins_list_kb,
    helper_zakaz_contact_kb,
    main_menu_kb,
    maintenance_menu_kb,
    maintenance_text_choice_kb,
    owner_list_nav_kb,
    payment_settings_kb,
    user_account_photos_kb,
    user_detail_kb,
    users_list_kb,
)
from bot.middlewares import DEFAULT_MAINTENANCE_TEXT, MAINTENANCE_IMAGE_PATH
from bot.utils import (
    format_account_caption,
    format_price_uzs,
    format_user_link,
    is_any_admin,
    is_helper_only,
    is_owner,
    is_super_admin,
    notify_users_new_listing,
    num_tg_emoji,
    tg_emoji,
)

router = Router()

USERS_PER_PAGE = 8


class AdminStates(StatesGroup):
    waiting_reject_reason = State()
    waiting_new_admin_id = State()
    waiting_new_admin_group_name = State()
    waiting_channel_link = State()
    waiting_broadcast_content = State()
    waiting_broadcast_buttons = State()
    waiting_user_dm = State()
    waiting_maintenance_text = State()
    waiting_listing_fee = State()
    waiting_helper_topup_amount = State()
    waiting_group_name = State()
    waiting_group_rename = State()
    waiting_default_group_name = State()
    waiting_sell_admins_msg = State()
    waiting_bot_name = State()
    waiting_bot_desc = State()


@router.message(Command("admin"))
@router.message(F.text.in_({"Admin panel", "🛡 Admin panel"}))
async def open_admin_panel(message: Message, db: Database, config: Config) -> None:
    user = message.from_user
    if not user or not await is_any_admin(user.id, config, db):
        return
    is_sup = is_super_admin(user.id, config)
    is_own = is_owner(user.id, config)
    e_adm = tg_emoji("5211080779399980763", "👑") if is_sup else tg_emoji("5402372176017927517", "🛡")
    role_label = "Super Admin paneli" if is_sup else "Yordamchi Admin paneli"
    await message.answer(
        f"{e_adm}\u00A0 <b>{role_label}:</b>",
        reply_markup=admin_panel_kb(is_sup, is_own),
    )


@router.callback_query(F.data == "adm:home")
async def admin_home_cb(callback: CallbackQuery, db: Database, config: Config) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    is_sup = is_super_admin(user.id, config)
    is_own = is_owner(user.id, config)
    e_adm = tg_emoji("5211080779399980763", "👑") if is_sup else tg_emoji("5402372176017927517", "🛡")
    role_label = "Super Admin paneli" if is_sup else "Yordamchi Admin paneli"
    if callback.message:
        try:
            await callback.message.edit_text(
                f"{e_adm}\u00A0 <b>{role_label}:</b>",
                reply_markup=admin_panel_kb(is_sup, is_own),
            )
        except TelegramBadRequest:
            await callback.message.answer(
                f"{e_adm}\u00A0 <b>{role_label}:</b>",
                reply_markup=admin_panel_kb(is_sup, is_own),
            )
    await callback.answer()


# ==================== MODERATSIYA (Barcha adminlar) ====================


@router.callback_query(F.data == "adm:pending")
async def list_pending(callback: CallbackQuery, db: Database, config: Config) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    pending = await db.list_pending_accounts()
    if not pending:
        await callback.answer("Kutilayotgan e'lonlar yo'q ✅", show_alert=True)
        return

    e_shield = tg_emoji("5402372176017927517", "🛡")
    for row in pending[:5]:
        acc = await db.get_account(row["id"])
        if acc and acc["photos"] and callback.message:
            caption = format_account_caption(acc, for_moderation=True)
            media = [
                InputMediaPhoto(
                    media=fid,
                    caption=caption if idx == 0 else None,
                    parse_mode="HTML" if idx == 0 else None,
                )
                for idx, fid in enumerate(acc["photos"][:10])
            ]
            await callback.message.answer_media_group(media=media)
            await callback.message.answer(
                text=f"{e_shield}\u00A0 <b>Moderatsiya — Akkaunt #{acc['id']}</b>",
                reply_markup=moderation_kb(acc["id"]),
            )
    await callback.answer()


@router.callback_query(F.data.startswith("mod_ok:"))
async def moderation_approve(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    if await db.get_approval_mode() == "auto":
        await callback.answer(
            "Avtomatik tasdiqlash yoqilgan, qo'lda tasdiqlab bo'lmaydi!", show_alert=True
        )
        return

    account_id = int(callback.data.split(":")[1])
    ok = await db.moderate_account(account_id, user.id, approve=True)
    if not ok:
        await callback.answer("Bu e'lon allaqachon ko'rib chiqilgan.", show_alert=True)
        return

    acc = await db.get_account(account_id)
    e_ok = tg_emoji("5404637341769839442", "✅")
    e_banner = tg_emoji("5433780275421161370", "📢")
    if callback.message:
        text = f"{e_ok}\u00A0 <b>Akkaunt #{account_id} TASDIQLANDI</b>\nAdmin: {html.escape(user.full_name)}"
        try:
            if callback.message.photo:
                await callback.message.edit_caption(caption=text, reply_markup=None)
            else:
                await callback.message.edit_text(text=text, reply_markup=None)
        except TelegramBadRequest:
            pass

    if acc:
        asyncio.create_task(notify_users_new_listing(bot, db, config, acc))
        try:
            await bot.send_message(
                chat_id=acc["seller_id"],
                text=(
                    f"{e_banner}\n\n"
                    f"{e_ok}\u00A0 <b>E'loningiz #{account_id} tasdiqlandi va katalogga qo'shildi!</b>"
                ),
            )
        except Exception:
            pass
    await callback.answer("Tasdiqlandi ✅")


@router.callback_query(F.data.startswith("mod_no:"))
async def moderation_reject_start(
    callback: CallbackQuery, state: FSMContext, db: Database, config: Config
) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    if await db.get_approval_mode() == "auto":
        await callback.answer(
            "Avtomatik tasdiqlash yoqilgan, qo'lda rad etib bo'lmaydi!", show_alert=True
        )
        return

    account_id = int(callback.data.split(":")[1])
    acc = await db.get_account(account_id)
    if not acc or acc["status"] != "pending":
        await callback.answer("Bu e'lon allaqachon ko'rib chiqilgan.", show_alert=True)
        return

    await state.set_state(AdminStates.waiting_reject_reason)
    await state.update_data(reject_account_id=account_id)
    if callback.message:
        e_no = tg_emoji("5971958979192962630", "❌")
        await callback.message.reply(
            f"{e_no}\u00A0 <b>Akkaunt #{account_id}</b> ni rad etish sababini yozing (masalan: <i>Rasmda PUBG ID ko'rinib qolgan</i>):"
        )
    await callback.answer()


@router.message(AdminStates.waiting_reject_reason)
async def moderation_reject_finish(
    message: Message, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    user = message.from_user
    if not user or not await is_any_admin(user.id, config, db):
        return

    data = await state.get_data()
    account_id = data.get("reject_account_id")
    reason = (message.text or "Qoidalarga mos emas").strip()[:300]
    await state.clear()

    if not account_id:
        return

    acc = await db.get_account(account_id)
    ok = await db.moderate_account(
        account_id, user.id, approve=False, reject_reason=reason
    )
    if not ok:
        await message.answer("Bu e'lon allaqachon ko'rib chiqilgan.")
        return

    await db.admin_delete_account(account_id)

    e_no = tg_emoji("5971958979192962630", "❌")
    e_banner = tg_emoji("5433780275421161370", "📢")
    await message.answer(f"{e_no}\u00A0 Akkaunt #{account_id} rad etildi va bazadan o'chirildi.")
    if acc:
        asyncio.create_task(notify_users_new_listing(bot, db, config, acc))
        try:
            await bot.send_message(
                chat_id=acc["seller_id"],
                text=(
                    f"{e_banner}\n\n"
                    f"{e_no}\u00A0 <b>E'loningiz #{account_id} rad etildi.</b>\n"
                    f"Sabab: <i>{html.escape(reason)}</i>\n\n"
                    "Kamchilikni tuzatib qayta joylashingiz mumkin."
                ),
            )
        except Exception:
            pass


# ==================== BITIMLAR / SMENA (Barcha adminlar) ====================


@router.callback_query(F.data.startswith("deal_claim:"))
async def claim_deal(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Faqat adminlar buyurtma ola oladi!", show_alert=True)
        return

    await db.upsert_user(user.id, user.username, user.full_name)
    deal_id = int(callback.data.split(":")[1])
    claimed = await db.claim_deal(deal_id, user.id)
    if not claimed:
        await callback.answer("Bu buyurtmani boshqa admin allaqachon oldi!", show_alert=True)
        return

    deal = await db.get_deal(deal_id)
    if not deal:
        return
    acc = await db.get_account(deal["account_id"])
    buyer_row = await db.get_user(deal["buyer_id"])
    seller_row = await db.get_user(deal["seller_id"])

    e_adm = tg_emoji("5972291697424473566", "👨‍💼")
    e_title = tg_emoji("5465645565503123133", "🎮")
    e_deal = tg_emoji("5434151601113705962", "🤝")
    e_date = tg_emoji("5974359633983186708", "📅")
    e_usd = tg_emoji("5409048419211682843", "💵")

    e_lock = tg_emoji("5974123548220858209", "🔒")
    claimed_text = (
        f"{e_lock}\u00A0 <b>Buyurtma #{deal_id} band qilindi</b>\n"
        f"{e_adm}\u00A0 Admin: {format_user_link(user.id, await db.get_user(user.id))}\n"
        f"{e_title}\u00A0 Akkaunt: #{deal['account_id']}"
    )
    claimed_kb = deal_claimed_kb()
    msg_refs = await db.list_deal_messages(deal_id)
    if msg_refs:
        for c_id, m_id in msg_refs:
            try:
                await bot.edit_message_text(
                    chat_id=c_id,
                    message_id=m_id,
                    text=claimed_text,
                    reply_markup=claimed_kb,
                )
            except TelegramBadRequest:
                pass
    elif callback.message:
        try:
            await callback.message.edit_text(claimed_text, reply_markup=claimed_kb)
        except TelegramBadRequest:
            pass

    owner_line = (
        f" ({html.escape(acc['owner_username'])})"
        if acc and acc.get("owner_username")
        else ""
    )
    private_text = (
        f"{e_deal}\u00A0 <b>Siz Buyurtma #{deal_id} ni oldingiz!</b>\n\n"
        f"{e_title}\u00A0 <b>Akkaunt:</b> #{deal['account_id']} "
        f"({format_price_uzs(acc['price_usd']) if acc else '?'} | {acc['level'] if acc else '?'} LVL)\n\n"
        f"{e_adm}\u00A0 <b>Xaridor:</b> {format_user_link(deal['buyer_id'], buyer_row)}\n"
        f"{e_adm}\u00A0 <b>Sotuvchi:</b> {format_user_link(deal['seller_id'], seller_row)}{owner_line}\n\n"
        "Ikkala tomon bilan lichkada kelishib, smena qilib bering va natijani belgilang:"
    )
    try:
        await bot.send_message(
            chat_id=user.id,
            text=private_text,
            reply_markup=deal_manage_kb(deal_id, deal["fee_total_usd"]),
        )
    except Exception:
        await callback.answer(
            "Botga shaxsiy chatda /start bosing, aks holda tafsilotlarni yubora olmaydi!",
            show_alert=True,
        )
        return

    await callback.answer("Buyurtma sizga biriktirildi! Shaxsiy chatni tekshiring.")


@router.callback_query(F.data.startswith("deal_done:"))
async def complete_deal(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    deal_id = int(callback.data.split(":")[1])
    ok = await db.close_deal(deal_id, user.id, completed=True)
    if not ok:
        await callback.answer("Bitim topilmadi yoki allaqachon yopilgan.", show_alert=True)
        return

    deal = await db.get_deal(deal_id)
    e_ok = tg_emoji("5971815857997750999", "✅")
    if callback.message:
        await callback.message.edit_text(
            f"{e_ok}\u00A0 <b>Buyurtma #{deal_id} MUVAFFAQIYATLI YOPILDI!</b>"
        )
    if deal:
        for uid in (deal["buyer_id"], deal["seller_id"]):
            try:
                await bot.send_message(
                    uid,
                    f"{e_ok}\u00A0 <b>Buyurtma #{deal_id}</b> muvaffaqiyatli yakunlandi! Xizmatimizdan foydalanganingiz uchun rahmat.",
                )
            except Exception:
                pass
    await callback.answer("Bitim yopildi ✅")


@router.callback_query(F.data.startswith("deal_cancel:"))
async def cancel_deal(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    deal_id = int(callback.data.split(":")[1])
    ok = await db.close_deal(deal_id, user.id, completed=False)
    if not ok:
        await callback.answer("Bitim topilmadi yoki allaqachon yopilgan.", show_alert=True)
        return

    deal = await db.get_deal(deal_id)
    e_no = tg_emoji("5971958979192962630", "❌")
    if callback.message:
        await callback.message.edit_text(
            f"{e_no}\u00A0 <b>Buyurtma #{deal_id} bekor qilindi.</b>\nAkkaunt katalogda qoldi."
        )
    if deal:
        for uid in (deal["buyer_id"], deal["seller_id"]):
            try:
                await bot.send_message(
                    uid, f"ℹ️ <b>Buyurtma #{deal_id}</b> admin tomonidan bekor qilindi."
                )
            except Exception:
                pass
    await callback.answer("Bekor qilindi")


@router.callback_query(F.data == "adm:my_deals")
async def my_active_deals(callback: CallbackQuery, db: Database, config: Config) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    deals = await db.list_admin_active_deals(user.id)
    if not deals:
        await callback.answer("Sizda hozircha faol bitimlar yo'q.", show_alert=True)
        return

    e_list = tg_emoji("5983591923883972553", "📋")
    lines = [f"{e_list}\u00A0 <b>Sizning faol bitimlaringiz:</b>\n"]
    for d in deals:
        lines.append(
            f"• Buyurtma <b>#{d['id']}</b> | Akk #{d['account_id']} ({format_price_uzs(d['price_usd'])}, {d['level']} LVL)"
        )
    if callback.message:
        await callback.message.answer("\n".join(lines))
    await callback.answer()


@router.callback_query(F.data == "adm:my_sold")
async def my_sold_accounts(callback: CallbackQuery, db: Database, config: Config) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    sold = await db.list_admin_sold_accounts(user.id)
    if not sold:
        await callback.answer("Siz hali birorta ham akkaunt sotmagansiz.", show_alert=True)
        return

    e_ok = tg_emoji("5971815857997750999", "✅")
    lines = [
        f"{e_ok}\u00A0 <b>Siz sotgan akkauntlar</b> (jami: {len(sold)} ta):\n"
    ]
    for s in sold[:15]:
        closed = (s.get("closed_at") or "")[:16]
        owner = f" | {html.escape(s['owner_username'])}" if s.get("owner_username") else ""
        lines.append(
            f"• Bitim <b>#{s['deal_id']}</b> | Akk <b>#{s['account_id']}</b> — {format_price_uzs(s['price_usd'])} ({s['level']} LVL){owner} [{closed}]"
        )
    lines.append("\n<i>Batafsil e'lon va rasmlarni ko'rish uchun pastdan tanlang:</i>")

    if callback.message:
        await callback.message.answer(
            "\n".join(lines),
            reply_markup=admin_sold_accounts_kb(sold),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_sold_view:"))
async def view_my_sold_account(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    account_id = int(callback.data.split(":")[1])
    acc = await db.get_account(account_id)
    if not acc or not acc["photos"]:
        await callback.answer("E'lon yoki rasmlar topilmadi.", show_alert=True)
        return

    caption = format_account_caption(acc, for_moderation=True)
    media = [
        InputMediaPhoto(
            media=fid,
            caption=caption if idx == 0 else None,
            parse_mode="HTML" if idx == 0 else None,
        )
        for idx, fid in enumerate(acc["photos"][:10])
    ]
    if callback.message:
        await callback.message.answer_media_group(media=media)
    await callback.answer()


# ==================== SUPER ADMIN: FOYDALANUVCHILAR ====================


@router.callback_query(F.data.startswith("u_page:"))
async def list_users_page(callback: CallbackQuery, db: Database, config: Config) -> None:
    user = callback.from_user
    if not user or not is_super_admin(user.id, config):
        await callback.answer("Faqat Super Admin ko'ra oladi!", show_alert=True)
        return

    page = max(0, int(callback.data.split(":")[1]))
    total = await db.count_users()
    total_pages = max(1, math.ceil(total / USERS_PER_PAGE))
    if page >= total_pages:
        page = total_pages - 1

    users = await db.list_users(offset=page * USERS_PER_PAGE, limit=USERS_PER_PAGE)
    e_users = tg_emoji("5433714150104671547", "👥")
    text = f"{e_users}\u00A0 <b>Foydalanuvchilar ro'yxati</b> (jami: {total} ta)\n\nBatafsil ma'lumot va e'lonlarni ko'rish uchun tanlang:"
    kb = users_list_kb(users, page, total_pages)

    if callback.message:
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.answer(text, reply_markup=kb)
    await callback.answer()


def _build_user_card_text(u: dict) -> str:
    e_ban = tg_emoji("5404389655300842060", "⛔")
    e_ok = tg_emoji("5971815857997750999", "✅")
    e_user = tg_emoji("5972291697424473566", "👤")
    e_links = tg_emoji("6276229331618372151", "🔗")
    e_shield = tg_emoji("5402372176017927517", "🛡")
    e_date = tg_emoji("5974359633983186708", "📅")
    e_box = tg_emoji("5434124787632877388", "📦")

    status = f"{e_ban}\u00A0 BLOKLANGAN" if u["is_banned"] else f"{e_ok}\u00A0 Faol"
    uname = f"@{html.escape(u['username'])}" if u.get("username") else "yo'q"
    accounts = u.get("accounts", [])
    lines = [
        f"{e_user}\u00A0 <b>Foydalanuvchi ma'lumotlari</b>\n",
        f"🆔 <b>ID:</b> <code>{u['user_id']}</code>",
        f"{e_user}\u00A0 <b>Ism:</b> {format_user_link(u['user_id'], u)}",
        f"{e_links}\u00A0 <b>Username:</b> {uname}",
        f"{e_shield}\u00A0 <b>Holati:</b> {status}",
        f"{e_date}\u00A0 <b>Ro'yxatdan o'tgan:</b> {u['created_at']}",
        f"{e_box}\u00A0 <b>Yuklagan e'lonlari:</b> {len(accounts)} ta",
    ]
    if accounts:
        lines.append("\n<b>E'lonlar ro'yxati (rasmlarni ko'rish uchun pastdan tanlang):</b>")
        for acc in accounts[:10]:
            lines.append(
                f"• #{acc['id']} — {format_price_uzs(acc['price_usd'])} | {acc['level']} LVL | [{acc['status']}] ({len(acc.get('photos', []))} rasm)"
            )
    return "\n".join(lines)


@router.callback_query(F.data.startswith("u_view:"))
async def view_user_detail(callback: CallbackQuery, db: Database, config: Config) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin ko'ra oladi!", show_alert=True)
        return

    _, uid_str, page_str = callback.data.split(":")
    target_id = int(uid_str)
    back_page = int(page_str)

    u = await db.get_user_full_details(target_id)
    if not u:
        await callback.answer("Foydalanuvchi topilmadi.", show_alert=True)
        return

    text = _build_user_card_text(u)
    kb = user_detail_kb(target_id, bool(u["is_banned"]), u["accounts"], back_page)
    if callback.message:
        if callback.message.photo:
            await callback.message.answer(text, reply_markup=kb)
        else:
            try:
                await callback.message.edit_text(text, reply_markup=kb)
            except TelegramBadRequest:
                await callback.message.answer(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("u_ban:"))
async def toggle_user_ban(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin bloklashi mumkin!", show_alert=True)
        return

    _, uid_str, ban_str, page_str = callback.data.split(":")
    target_id = int(uid_str)
    ban = ban_str == "1"
    back_page = int(page_str)

    if target_id in config.super_admin_ids:
        await callback.answer("Super Adminni bloklab bo'lmaydi!", show_alert=True)
        return

    await db.set_ban(target_id, ban)
    u = await db.get_user_full_details(target_id)
    if u and callback.message:
        text = _build_user_card_text(u)
        kb = user_detail_kb(target_id, bool(u["is_banned"]), u["accounts"], back_page)
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            pass

    try:
        e_ban = tg_emoji("5404389655300842060", "⛔")
        e_unban = tg_emoji("5402418754938254377", "✅")
        msg = (
            f"{e_ban}\u00A0 Siz Super Admin tomonidan botdan bloklandingiz."
            if ban
            else f"{e_unban}\u00A0 Siz blokdan chiqarildingiz, botdan foydalanishingiz mumkin."
        )
        await bot.send_message(target_id, msg)
    except Exception:
        pass

    await callback.answer("Bloklandi ⛔" if ban else "Blokdan chiqarildi ✅")


@router.callback_query(F.data.startswith("ha_topup:"))
async def helper_manual_topup_start(
    callback: CallbackQuery, state: FSMContext, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin to'ldira oladi!", show_alert=True)
        return
    target_id = int(callback.data.split(":")[1])
    adm = await db.get_helper_admin_details(target_id)
    if not adm:
        await callback.answer("Admin topilmadi.", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_helper_topup_amount)
    await state.update_data(topup_target_id=target_id)
    if callback.message:
        await callback.message.answer(
            f"💵 <b>Admin hisobini to'ldirish</b> (ID: <code>{target_id}</code>)\n"
            f"• Hozirgi balans: <b>{format_price_uzs(adm.get('balance_uzs', 0))}</b>\n\n"
            "Qo'shmoqchi bo'lgan summani UZS da kiriting (masalan: <code>10000</code>):",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_helper_topup_amount)
async def helper_manual_topup_finish(
    message: Message, state: FSMContext, bot: Bot, db: Database, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    raw = re.sub(r"[^\d]", "", message.text or "")
    if not raw.isdigit() or int(raw) < 100 or int(raw) > 50_000_000:
        await message.answer("To'g'ri summa kiriting (masalan: <code>10000</code>).")
        return
    amount = int(raw)
    data = await state.get_data()
    target_id = int(data.get("topup_target_id", 0))
    await state.clear()
    if not target_id:
        return

    new_bal = await db.adjust_helper_balance(target_id, amount)
    e_ok = tg_emoji("5971815857997750999", "✅")
    await message.answer(
        f"{e_ok}\u00A0 Admin (<code>{target_id}</code>) hisobiga <b>{format_price_uzs(amount)}</b> qo'shildi!\n"
        f"💳 <b>Yangi balans:</b> {format_price_uzs(new_bal)}",
        reply_markup=main_menu_kb(True, is_own=is_owner(message.from_user.id, config)),
    )
    try:
        await bot.send_message(
            chat_id=target_id,
            text=(
                f"{e_ok}\u00A0 <b>Hisobingiz Super Admin tomonidan to'ldirildi!</b>\n\n"
                f"➕ <b>Qo'shildi:</b> {format_price_uzs(amount)}\n"
                f"💳 <b>Joriy balans:</b> {format_price_uzs(new_bal)}"
            ),
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("u_msg:"))
async def start_user_dm(
    callback: CallbackQuery, state: FSMContext, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin xabar yubora oladi!", show_alert=True)
        return

    _, uid_str, _page_str = callback.data.split(":")
    target_id = int(uid_str)
    await state.set_state(AdminStates.waiting_user_dm)
    await state.update_data(dm_user_id=target_id)
    e_msg = tg_emoji("5402612462258268459", "✉️")
    if callback.message:
        await callback.message.answer(
            f"{e_msg}\u00A0 <b>Foydalanuvchiga (<code>{target_id}</code>) yubormoqchi bo'lgan xabaringizni yozing</b> "
            "(matn, rasm yoki video yuborishingiz mumkin):",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_user_dm)
async def finish_user_dm(
    message: Message, state: FSMContext, bot: Bot, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return

    data = await state.get_data()
    target_id = data.get("dm_user_id")
    await state.clear()
    if not target_id:
        return

    sig = (
        f"{tg_emoji('5433780275421161370', '🛠')}\u00A0 <i>Texnik yordamchi</i>"
        if is_owner(message.from_user.id, config)
        else f"{tg_emoji('5972291697424473566', '👨‍💼')}\u00A0 <i>Admin</i>"
    )
    try:
        if message.text and not message.photo and not message.video:
            e_head = tg_emoji("5402494419377111797", "💬")
            await bot.send_message(
                chat_id=int(target_id),
                text=f"{e_head}\u00A0 <b>Admin xabari:</b>\n\n{html.escape(message.text)}\n\n{sig}",
            )
        else:
            cap = ((html.escape(message.caption) + "\n\n") if message.caption else "") + sig
            await bot.copy_message(
                chat_id=int(target_id),
                from_chat_id=message.chat.id,
                message_id=message.message_id,
                caption=cap,
                parse_mode="HTML",
            )
        e_ok = tg_emoji("5404637341769839442", "✅")
        await message.answer(
            f"{e_ok}\u00A0 <b>Xabar foydalanuvchiga (<code>{target_id}</code>) yuborildi!</b>",
            reply_markup=main_menu_kb(True),
        )
    except Exception:
        e_no = tg_emoji("5971958979192962630", "❌")
        await message.answer(
            f"{e_no}\u00A0 Xabarni yuborib bo'lmadi (foydalanuvchi botni bloklagan bo'lishi mumkin).",
            reply_markup=main_menu_kb(True),
        )


@router.callback_query(F.data.startswith("u_acc:"))
async def view_user_account_photos(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin ko'ra oladi!", show_alert=True)
        return

    _, acc_id_str, _photo_idx_str, uid_str, page_str = callback.data.split(":")
    acc = await db.get_account(int(acc_id_str))
    if not acc or not acc["photos"]:
        await callback.answer("Bu e'londa rasmlar topilmadi.", show_alert=True)
        return

    caption = format_account_caption(acc, for_moderation=True)
    media = [
        InputMediaPhoto(
            media=fid,
            caption=caption if idx == 0 else None,
            parse_mode="HTML" if idx == 0 else None,
        )
        for idx, fid in enumerate(acc["photos"][:10])
    ]
    kb = user_account_photos_kb(
        acc["id"],
        int(uid_str),
        int(page_str),
        status=acc["status"],
    )
    if callback.message:
        await callback.message.answer_media_group(media=media)
        e_box = tg_emoji("5434124787632877388", "📦")
        await callback.message.answer(
            text=f"{e_box}\u00A0 <b>Akkaunt #{acc['id']}</b> boshqaruvi:",
            reply_markup=kb,
        )
    await callback.answer()


@router.callback_query(F.data.startswith("sa_hide:"))
async def super_admin_toggle_hide(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin boshqarishi mumkin!", show_alert=True)
        return

    _, acc_id_str, hide_str, uid_str, page_str = callback.data.split(":")
    account_id = int(acc_id_str)
    hide = hide_str == "1"
    ok = await db.set_account_visibility(account_id, hide=hide)
    if not ok:
        await callback.answer("Bu e'lon holatini o'zgartirib bo'lmadi.", show_alert=True)
        return

    acc = await db.get_account(account_id)
    if acc and callback.message:
        kb = user_account_photos_kb(
            acc["id"],
            int(uid_str),
            int(page_str),
            status=acc["status"],
        )
        try:
            await callback.message.edit_reply_markup(reply_markup=kb)
        except TelegramBadRequest:
            pass
    await callback.answer("E'lon yashirildi" if hide else "E'lon qayta ochildi")


@router.callback_query(F.data.startswith("sa_del:"))
async def super_admin_delete_account(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin o'chira oladi!", show_alert=True)
        return

    _, acc_id_str, uid_str, page_str = callback.data.split(":")
    account_id = int(acc_id_str)
    ok = await db.admin_delete_account(account_id)
    if not ok:
        await callback.answer("E'lon topilmadi.", show_alert=True)
        return

    if callback.message:
        e_del = tg_emoji("5974547070650948587", "🗑")
        text = f"{e_del}\u00A0 <b>Akkaunt #{account_id} Super Admin tomonidan o'chirildi.</b>"
        try:
            if callback.message.photo:
                await callback.message.edit_caption(caption=text, reply_markup=None)
            else:
                await callback.message.edit_text(text=text, reply_markup=None)
        except TelegramBadRequest:
            pass
    await callback.answer("E'lon o'chirildi")


# ==================== SUPER ADMIN: YORDAMCHI ADMINLAR ====================


@router.callback_query(F.data == "adm:helpers")
async def list_helper_admins(callback: CallbackQuery, db: Database, config: Config) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin ko'ra oladi!", show_alert=True)
        return

    admins = await db.list_helper_admins()
    def_gname = await db.get_default_admin_group_name()
    e_adm = tg_emoji("5972291697424473566", "👨‍💼")
    lines = [f"{e_adm}\u00A0 <b>Yordamchi adminlar ro'yxati</b> (jami: {len(admins)} ta)\n"]
    if not admins:
        lines.append("<i>Hozircha yordamchi adminlar qo'shilmagan.</i>")
    else:
        grouped: dict[str, list[dict]] = {}
        for a in admins:
            gname = a.get("group_name") or def_gname
            grouped.setdefault(gname, []).append(a)
        for gname, g_admins in grouped.items():
            lines.append(f"\n📢 <b>{html.escape(gname)}</b>")
            for idx, a in enumerate(g_admins, start=1):
                uname = (
                    f"@{html.escape(a['username'])}"
                    if a.get("username")
                    else html.escape(a.get("full_name") or str(a["user_id"]))
                )
                lines.append(f"{idx}) {uname} — /ha_{a['user_id']}")
        lines.append("\n<i>Adminni boshqarish (balans, guruh, bloklash) uchun yonidagi /ha_... ustiga bosing.</i>")

    text = "\n".join(lines)
    kb = helper_admins_list_kb(admins)
    if callback.message:
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.answer(text, reply_markup=kb)
    await callback.answer()


@router.message(F.text.regexp(r"^/ha_\d+$"))
async def view_helper_admin_cmd(
    message: Message, db: Database, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    target_id = int((message.text or "").split("_", 1)[1])
    adm = await db.get_helper_admin_details(target_id)
    if not adm:
        await message.answer("Admin topilmadi.")
        return
    uname = f"@{html.escape(adm['username'])}" if adm.get("username") else "yo'q"
    is_banned = bool(adm.get("is_banned"))
    status_str = "⛔ Bloklangan" if is_banned else "✅ Faol"
    grp_str = html.escape(adm.get("group_name") or "Biriktirilmagan")
    e_adm = tg_emoji("5972291697424473566", "👨‍💼")
    e_links = tg_emoji("6276229331618372151", "🔗")
    e_ok = tg_emoji("5971815857997750999", "✅")
    e_date = tg_emoji("5974359633983186708", "📅")
    e_usd = tg_emoji("5409048419211682843", "💵")
    text = (
        f"{e_adm}\u00A0 <b>Yordamchi admin ma'lumotlari</b>\n\n"
        f"🆔 <b>ID:</b> <code>{adm['user_id']}</code>\n"
        f"{e_adm}\u00A0 <b>Ism:</b> {format_user_link(adm['user_id'], adm)}\n"
        f"{e_links}\u00A0 <b>Username:</b> {uname}\n"
        f"📢 <b>Kanal / Guruh:</b> {grp_str}\n"
        f"🔒 <b>Holati:</b> {status_str}\n"
        f"💳 <b>Balans:</b> {format_price_uzs(adm.get('balance_uzs', 0))}\n"
        f"{e_date}\u00A0 <b>Tayinlangan sana:</b> {adm['created_at']}\n"
        f"⏳ <b>Jarayondagi bitimlari:</b> {adm['active_cnt']} ta\n"
        f"{e_ok}\u00A0 <b>Yopgan bitimlari:</b> {adm['closed_cnt']} ta\n"
        f"{e_usd}\u00A0 <b>Jami keltirgan komissiya:</b> {format_price_uzs(adm['earned'])}"
    )
    await message.answer(text, reply_markup=helper_admin_detail_kb(target_id, is_banned))


@router.callback_query(F.data == "ha_msg:edit")
async def sell_admins_msg_edit_start(
    callback: CallbackQuery, state: FSMContext, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    cur = await db.get_setting("sell_admins_message_html", "")
    await state.set_state(AdminStates.waiting_sell_admins_msg)
    if callback.message:
        preview_note = f"\n\n📌 <b>Hozirgi matn:</b>\n{cur}" if cur else ""
        await callback.message.answer(
            "📝 <b>Sotuv adminlari ro'yxati xabarini yozing:</b>\n\n"
            "Namuna:\n"
            "<code>Qaysi admin bilan ishlamoqchisiz?\n\n"
            "DIKTATOR SALE\n"
            "@admin1\n"
            "@admin2</code>"
            f"{preview_note}",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_sell_admins_msg)
async def sell_admins_msg_preview(
    message: Message, state: FSMContext, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    html_txt = (message.html_text or "").strip()
    if len(html_txt) < 3:
        await message.answer("Iltimos, xabar matnini yozing.")
        return
    await state.update_data(draft_sell_admins_html=html_txt)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Saqlash",
                    callback_data="ha_msg:save",
                    style="success",
                    icon_custom_emoji_id="5404637341769839442",
                ),
                InlineKeyboardButton(
                    text="Bekor qilish",
                    callback_data="adm:helpers",
                    style="danger",
                    icon_custom_emoji_id="5971958979192962630",
                ),
            ]
        ]
    )
    await message.answer(
        f"👀 <b>Ko'rinishi:</b>\n\n{html_txt}",
        reply_markup=kb,
    )


@router.callback_query(F.data == "ha_msg:save")
async def sell_admins_msg_save(
    callback: CallbackQuery, state: FSMContext, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    data = await state.get_data()
    html_txt = data.get("draft_sell_admins_html", "")
    await state.clear()
    if not html_txt:
        await callback.answer("Xabar topilmadi.", show_alert=True)
        return
    await db.set_setting("sell_admins_message_html", html_txt)
    await callback.answer("Saqlandi ✅")
    if callback.message:
        await callback.message.answer(
            "✅ <b>Sotuv adminlari ro'yxati xabari saqlandi!</b>\n"
            "Endi foydalanuvchilar «Akkaunt sotish» ni bosganda shu xabar chiqadi.",
            reply_markup=main_menu_kb(True, is_own=is_owner(callback.from_user.id, config)),
        )


@router.callback_query(F.data == "bot_cfg:name")
async def bot_name_change_start(
    callback: CallbackQuery, state: FSMContext, bot: Bot, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin o'zgartira oladi!", show_alert=True)
        return
    try:
        cur = await bot.get_my_name()
        cur_name = cur.name
    except Exception:
        cur_name = ""
    await state.set_state(AdminStates.waiting_bot_name)
    if callback.message:
        await callback.message.answer(
            f"✏️ <b>Hozirgi bot nomi:</b> <code>{html.escape(cur_name)}</code>\n\n"
            "Yangi bot nomini yozing (maks. 64 ta belgi):",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_bot_name)
async def bot_name_change_finish(
    message: Message, state: FSMContext, bot: Bot, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    new_name = (message.text or "").strip()[:64]
    if len(new_name) < 2:
        await message.answer("Kamida 2 ta belgi yozing.")
        return
    await state.clear()
    menu = main_menu_kb(True, is_own=is_owner(message.from_user.id, config))
    try:
        await bot.set_my_name(name=new_name)
        await message.answer(
            f"✅ <b>Bot nomi o'zgartirildi:</b> {html.escape(new_name)}",
            reply_markup=menu,
        )
    except Exception as exc:
        await message.answer(
            f"❌ Bot nomini o'zgartirib bo'lmadi: <code>{html.escape(str(exc))}</code>",
            reply_markup=menu,
        )


@router.callback_query(F.data == "bot_cfg:desc")
async def bot_desc_change_start(
    callback: CallbackQuery, state: FSMContext, bot: Bot, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin o'zgartira oladi!", show_alert=True)
        return
    try:
        cur = await bot.get_my_description()
        cur_desc = cur.description
    except Exception:
        cur_desc = ""
    await state.set_state(AdminStates.waiting_bot_desc)
    if callback.message:
        cur_note = f"\n\n📌 <b>Hozirgi tavsif:</b>\n<code>{html.escape(cur_desc)}</code>" if cur_desc else ""
        await callback.message.answer(
            f"📝 <b>Botning yangi tavsifini yozing</b> (maks. 512 ta belgi):{cur_note}",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_bot_desc)
async def bot_desc_change_finish(
    message: Message, state: FSMContext, bot: Bot, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    new_desc = (message.text or "").strip()[:512]
    if len(new_desc) < 2:
        await message.answer("Kamida 2 ta belgi yozing.")
        return
    await state.clear()
    menu = main_menu_kb(True, is_own=is_owner(message.from_user.id, config))
    try:
        await bot.set_my_description(description=new_desc)
        await message.answer(
            f"✅ <b>Bot tavsifi yangilandi!</b>",
            reply_markup=menu,
        )
    except Exception as exc:
        await message.answer(
            f"❌ Bot tavsifini o'zgartirib bo'lmadi: <code>{html.escape(str(exc))}</code>",
            reply_markup=menu,
        )


@router.callback_query(F.data.startswith("ha_view:"))
async def view_helper_admin(callback: CallbackQuery, db: Database, config: Config) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin ko'ra oladi!", show_alert=True)
        return

    target_id = int(callback.data.split(":")[1])
    adm = await db.get_helper_admin_details(target_id)
    if not adm:
        await callback.answer("Admin topilmadi.", show_alert=True)
        return

    uname = f"@{html.escape(adm['username'])}" if adm.get("username") else "yo'q"
    is_banned = bool(adm.get("is_banned"))
    status_str = "⛔ Bloklangan" if is_banned else "✅ Faol"
    grp_str = html.escape(adm.get("group_name") or "Biriktirilmagan")
    e_adm = tg_emoji("5972291697424473566", "👨‍💼")
    e_links = tg_emoji("6276229331618372151", "🔗")
    e_ok = tg_emoji("5971815857997750999", "✅")
    e_date = tg_emoji("5974359633983186708", "📅")
    e_usd = tg_emoji("5409048419211682843", "💵")
    text = (
        f"{e_adm}\u00A0 <b>Yordamchi admin ma'lumotlari</b>\n\n"
        f"🆔 <b>ID:</b> <code>{adm['user_id']}</code>\n"
        f"{e_adm}\u00A0 <b>Ism:</b> {format_user_link(adm['user_id'], adm)}\n"
        f"{e_links}\u00A0 <b>Username:</b> {uname}\n"
        f"📢 <b>Kanal / Guruh:</b> {grp_str}\n"
        f"🔒 <b>Holati:</b> {status_str}\n"
        f"💳 <b>Balans:</b> {format_price_uzs(adm.get('balance_uzs', 0))}\n"
        f"{e_date}\u00A0 <b>Tayinlangan sana:</b> {adm['created_at']}\n"
        f"⏳ <b>Jarayondagi bitimlari:</b> {adm['active_cnt']} ta\n"
        f"{e_ok}\u00A0 <b>Yopgan bitimlari:</b> {adm['closed_cnt']} ta\n"
        f"{e_usd}\u00A0 <b>Jami keltirgan komissiya:</b> {format_price_uzs(adm['earned'])}"
    )
    if callback.message:
        try:
            await callback.message.edit_text(
                text, reply_markup=helper_admin_detail_kb(target_id, is_banned)
            )
        except TelegramBadRequest:
            await callback.message.answer(
                text, reply_markup=helper_admin_detail_kb(target_id, is_banned)
            )
    await callback.answer()


@router.callback_query(F.data.startswith("ha_ban:"))
async def toggle_helper_ban(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q!", show_alert=True)
        return

    _, uid_str, ban_str = callback.data.split(":")
    target_id = int(uid_str)
    ban = ban_str == "1"
    await db.set_ban(target_id, ban)

    adm = await db.get_helper_admin_details(target_id)
    if adm and callback.message:
        uname = f"@{html.escape(adm['username'])}" if adm.get("username") else "yo'q"
        is_banned = bool(adm.get("is_banned"))
        status_str = "⛔ Bloklangan" if is_banned else "✅ Faol"
        e_adm = tg_emoji("5972291697424473566", "👨‍💼")
        e_links = tg_emoji("6276229331618372151", "🔗")
        e_ok = tg_emoji("5971815857997750999", "✅")
        e_date = tg_emoji("5974359633983186708", "📅")
        e_usd = tg_emoji("5409048419211682843", "💵")
        text = (
            f"{e_adm}\u00A0 <b>Yordamchi admin ma'lumotlari</b>\n\n"
            f"🆔 <b>ID:</b> <code>{adm['user_id']}</code>\n"
            f"{e_adm}\u00A0 <b>Ism:</b> {format_user_link(adm['user_id'], adm)}\n"
            f"{e_links}\u00A0 <b>Username:</b> {uname}\n"
            f"🔒 <b>Holati:</b> {status_str}\n"
            f"💳 <b>Balans:</b> {format_price_uzs(adm.get('balance_uzs', 0))}\n"
            f"{e_date}\u00A0 <b>Tayinlangan sana:</b> {adm['created_at']}\n"
            f"⏳ <b>Jarayondagi bitimlari:</b> {adm['active_cnt']} ta\n"
            f"{e_ok}\u00A0 <b>Yopgan bitimlari:</b> {adm['closed_cnt']} ta\n"
            f"{e_usd}\u00A0 <b>Jami keltirgan komissiya:</b> {format_price_uzs(adm['earned'])}"
        )
        try:
            await callback.message.edit_text(
                text, reply_markup=helper_admin_detail_kb(target_id, is_banned)
            )
        except TelegramBadRequest:
            pass
    await callback.answer("Bloklandi ⛔" if ban else "Blokdan chiqarildi ✅")


@router.callback_query(F.data.startswith("ha_topup:"))
async def helper_manual_topup_start(
    callback: CallbackQuery, state: FSMContext, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin to'ldira oladi!", show_alert=True)
        return
    target_id = int(callback.data.split(":")[1])
    adm = await db.get_helper_admin_details(target_id)
    if not adm:
        await callback.answer("Admin topilmadi.", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_helper_topup_amount)
    await state.update_data(topup_target_id=target_id)
    if callback.message:
        await callback.message.answer(
            f"💵 <b>Admin hisobini to'ldirish</b> (ID: <code>{target_id}</code>)\n"
            f"• Hozirgi balans: <b>{format_price_uzs(adm.get('balance_uzs', 0))}</b>\n\n"
            "Qo'shmoqchi bo'lgan summani UZS da kiriting (masalan: <code>10000</code>):",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_helper_topup_amount)
async def helper_manual_topup_finish(
    message: Message, state: FSMContext, bot: Bot, db: Database, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    raw = re.sub(r"[^\d]", "", message.text or "")
    if not raw.isdigit() or int(raw) < 100 or int(raw) > 50_000_000:
        await message.answer("To'g'ri summa kiriting (masalan: <code>10000</code>).")
        return
    amount = int(raw)
    data = await state.get_data()
    target_id = int(data.get("topup_target_id", 0))
    await state.clear()
    if not target_id:
        return

    new_bal = await db.adjust_helper_balance(target_id, amount)
    e_ok = tg_emoji("5971815857997750999", "✅")
    await message.answer(
        f"{e_ok}\u00A0 Admin (<code>{target_id}</code>) hisobiga <b>{format_price_uzs(amount)}</b> qo'shildi!\n"
        f"💳 <b>Yangi balans:</b> {format_price_uzs(new_bal)}",
        reply_markup=main_menu_kb(True, is_own=is_owner(message.from_user.id, config)),
    )
    try:
        await bot.send_message(
            chat_id=target_id,
            text=(
                f"{e_ok}\u00A0 <b>Hisobingiz Super Admin tomonidan to'ldirildi!</b>\n\n"
                f"➕ <b>Qo'shildi:</b> {format_price_uzs(amount)}\n"
                f"💳 <b>Joriy balans:</b> {format_price_uzs(new_bal)}"
            ),
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("ha_del:"))
async def delete_helper_admin(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin o'chira oladi!", show_alert=True)
        return

    target_id = int(callback.data.split(":")[1])
    removed = await db.remove_helper_admin(target_id)
    if not removed:
        await callback.answer("Admin topilmadi.", show_alert=True)
        return

    try:
        await bot.send_message(
            target_id,
            "ℹ️ Siz yordamchi adminlikdan olindingiz.",
            reply_markup=main_menu_kb(False),
        )
    except Exception:
        pass

    admins = await db.list_helper_admins()
    e_ok = tg_emoji("5971815857997750999", "✅")
    e_adm = tg_emoji("5972291697424473566", "👨‍💼")
    if callback.message:
        try:
            await callback.message.edit_text(
                f"{e_ok}\u00A0 Admin (<code>{target_id}</code>) ro'yxatdan olib tashlandi.\n\n"
                f"{e_adm}\u00A0 <b>Yordamchi adminlar:</b> {len(admins)} ta",
                reply_markup=helper_admins_list_kb(admins),
            )
        except TelegramBadRequest:
            pass
    await callback.answer("Adminlikdan olindi ✅")


@router.callback_query(F.data == "ha_add")
async def add_helper_admin_start(
    callback: CallbackQuery, state: FSMContext, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin qo'sha oladi!", show_alert=True)
        return

    await state.set_state(AdminStates.waiting_new_admin_id)
    e_add = tg_emoji("5974531823517050320", "➕")
    if callback.message:
        await callback.message.answer(
            f"{e_add}\u00A0 <b>Yangi yordamchi admin qo'shish:</b>\n\n"
            "Yangi adminning <b>Telegram ID</b> raqamini (<code>123456789</code>), "
            "<b>@username</b> ini (<code>@username</code>) yuboring\n"
            "yoki uning biror xabarini shu yerga <b>forward</b> qiling.\n\n"
            "<i>Eslatma: U odam botga kamida bir marta /start bosgan bo'lishi kerak.</i>",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_new_admin_id)
async def add_helper_admin_finish(
    message: Message, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    user = message.from_user
    if not user or not is_super_admin(user.id, config):
        return

    target_id: int | None = None
    if message.forward_from:
        target_id = message.forward_from.id
        await db.upsert_user(
            target_id, message.forward_from.username, message.forward_from.full_name
        )
    else:
        raw = (message.text or "").strip()
        if raw.isdigit():
            target_id = int(raw)
        elif raw.startswith("@") and len(raw) > 2:
            u_row = await db.get_user_by_username(raw)
            if u_row:
                target_id = int(u_row["user_id"])
            else:
                try:
                    chat = await bot.get_chat(raw)
                    if chat and chat.id:
                        target_id = int(chat.id)
                        await db.upsert_user(
                            target_id,
                            chat.username,
                            chat.full_name or raw,
                        )
                except Exception:
                    pass

    if not target_id:
        await message.answer(
            "Foydalanuvchi topilmadi. To'g'ri <b>Telegram ID</b>, <b>@username</b> yuboring (botga /start bosgan bo'lishi kerak) yoki xabarini forward qiling."
        )
        return

    if target_id in config.super_admin_ids:
        await state.clear()
        await message.answer(
            "Bu foydalanuvchi allaqachon Super Admin.",
            reply_markup=main_menu_kb(True, is_own=is_owner(user.id, config)),
        )
        return

    await state.update_data(new_helper_admin_id=target_id)
    await state.set_state(AdminStates.waiting_new_admin_group_name)
    await message.answer(
        "📢 <b>Bu admin qaysi bo'lim / kanal nomi ostida chiqsin?</b>\n\n"
        "Nomini qo'lda yozing (masalan: <code>ONIX adminlari</code> yoki <code>DIKTATOR SALE</code>):",
        reply_markup=cancel_kb(),
    )


@router.message(AdminStates.waiting_new_admin_group_name)
async def add_helper_admin_group_finish(
    message: Message, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    user = message.from_user
    if not user or not is_super_admin(user.id, config):
        return

    group_name = (message.text or "").strip()[:50]
    if len(group_name) < 2:
        await message.answer("Kamida 2 ta belgi yozing (masalan: <code>ONIX adminlari</code>).")
        return

    data = await state.get_data()
    target_id = int(data.get("new_helper_admin_id", 0))
    await state.clear()
    if not target_id:
        return

    gid = await db.get_or_create_admin_group(group_name)
    await db.add_helper_admin(target_id, added_by=user.id, group_id=gid)

    e_ok = tg_emoji("5971815857997750999", "✅")
    await message.answer(
        f"{e_ok}\u00A0 <b>Yangi yordamchi admin qo'shildi!</b>\n"
        f"• ID: <code>{target_id}</code>\n"
        f"• Bo'lim / Kanal: <b>{html.escape(group_name)}</b>",
        reply_markup=main_menu_kb(True, is_own=is_owner(user.id, config)),
    )
    try:
        e_party = tg_emoji("5972216342223264916", "🎉")
        e_shield = tg_emoji("5402372176017927517", "🛡")
        topup_on = await db.is_topup_enabled()
        await bot.send_message(
            target_id,
            f"{e_party}\u00A0 Siz <b>Yordamchi Admin</b> etib tayinlandingiz!\n"
            f"Endi menyudan <b>«{e_shield}\u00A0 Admin panel»</b> bo'limiga kirishingiz mumkin.",
            reply_markup=main_menu_kb(True, is_helper=True, topup_enabled=topup_on),
        )
    except Exception:
        pass


# ==================== SUPER ADMIN: STATISTIKA VA BAN ====================


@router.callback_query(F.data == "adm:stats")
async def show_stats(callback: CallbackQuery, db: Database, config: Config) -> None:
    user = callback.from_user
    if not user or not is_super_admin(user.id, config):
        await callback.answer("Faqat bosh admin ko'ra oladi!", show_alert=True)
        return

    st = await db.get_stats()
    acc = st["accounts"]
    deals = st["deals"]

    e_stat = tg_emoji("5404767187221131509", "📊")
    e_acc = tg_emoji("5434124787632877388", "📦")
    e_deal = tg_emoji("5974587847070457906", "🤝")
    e_money = tg_emoji("5409048419211682843", "💰")
    e_adm = tg_emoji("5972291697424473566", "👨‍💼")

    lines = [
        f"{e_stat}\u00A0 <b>Umumiy statistika:</b>\n",
        f"{e_acc}\u00A0 <b>Akkauntlar:</b> Sotuvda: {acc.get('approved', 0)} | "
        f"Kutilmoqda: {acc.get('pending', 0)} | Sotilgan: {acc.get('sold', 0)} | Rad: {acc.get('rejected', 0)}",
        f"{e_deal}\u00A0 <b>Bitimlar:</b> Ochiq: {deals.get('open', 0)} | "
        f"Jarayonda: {deals.get('in_progress', 0)} | Yopilgan: {deals.get('completed', 0)} | Bekor: {deals.get('cancelled', 0)}",
        f"{e_money}\u00A0 <b>Jami komissiya tushumi:</b> {format_price_uzs(st['total_revenue'])}\n",
        f"{e_adm}\u00A0 <b>Adminlar kesimida (yopilgan bitimlar):</b>",
    ]
    if not st["admin_stats"]:
        lines.append("• Hozircha yopilgan bitimlar yo'q.")
    else:
        for row in st["admin_stats"]:
            name = html.escape(row.get("full_name") or str(row["admin_id"]))
            lines.append(f"• {name}: <b>{row['closed_cnt']} ta</b> ({format_price_uzs(row['earned'])})")

    if callback.message:
        await callback.message.answer("\n".join(lines))
    await callback.answer()


@router.callback_query(F.data == "adm:my_sold")
async def my_sold_accounts(callback: CallbackQuery, db: Database, config: Config) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    sold = await db.list_admin_sold_accounts(user.id)
    if not sold:
        await callback.answer("Siz hali birorta ham akkaunt sotmagansiz.", show_alert=True)
        return

    e_ok = tg_emoji("5971815857997750999", "✅")
    lines = [
        f"{e_ok}\u00A0 <b>Siz sotgan akkauntlar</b> (jami: {len(sold)} ta):\n"
    ]
    for s in sold[:15]:
        closed = (s.get("closed_at") or "")[:16]
        owner = f" | {html.escape(s['owner_username'])}" if s.get("owner_username") else ""
        lines.append(
            f"• Bitim <b>#{s['deal_id']}</b> | Akk <b>#{s['account_id']}</b> — {format_price_uzs(s['price_usd'])} ({s['level']} LVL){owner} [{closed}]"
        )
    lines.append("\n<i>Batafsil e'lon va rasmlarni ko'rish uchun pastdan tanlang:</i>")

    if callback.message:
        await callback.message.answer(
            "\n".join(lines),
            reply_markup=admin_sold_accounts_kb(sold),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_sold_view:"))
async def view_my_sold_account(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    user = callback.from_user
    if not user or not await is_any_admin(user.id, config, db):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    account_id = int(callback.data.split(":")[1])
    acc = await db.get_account(account_id)
    if not acc or not acc["photos"]:
        await callback.answer("E'lon yoki rasmlar topilmadi.", show_alert=True)
        return

    caption = format_account_caption(acc, for_moderation=True)
    media = [
        InputMediaPhoto(
            media=fid,
            caption=caption if idx == 0 else None,
            parse_mode="HTML" if idx == 0 else None,
        )
        for idx, fid in enumerate(acc["photos"][:10])
    ]
    if callback.message:
        await callback.message.answer_media_group(media=media)
    await callback.answer()


@router.message(Command("ban"))
async def ban_user(message: Message, db: Database, config: Config) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Foydalanish: <code>/ban USER_ID</code>")
        return
    ok = await db.set_ban(int(parts[1]), True)
    e_ok = tg_emoji("5971815857997750999", "✅")
    await message.answer(
        f"{e_ok}\u00A0 Foydalanuvchi bloklandi." if ok else "Foydalanuvchi topilmadi."
    )


@router.message(Command("unban"))
async def unban_user(message: Message, db: Database, config: Config) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Foydalanish: <code>/unban USER_ID</code>")
        return
    ok = await db.set_ban(int(parts[1]), False)
    e_ok = tg_emoji("5971815857997750999", "✅")
    await message.answer(
        f"{e_ok}\u00A0 Blokdan chiqarildi." if ok else "Foydalanuvchi topilmadi."
    )


# ==================== SUPER ADMIN: MAJBURIY OBUNA KANALLARI ====================


@router.callback_query(F.data == "adm:channels")
async def manage_channels_menu(
    callback: CallbackQuery, state: FSMContext, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin boshqarishi mumkin!", show_alert=True)
        return
    await state.clear()
    channels = await db.list_channels()
    e_horn = tg_emoji("5972024421609643895", "📢")
    e_guide = tg_emoji("5434124787632877388", "📖")
    text = (
        f"{e_horn}\u00A0 <b>Majburiy obuna kanallari</b> (jami: {len(channels)} ta)\n\n"
        f"{e_guide}\u00A0 <b>Botni kanalga admin qilish qo'llanmasi:</b>\n"
        f"{num_tg_emoji(1)}\u00A0 Majburiy obuna qilmoqchi bo'lgan kanalingizga kiring → <b>Sozlamalar (Edit)</b> → <b>Administratorlar</b>.\n"
        f"{num_tg_emoji(2)}\u00A0 <b>Add Administrator</b> ni bosib, botni (<code>@ONIX_SALE_bot</code>) qidiring va tanlang.\n"
        f"{num_tg_emoji(3)}\u00A0 Saqlash (<b>Done / Save</b>) tugmasini bosing — bot obunani tekshira olishi uchun kanalda admin bo'lishi shart.\n"
        f"{num_tg_emoji(4)}\u00A0 Keyin pastdagi <b>«Qo'shish»</b> tugmasini bosib kanal silkasini yuboring."
    )
    kb = channels_manage_kb(channels)
    if callback.message:
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.answer(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("ch_del:"))
async def delete_channel_cb(callback: CallbackQuery, db: Database, config: Config) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    chat_id = int(callback.data.split(":")[1])
    await db.remove_channel(chat_id)
    channels = await db.list_channels()
    e_horn = tg_emoji("5972024421609643895", "📢")
    if callback.message:
        try:
            await callback.message.edit_text(
                f"{e_horn}\u00A0 <b>Majburiy obuna kanallari</b> (jami: {len(channels)} ta)",
                reply_markup=channels_manage_kb(channels),
            )
        except TelegramBadRequest:
            pass
    await callback.answer("Kanal o'chirildi ✅")


@router.callback_query(F.data == "ch_add")
async def add_channel_start(
    callback: CallbackQuery, state: FSMContext, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_channel_link)
    e_horn = tg_emoji("5972024421609643895", "📢")
    if callback.message:
        await callback.message.answer(
            f"{e_horn}\u00A0 <b>Yangi majburiy obuna kanali qo'shish:</b>\n\n"
            "Kanal silkasini yoki @username ini yuboring (masalan: <code>@kanalim</code> yoki <code>https://t.me/kanalim</code>).\n\n"
            "<i>Bot shu kanalga admin qilingan bo'lishi kerak!</i>",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_channel_link)
async def add_channel_preview(
    message: Message, state: FSMContext, bot: Bot, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    raw = (message.text or "").strip()
    username_or_link = raw
    if "t.me/" in raw:
        slug = raw.split("t.me/")[-1].strip().strip("/")
        if slug.startswith("+"):
            await message.answer(
                "Yopiq (+) silka o'rniga ommaviy kanal @username ini (masalan: <code>@kanalim</code>) yuboring."
            )
            return
        username_or_link = f"@{slug}"
    elif not raw.startswith("@") and not raw.lstrip("-").isdigit():
        username_or_link = f"@{raw}"

    try:
        chat = await bot.get_chat(username_or_link)
    except Exception:
        await message.answer(
            "❌ Kanal topilmadi. Qaytadan to'g'ri silka/@username yuboring."
        )
        return

    e_warn = tg_emoji("5974557361392590882", "⚠️")
    try:
        bot_member = await bot.get_chat_member(chat.id, bot.id)
        if bot_member.status not in ("administrator", "creator"):
            await message.answer(
                f"{e_warn}\u00A0 <b>Bot bu kanalda admin emas!</b>\n"
                "Avval botni kanalga <b>Admin</b> qilib qo'shing, aks holda obunani tekshira olmaydi."
            )
            return
    except Exception:
        await message.answer(
            f"{e_warn}\u00A0 <b>Bot bu kanalda admin emas!</b>\n"
            "Avval botni kanalga <b>Admin</b> qilib qo'shing va qaytadan urinib ko'ring."
        )
        return

    invite = (
        f"https://t.me/{chat.username}"
        if chat.username
        else (chat.invite_link or raw)
    )
    title = chat.title or username_or_link
    await state.update_data(
        pending_ch_id=chat.id,
        pending_ch_title=title,
        pending_ch_link=invite,
    )
    e_horn = tg_emoji("5972024421609643895", "📢")
    await message.answer(
        f"{e_horn}\u00A0 <b>Kanal topildi:</b>\n\n"
        f"• <b>Nomi:</b> {html.escape(title)}\n"
        f"• <b>ID:</b> <code>{chat.id}</code>\n"
        f"• <b>Silka:</b> {html.escape(invite)}\n\n"
        "Qo'shish uchun <b>«Tasdiqlash»</b> tugmasini bosing:",
        reply_markup=channel_confirm_kb(),
    )


@router.callback_query(F.data == "ch_add_confirm")
async def add_channel_confirm(
    callback: CallbackQuery, state: FSMContext, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    data = await state.get_data()
    ch_id = data.get("pending_ch_id")
    ch_title = data.get("pending_ch_title")
    ch_link = data.get("pending_ch_link")
    await state.clear()

    if not ch_id or not ch_title or not ch_link:
        await callback.answer("Ma'lumot topilmadi, qaytadan urinib ko'ring.", show_alert=True)
        return

    await db.add_channel(int(ch_id), str(ch_title), str(ch_link))
    channels = await db.list_channels()
    e_ok = tg_emoji("5404637341769839442", "✅")
    e_horn = tg_emoji("5972024421609643895", "📢")
    if callback.message:
        await callback.message.answer(
            f"{e_ok}\u00A0 <b>Kanal qo'shildi!</b>",
            reply_markup=main_menu_kb(True),
        )
        await callback.message.answer(
            f"{e_horn}\u00A0 <b>Majburiy obuna kanallari</b> (jami: {len(channels)} ta)",
            reply_markup=channels_manage_kb(channels),
        )
    await callback.answer()


# ==================== SUPER ADMIN: YANGILIK / XABAR YUBORISH ====================


@router.callback_query(F.data == "adm:broadcast")
async def broadcast_start(
    callback: CallbackQuery, state: FSMContext, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin yubora oladi!", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_broadcast_content)
    if callback.message:
        await callback.message.answer(
            "📢 <b>Yangilik / E'lon yuborish:</b>\n\n"
            "Barcha foydalanuvchilarga yubormoqchi bo'lgan xabaringizni tashlang:\n"
            "• Oddiy matn\n"
            "• Rasm + matn\n"
            "• Video + matn\n\n"
            "<i>(Premium emojilar va matn bezaklari ham saqlanadi.)</i>",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_broadcast_content)
async def broadcast_receive_content(
    message: Message, state: FSMContext, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    is_text = bool(
        message.text
        and not message.photo
        and not message.video
        and not message.document
        and not message.animation
    )
    sig = (
        f"{tg_emoji('5433780275421161370', '🛠')}\u00A0 <i>Texnik yordamchi</i>"
        if is_owner(message.from_user.id, config)
        else f"{tg_emoji('5972291697424473566', '👨‍💼')}\u00A0 <i>Admin</i>"
    )
    await state.update_data(
        bc_chat_id=message.chat.id,
        bc_message_id=message.message_id,
        bc_kind="text" if is_text else "media",
        bc_html=message.html_text or "",
        bc_sig=sig,
    )
    await state.set_state(AdminStates.waiting_broadcast_buttons)
    await message.answer(
        "🔗 <b>Xabar tagiga tugma qo'shasizmi?</b>\n\n"
        "Agar tugma qo'shmoqchi bo'lsangiz, har birini yangi qatordan quyidagi ko'rinishda yuboring:\n"
        "<code>Kanalimiz - https://t.me/kanalim</code>\n"
        "<code>Admin - https://t.me/admin</code>\n\n"
        "Yoki tugmasiz yuborish uchun pastdagi tugmani bosing 👇",
        reply_markup=broadcast_buttons_step_kb(),
    )


def _parse_url_buttons(
    raw: str, entities: list[Any] | None = None
) -> list[tuple[str, str, str | None]]:
    custom_emojis = [
        e
        for e in (entities or [])
        if getattr(e, "type", None) == "custom_emoji"
        and getattr(e, "custom_emoji_id", None)
    ]
    buttons: list[tuple[str, str, str | None]] = []
    pos_utf16 = 0
    for raw_line in raw.split("\n"):
        line_utf16_len = len(raw_line.encode("utf-16-le")) // 2
        line_start = pos_utf16
        pos_utf16 += line_utf16_len + 1

        line = raw_line.strip()
        if "-" not in line:
            continue

        lead_ws = len(raw_line) - len(raw_line.lstrip())
        lead_utf16 = len(raw_line[:lead_ws].encode("utf-16-le")) // 2

        label_part, url_part = line.split("-", 1)
        label = label_part.strip()
        url = url_part.strip()
        if not label or not (url.startswith("https://") or url.startswith("http://")):
            continue

        label_utf16_start = line_start + lead_utf16
        label_utf16_end = label_utf16_start + len(label_part.encode("utf-16-le")) // 2

        emoji_id: str | None = None
        for ent in custom_emojis:
            if (
                label_utf16_start <= ent.offset
                and (ent.offset + ent.length) <= label_utf16_end
            ):
                emoji_id = ent.custom_emoji_id
                rel_start = ent.offset - label_utf16_start
                rel_end = rel_start + ent.length
                u16 = label_part.encode("utf-16-le")
                stripped_part = (
                    (u16[: rel_start * 2] + u16[rel_end * 2 :])
                    .decode("utf-16-le")
                    .strip()
                )
                if stripped_part:
                    label = stripped_part
                break

        buttons.append((label[:40], url, emoji_id))
    return buttons


@router.callback_query(AdminStates.waiting_broadcast_buttons, F.data == "bc:skip_btns")
async def broadcast_skip_buttons(
    callback: CallbackQuery, state: FSMContext, bot: Bot, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        return
    await state.update_data(bc_buttons=[])
    await _show_broadcast_preview(callback.message, state, bot)
    await callback.answer()


@router.message(AdminStates.waiting_broadcast_buttons)
async def broadcast_receive_buttons(
    message: Message, state: FSMContext, bot: Bot, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    buttons = _parse_url_buttons(message.text or "", message.entities)
    if not buttons:
        await message.answer(
            "❌ Tugma formati noto'g'ri. Namuna:\n<code>Kanalimiz - https://t.me/kanalim</code>\n\n"
            "Yoki «Tugmasiz davom etish» ni bosing.",
            reply_markup=broadcast_buttons_step_kb(),
        )
        return
    await state.update_data(bc_buttons=buttons)
    await _show_broadcast_preview(message, state, bot)


async def _show_broadcast_preview(
    target_msg: Message | None, state: FSMContext, bot: Bot
) -> None:
    if not target_msg:
        return
    data = await state.get_data()
    src_chat = data.get("bc_chat_id")
    src_msg = data.get("bc_message_id")
    bc_kind = data.get("bc_kind", "media")
    bc_html = data.get("bc_html", "")
    bc_sig = data.get("bc_sig", "Admin")
    buttons = data.get("bc_buttons", [])
    if not src_chat or not src_msg:
        await target_msg.answer("Xabar topilmadi, qaytadan urinib ko'ring.")
        await state.clear()
        return

    markup = build_custom_url_kb(buttons)
    signed_html = (f"{bc_html}\n\n" if bc_html else "") + bc_sig
    await target_msg.answer("👀 <b>Ko'rinishi (Preview):</b>")
    if bc_kind == "text":
        await bot.send_message(
            chat_id=target_msg.chat.id,
            text=signed_html,
            parse_mode="HTML",
            reply_markup=markup,
        )
    else:
        await bot.copy_message(
            chat_id=target_msg.chat.id,
            from_chat_id=src_chat,
            message_id=src_msg,
            caption=signed_html,
            parse_mode="HTML",
            reply_markup=markup,
        )
    await target_msg.answer(
        "Shu xabarni barcha foydalanuvchilarga yuboramizmi?",
        reply_markup=broadcast_confirm_kb(),
    )


@router.callback_query(F.data == "bc:send")
async def broadcast_send_all(
    callback: CallbackQuery, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    data = await state.get_data()
    src_chat = data.get("bc_chat_id")
    src_msg = data.get("bc_message_id")
    bc_kind = data.get("bc_kind", "media")
    bc_html = data.get("bc_html", "")
    bc_sig = data.get("bc_sig", "Admin")
    buttons = data.get("bc_buttons", [])
    await state.clear()

    if not src_chat or not src_msg:
        await callback.answer("Xabar topilmadi.", show_alert=True)
        return

    user_ids = await db.list_all_user_ids()
    markup = build_custom_url_kb(buttons)
    signed_html = (f"{bc_html}\n\n" if bc_html else "") + bc_sig
    await callback.answer("Yuborish boshlandi...")

    if callback.message:
        await callback.message.edit_text(
            f"⏳ <b>{len(user_ids)} ta foydalanuvchiga yuborilmoqda...</b>"
        )

    sent = 0
    failed = 0
    for uid in user_ids:
        try:
            if bc_kind == "text":
                await bot.send_message(
                    chat_id=uid,
                    text=signed_html,
                    parse_mode="HTML",
                    reply_markup=markup,
                )
            else:
                await bot.copy_message(
                    chat_id=uid,
                    from_chat_id=src_chat,
                    message_id=src_msg,
                    caption=signed_html,
                    parse_mode="HTML",
                    reply_markup=markup,
                )
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)

    e_ok = tg_emoji("5971815857997750999", "✅")
    if callback.message:
        await callback.message.answer(
            f"{e_ok}\u00A0 <b>Xabar yuborish yakunlandi!</b>\n\n"
            f"• Yetib bordi: <b>{sent} ta</b>\n"
            f"• Yetib bormadi (botni bloklagan): <b>{failed} ta</b>",
            reply_markup=main_menu_kb(True),
        )


# ==================== OWNER ONLY: DATABASE BACKUP KALENDARI ====================


_CAL_DIGIT_IDS = {
    "0": ("5390989804013886505", "0️⃣"),
    "1": ("5388698417486635644", "1️⃣"),
    "2": ("5389082529296818078", "2️⃣"),
    "3": ("5391259820017852273", "3️⃣"),
    "4": ("5388592421988737192", "4️⃣"),
    "5": ("5388728619696660710", "5️⃣"),
    "6": ("5388569564172788588", "6️⃣"),
    "7": ("5388951747542655425", "7️⃣"),
    "8": ("5388997965685727221", "8️⃣"),
    "9": ("5388977684850156721", "9️⃣"),
}


def _premium_digits(num: int) -> str:
    return "".join(tg_emoji(*_CAL_DIGIT_IDS[ch]) for ch in str(num))


async def _render_backup_calendar(
    callback: CallbackQuery, year: int, month: int, config: Config
) -> None:
    dates = list_backup_dates(config.backup_dir)
    prefix = f"{year:04d}-{month:02d}-"
    month_days = sorted(int(d.split("-")[2]) for d in dates if d.startswith(prefix))
    e_date = tg_emoji("5974359633983186708", "📅")
    e_ok = tg_emoji("5388863653468449825", "✅")
    days_line = (
        "  ".join(f"{e_ok}\u00A0{_premium_digits(d)}" for d in month_days)
        if month_days
        else "<i>Bu oyda hali backup yo'q</i>"
    )
    text = (
        f"{e_date}\u00A0 <b>Database Backup Kalendari</b>\n\n"
        f"• Har soatda avtomatik kunlik <code>.db</code> backup olinadi.\n"
        f"• {e_ok}\u00A0 belgisi bor sanalarni bossangiz, o'sha kungi <code>.db</code> faylni yuklab olasiz.\n\n"
        f"<b>Ushbu oydagi backuplar:</b> {days_line}"
    )
    kb = backup_calendar_kb(year, month, dates)
    if callback.message:
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.answer(text, reply_markup=kb)


@router.callback_query(F.data == "bk:open")
async def open_backup_calendar(callback: CallbackQuery, config: Config) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Bu bo'lim faqat asosiy egasi uchun!", show_alert=True)
        return
    now = datetime.now()
    await _render_backup_calendar(callback, now.year, now.month, config)
    await callback.answer()


@router.callback_query(F.data.startswith("bk_cal:"))
async def switch_backup_month(callback: CallbackQuery, config: Config) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    _, y_str, m_str = callback.data.split(":")
    await _render_backup_calendar(callback, int(y_str), int(m_str), config)
    await callback.answer()


@router.callback_query(F.data.startswith("bk_now:"))
async def backup_now_cb(callback: CallbackQuery, config: Config) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    _, y_str, m_str = callback.data.split(":")
    file_path = await create_daily_backup(config.db_path, config.backup_dir)
    await _render_backup_calendar(callback, int(y_str), int(m_str), config)
    if callback.message and file_path.exists():
        size_kb = max(1, file_path.stat().st_size // 1024)
        date_str = file_path.stem
        e_box = tg_emoji("5434124787632877388", "📦")
        await callback.message.answer_document(
            document=FSInputFile(str(file_path), filename=f"pubg_market_{date_str}.db"),
            caption=f"{e_box}\u00A0 <b>Joriy backup:</b> <code>{date_str}</code> ({size_kb} KB)",
        )
    await callback.answer("Backup fayl yuborildi ✅")


@router.callback_query(F.data.startswith("bk_none:"))
async def backup_missing_cb(callback: CallbackQuery, config: Config) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    date_str = callback.data.split(":")[1]
    await callback.answer(f"{date_str} sanasi uchun backup mavjud emas.", show_alert=True)


@router.callback_query(F.data.startswith("bk_dl:"))
async def download_backup_cb(callback: CallbackQuery, config: Config) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    date_str = callback.data.split(":")[1]
    file_path = Path(config.backup_dir) / f"{date_str}.db"
    if not file_path.exists():
        await callback.answer("Fayl topilmadi.", show_alert=True)
        return

    size_kb = max(1, file_path.stat().st_size // 1024)
    e_box = tg_emoji("5434124787632877388", "📦")
    if callback.message:
        await callback.message.answer_document(
            document=FSInputFile(str(file_path), filename=f"pubg_market_{date_str}.db"),
            caption=f"{e_box}\u00A0 <b>Backup:</b> <code>{date_str}</code> ({size_kb} KB)",
        )
    await callback.answer("Yuborilmoqda...")


# ==================== OWNER ONLY: TEXNIK ISH REJIMI ====================


async def _render_maintenance_menu(
    target: CallbackQuery | Message, db: Database
) -> None:
    enabled, custom_text, _ = await db.get_maintenance_state()
    e_wrench = tg_emoji("5972220186218995202", "🛠")
    e_on = tg_emoji("5852565159016417673", "🟢")
    e_off = tg_emoji("5971958979192962630", "🔴")
    status_line = (
        f"{e_on}\u00A0 <b>Holati: YOQILGAN</b> (barcha foydalanuvchi va adminlar uchun yopiq)"
        if enabled
        else f"{e_off}\u00A0 <b>Holati: O'CHIRILGAN</b> (bot normal ishlayapti)"
    )
    shown_text = html.escape(custom_text or DEFAULT_MAINTENANCE_TEXT)
    msg_text = (
        f"{e_wrench}\u00A0 <b>Texnik ish rejimi</b>\n\n"
        f"{status_line}\n\n"
        f"📝 <b>Joriy xabar matni:</b>\n{shown_text}"
    )
    kb = maintenance_menu_kb(enabled)
    if isinstance(target, CallbackQuery) and target.message:
        try:
            await target.message.edit_text(msg_text, reply_markup=kb)
        except TelegramBadRequest:
            await target.message.answer(msg_text, reply_markup=kb)
    elif isinstance(target, Message):
        await target.answer(msg_text, reply_markup=kb)


@router.callback_query(F.data == "mnt:open")
async def open_maintenance_menu(
    callback: CallbackQuery, state: FSMContext, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Faqat Owner Admin boshqarishi mumkin!", show_alert=True)
        return
    await state.clear()
    await _render_maintenance_menu(callback, db)
    await callback.answer()


@router.callback_query(F.data == "mnt:on")
async def maintenance_turn_on_choose(
    callback: CallbackQuery, config: Config
) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    e_wrench = tg_emoji("5972220186218995202", "🛠")
    if callback.message:
        try:
            await callback.message.edit_text(
                f"{e_wrench}\u00A0 <b>Texnik ish rejimini yoqish</b>\n\n"
                "Foydalanuvchilarga rasm bilan birga qaysi matn yuborilsin?",
                reply_markup=maintenance_text_choice_kb(),
            )
        except TelegramBadRequest:
            pass
    await callback.answer()


async def _broadcast_maintenance_notice(
    bot: Bot, db: Database, config: Config, caption: str
) -> None:
    _, _, photo_fid = await db.get_maintenance_state()
    user_ids = set(await db.list_all_user_ids()) | set(
        await db.get_all_admin_ids(config.super_admin_ids)
    )
    user_ids.discard(config.owner_id)

    for uid in user_ids:
        try:
            photo_arg: str | FSInputFile = (
                photo_fid if photo_fid else FSInputFile(str(MAINTENANCE_IMAGE_PATH))
            )
            sent = await bot.send_photo(
                chat_id=uid,
                photo=photo_arg,
                caption=caption,
                reply_markup=ReplyKeyboardRemove(),
            )
            if not photo_fid and sent.photo:
                photo_fid = sent.photo[-1].file_id
                await db.set_setting("maintenance_photo_file_id", photo_fid)
        except Exception:
            try:
                await bot.send_message(
                    chat_id=uid,
                    text=caption,
                    reply_markup=ReplyKeyboardRemove(),
                )
            except Exception:
                pass
        await asyncio.sleep(0.05)


@router.callback_query(F.data == "mnt:use_default")
async def maintenance_activate_default(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    await db.set_maintenance_state(enabled=True, text=DEFAULT_MAINTENANCE_TEXT)
    asyncio.create_task(
        _broadcast_maintenance_notice(bot, db, config, DEFAULT_MAINTENANCE_TEXT)
    )
    await _render_maintenance_menu(callback, db)
    await callback.answer("Texnik ish rejimi yoqildi ✅")


@router.callback_query(F.data == "mnt:custom_text")
async def maintenance_ask_custom_text(
    callback: CallbackQuery, state: FSMContext, config: Config
) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_maintenance_text)
    if callback.message:
        await callback.message.answer(
            "✍️ <b>Texnik ish xabarini yozing</b> (rasm avtomatik qo'yiladi):",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_maintenance_text)
async def maintenance_activate_custom(
    message: Message, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    if not message.from_user or not is_owner(message.from_user.id, config):
        return
    custom = (message.text or "").strip()
    if len(custom) < 3:
        await message.answer("Iltimos, xabar matnini yozing.")
        return
    await state.clear()
    text_val = custom[:1000]
    await db.set_maintenance_state(enabled=True, text=text_val)
    asyncio.create_task(_broadcast_maintenance_notice(bot, db, config, text_val))
    e_ok = tg_emoji("5404637341769839442", "✅")
    await message.answer(
        f"{e_ok}\u00A0 <b>Texnik ish rejimi yoqildi va barchaga xabar yuborildi!</b>",
        reply_markup=main_menu_kb(True, is_own=True),
    )
    await _render_maintenance_menu(message, db)


async def _broadcast_maintenance_finished(
    bot: Bot, db: Database, config: Config
) -> None:
    all_admin_ids = set(await db.get_all_admin_ids(config.super_admin_ids))
    user_ids = set(await db.list_all_user_ids()) | all_admin_ids
    user_ids.discard(config.owner_id)

    e_done = tg_emoji("5971815857997750999", "✅")
    text = f"{e_done}\u00A0 <b>Texnik ish yakunlandi, endi bemalol botdan foydalanishingiz mumkin!</b>"

    topup_on = await db.is_topup_enabled()
    for uid in user_ids:
        try:
            adm = uid in all_admin_ids
            helper = adm and not is_super_admin(uid, config)
            await bot.send_message(
                chat_id=uid,
                text=text,
                reply_markup=main_menu_kb(adm, is_helper=helper, topup_enabled=topup_on),
            )
        except Exception:
            pass
        await asyncio.sleep(0.05)


@router.callback_query(F.data == "mnt:off")
async def maintenance_turn_off(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    await db.set_maintenance_state(enabled=False)
    asyncio.create_task(_broadcast_maintenance_finished(bot, db, config))
    await _render_maintenance_menu(callback, db)
    await callback.answer("Texnik ish rejimi o'chirildi ✅")


# ==================== OWNER ONLY: FAOL E'LONLAR & ZAKAZLAR RO'YXATI ====================


@router.callback_query(F.data.startswith("own_acc:"))
async def owner_list_accounts(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Faqat asosiy egasi ko'ra oladi!", show_alert=True)
        return

    _, status, page_str = callback.data.split(":")
    page = max(0, int(page_str))
    per_page = 10
    rows, total = await db.list_accounts_by_status(
        status, offset=page * per_page, limit=per_page
    )
    total_pages = max(1, (total + per_page - 1) // per_page)

    e_title = tg_emoji("5465645565503123133", "🎮")
    lines = [f"{e_title}\u00A0 <b>Botdagi faol e'lonlar ({total} ta):</b>\n"]
    if not rows:
        lines.append("<i>Hozircha faol e'lonlar yo'q.</i>")
    else:
        for r in rows:
            seller = (
                f"@{html.escape(r['seller_username'])}"
                if r.get("seller_username")
                else f"ID {r['seller_id']}"
            )
            owner_u = (
                f" | Ega: {html.escape(r['owner_username'])}"
                if r.get("owner_username")
                else ""
            )
            lines.append(
                f"• <b>#{r['id']}</b> — {format_price_uzs(r['price_usd'])} | {r['level']} LVL | Sotuvchi: {seller}{owner_u}"
            )

    text = "\n".join(lines)
    kb = owner_list_nav_kb(f"own_acc:{status}", page, total_pages)
    if callback.message:
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.answer(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("own_deal:"))
async def owner_list_deals(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Faqat asosiy egasi ko'ra oladi!", show_alert=True)
        return

    _, kind, page_str = callback.data.split(":")
    page = max(0, int(page_str))
    per_page = 10

    if kind == "completed":
        statuses: tuple[str, ...] = ("completed",)
        title = "✅ <b>Yakunlangan zakazlar</b>"
    else:
        statuses = ("cancelled", "open", "in_progress")
        title = "❌ <b>Rad etilgan va yakunlanmagan zakazlar</b>"

    rows, total = await db.list_deals_by_statuses(
        statuses, offset=page * per_page, limit=per_page
    )
    total_pages = max(1, (total + per_page - 1) // per_page)

    status_labels = {
        "completed": "Yakunlangan",
        "cancelled": "Rad etilgan",
        "open": "Kutilmoqda",
        "in_progress": "Jarayonda",
    }

    lines = [f"{title} ({total} ta):\n"]
    if not rows:
        lines.append("<i>Hozircha bu ro'yxat bo'sh.</i>")
    else:
        for r in rows:
            st = status_labels.get(r["status"], r["status"])
            buyer = (
                f"@{html.escape(r['buyer_username'])}"
                if r.get("buyer_username")
                else f"ID {r['buyer_id']}"
            )
            seller = (
                f"@{html.escape(r['seller_username'])}"
                if r.get("seller_username")
                else f"ID {r['seller_id']}"
            )
            adm = (
                f"@{html.escape(r['admin_username'])}"
                if r.get("admin_username")
                else (f"ID {r['admin_id']}" if r.get("admin_id") else "biriktirilmagan")
            )
            price = format_price_uzs(r.get("price_usd"))
            lines.append(
                f"• <b>Bitim #{r['id']}</b> [{st}] — Akk #{r['account_id']} ({price})\n"
                f"  👤 Xaridor: {buyer} | Sotuvchi: {seller} | Admin: {adm}"
            )

    text = "\n".join(lines)
    kb = owner_list_nav_kb(f"own_deal:{kind}", page, total_pages)
    if callback.message:
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.answer(text, reply_markup=kb)
    await callback.answer()


# ==================== OWNER ONLY: E'LON TASDIQLASH REJIMI ====================


async def _render_approval_mode_menu(
    callback: CallbackQuery, db: Database
) -> None:
    mode = await db.get_approval_mode()
    e_auto = tg_emoji("5972216342223264916", "⚡")
    e_manual = tg_emoji("5983114499614315995", "🛡")
    mode_label = (
        f"{e_auto}\u00A0 <b>Avtomatik tasdiqlash</b> (e'lonlar to'g'ridan-to'g'ri chiqadi)"
        if mode == "auto"
        else f"{e_manual}\u00A0 <b>Qo'lda tasdiqlash</b> (Super Admin va Yordamchi adminlar tasdiqlaydi)"
    )
    text = (
        f"{e_manual}\u00A0 <b>E'lon tasdiqlash rejimi</b>\n\n"
        f"Hozirgi holat: {mode_label}\n\n"
        "Kerakli rejimni tanlang:"
    )
    kb = approval_mode_kb(mode)
    if callback.message:
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.answer(text, reply_markup=kb)


@router.callback_query(F.data == "app_mode:open")
async def open_approval_mode(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin o'zgartira oladi!", show_alert=True)
        return
    await _render_approval_mode_menu(callback, db)
    await callback.answer()


@router.callback_query(F.data.startswith("app_mode:set:"))
async def set_approval_mode_cb(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin o'zgartira oladi!", show_alert=True)
        return
    new_mode = callback.data.split(":")[2]
    await db.set_approval_mode(new_mode)
    await _render_approval_mode_menu(callback, db)
    await callback.answer(
        "Avtomatik tasdiqlash yoqildi ✅"
        if new_mode == "auto"
        else "Qo'lda tasdiqlash yoqildi ✅"
    )


@router.callback_query(F.data == "own:server")
async def owner_server_status(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_owner(callback.from_user.id, config):
        await callback.answer("Faqat asosiy egasi ko'ra oladi!", show_alert=True)
        return

    import os
    import shutil

    total_disk, used_disk, free_disk = shutil.disk_usage("/")
    disk_pct = round(used_disk * 100 / total_disk, 1) if total_disk else 0

    ram_line = "Ma'lumot yo'q"
    try:
        meminfo: dict[str, int] = {}
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2:
                    meminfo[parts[0].rstrip(":")] = int(parts[1])
        mem_total = meminfo.get("MemTotal", 0) // 1024
        mem_avail = meminfo.get("MemAvailable", 0) // 1024
        mem_used = max(0, mem_total - mem_avail)
        ram_line = f"{mem_used} MB / {mem_total} MB (Bo'sh: {mem_avail} MB)"
    except Exception:
        pass

    try:
        load1 = os.getloadavg()[0]
        cpu_line = f"{os.cpu_count() or 1} yadro (Yuklama: {load1:.2f})"
    except Exception:
        cpu_line = f"{os.cpu_count() or 1} yadro"

    db_file = Path(config.db_path)
    db_kb = round(db_file.stat().st_size / 1024, 1) if db_file.exists() else 0
    backup_cnt = len(list_backup_dates(config.backup_dir))
    users_cnt = await db.count_users()
    _, active_cnt = await db.list_accounts_by_status("approved", offset=0, limit=1)
    _, pending_cnt = await db.list_accounts_by_status("pending", offset=0, limit=1)

    text = (
        "🖥 <b>Server va Bot holati</b>\n\n"
        f"• <b>CPU:</b> {cpu_line}\n"
        f"• <b>RAM:</b> {ram_line}\n"
        f"• <b>Disk (SSD):</b> {used_disk // (1024**3)} GB / {total_disk // (1024**3)} GB "
        f"({disk_pct}% band, bo'sh: {free_disk // (1024**3)} GB)\n\n"
        f"🗄 <b>Database:</b> {db_kb} KB | <b>Backuplar:</b> {backup_cnt} kun\n"
        f"👥 <b>Foydalanuvchilar:</b> {users_cnt} ta\n"
        f"🎮 <b>Faol e'lonlar:</b> {active_cnt} ta | ⏳ <b>Kutilmoqda:</b> {pending_cnt} ta"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Yangilash",
                    callback_data="own:server",
                    style="primary",
                    icon_custom_emoji_id="5404767187221131509",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Admin panel",
                    callback_data="adm:home",
                    style="primary",
                    icon_custom_emoji_id="5433866226306692071",
                )
            ],
        ]
    )
    if callback.message:
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.answer(text, reply_markup=kb)
    await callback.answer("Yangilandi ✅")


@router.callback_query(F.data.startswith("adm_appr:"))
async def list_manually_approved(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin ko'ra oladi!", show_alert=True)
        return

    page = max(0, int(callback.data.split(":")[1]))
    per_page = 10
    rows, total = await db.list_manually_approved_accounts(
        offset=page * per_page, limit=per_page
    )
    total_pages = max(1, (total + per_page - 1) // per_page)

    e_ok = tg_emoji("5404637341769839442", "✅")
    lines = [f"{e_ok}\u00A0 <b>Qo'lda tasdiqlangan e'lonlar ({total} ta):</b>\n"]
    if not rows:
        lines.append("<i>Hozircha qo'lda tasdiqlangan faol e'lonlar yo'q.</i>")
    else:
        for r in rows:
            adm_u = (
                f"@{html.escape(r['admin_username'])}"
                if r.get("admin_username")
                else (
                    html.escape(r.get("admin_name") or "")
                    or f"ID {r.get('moderated_by')}"
                )
            )
            m_time = r.get("moderated_at") or "noma'lum"
            lines.append(
                f"• <b>#{r['id']}</b> ({format_price_uzs(r['price_usd'])} | {r['level']} LVL) — "
                f"Admin: {adm_u} | 🕒 <code>{m_time}</code>"
            )

    text = "\n".join(lines)
    kb = approved_accounts_list_kb(rows, page, total_pages)
    if callback.message:
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.answer(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("adm_appr_v:"))
async def view_manually_approved_account(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin ko'ra oladi!", show_alert=True)
        return

    _, acc_id_str, page_str = callback.data.split(":")
    acc = await db.get_account(int(acc_id_str))
    if not acc:
        await callback.answer("E'lon topilmadi (sotilgan yoki o'chirilgan).", show_alert=True)
        return

    adm_row = await db.get_user(acc["moderated_by"]) if acc.get("moderated_by") else None
    adm_link = (
        format_user_link(acc["moderated_by"], adm_row)
        if acc.get("moderated_by")
        else "noma'lum"
    )
    m_time = acc.get("moderated_at") or "noma'lum"
    e_ok = tg_emoji("5404637341769839442", "✅")
    header_info = (
        f"{e_ok}\u00A0 <b>Tasdiqlagan admin:</b> {adm_link}\n"
        f"🕒 <b>Tasdiqlangan vaqt:</b> <code>{m_time}</code>\n\n"
    )
    caption = header_info + format_account_caption(acc, for_moderation=False)
    back_kb = approved_account_back_kb(int(page_str))
    await callback.answer()

    if callback.message:
        chat_id = callback.message.chat.id
        photos = acc.get("photos", [])[:10]
        if len(photos) == 1 and len(caption) <= 1024:
            await bot.send_photo(
                chat_id=chat_id,
                photo=photos[0],
                caption=caption,
                parse_mode="HTML",
                reply_markup=back_kb,
            )
        else:
            if len(photos) == 1:
                await bot.send_photo(chat_id=chat_id, photo=photos[0])
            elif len(photos) >= 2:
                media = [InputMediaPhoto(media=fid) for fid in photos]
                await bot.send_media_group(chat_id=chat_id, media=media)
            await bot.send_message(
                chat_id=chat_id,
                text=caption,
                parse_mode="HTML",
                reply_markup=back_kb,
            )


# ==================== YORDAMCHI ADMIN: ZAKAZLAR & HISOB TO'LDIRISH ====================


@router.message(F.text == "Zakazlar")
async def helper_zakazlar_menu(
    message: Message, db: Database, config: Config
) -> None:
    user = message.from_user
    if not user or not await is_any_admin(user.id, config, db):
        return

    sell_reqs = await db.list_admin_sell_requests(user.id)
    deals = await db.list_admin_active_deals(user.id)

    if not sell_reqs and not deals:
        await message.answer("📭 Hozircha sizga kelgan zakazlar va sotuv so'rovlari yo'q.")
        return

    e_new = tg_emoji("5433780275421161370", "📩")
    e_user = tg_emoji("5972291697424473566", "👤")
    for req in sell_reqs:
        uname = (
            f"@{html.escape(req['username'])}"
            if req.get("username")
            else format_user_link(req["user_id"], req)
        )
        await message.answer(
            f"{e_new}\u00A0 <b>Sotuv so'rovi #{req['id']}</b>\n\n"
            f"{e_user}\u00A0 <b>Foydalanuvchi:</b> {uname}\n"
            f"🕒 <b>Vaqt:</b> <code>{req['created_at']}</code>\n\n"
            f"💬 <b>Xabar:</b>\n{html.escape(req['message_text'])}",
            reply_markup=helper_zakaz_contact_kb(
                req["user_id"], req.get("username"), req["id"]
            ),
        )

    if deals:
        e_deal = tg_emoji("5983591923883972553", "💼")
        for d in deals:
            await message.answer(
                f"{e_deal}\u00A0 <b>Faol bitim #{d['id']}</b> — "
                f"Akk #{d['account_id']} ({format_price_uzs(d['price_usd'])} | {d['level']} LVL)",
                reply_markup=deal_manage_kb(d["id"]),
            )


@router.callback_query(F.data.startswith("sr_close:"))
async def close_sell_request_cb(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not await is_any_admin(callback.from_user.id, config, db):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    req_id = int(callback.data.split(":")[1])
    await db.close_sell_request(req_id, callback.from_user.id)
    if callback.message:
        try:
            await callback.message.delete()
        except TelegramBadRequest:
            pass
    await callback.answer("So'rov yopildi ✅")


@router.message(F.text == "Hisob to'ldirish")
async def helper_topup_start(
    message: Message, db: Database, config: Config
) -> None:
    user = message.from_user
    if not user or not await is_helper_only(user.id, config, db):
        return
    if not await db.is_topup_enabled():
        await message.answer("⚠️ Hisob to'ldirish funksiyasi hozircha o'chirilgan.")
        return

    bal = await db.get_helper_balance(user.id)
    fee = await db.get_listing_fee_uzs()

    # Super Admin shaxsiy chatiga havola tayyorlash
    super_ids = [sid for sid in config.super_admin_ids if sid != config.owner_id] or [config.owner_id]
    super_url = f"tg://user?id={super_ids[0]}"
    for sid in super_ids:
        u_row = await db.get_user(sid)
        if u_row and u_row.get("username"):
            super_url = f"https://t.me/{u_row['username']}"
            break

    e_usd = tg_emoji("5409048419211682843", "💳")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Super Adminga yozish",
                    url=super_url,
                    style="success",
                    icon_custom_emoji_id="5402612462258268459",
                )
            ]
        ]
    )
    await message.answer(
        f"{e_usd}\u00A0 <b>Hisob to'ldirish</b>\n\n"
        f"• Joriy balansingiz: <b>{format_price_uzs(bal)}</b>\n"
        f"• 1 ta e'lon joylash narxi: <b>{format_price_uzs(fee)}</b>\n\n"
        "Hisobingizni to'ldirish uchun Super Adminga murojaat qiling:",
        reply_markup=kb,
    )


# ==================== SUPER ADMIN: TO'LOV SOZLAMALARI ====================


async def _render_payment_settings(
    target: CallbackQuery | Message, db: Database
) -> None:
    fee = await db.get_listing_fee_uzs()
    topup_on = await db.is_topup_enabled()
    e_usd = tg_emoji("5409048419211682843", "💳")
    text = (
        f"{e_usd}\u00A0 <b>To'lov va balans sozlamalari</b>\n\n"
        f"• <b>E'lon joylash narxi (adminlar uchun):</b> {format_price_uzs(fee)}\n"
        f"• <b>Hisob to'ldirish tugmasi:</b> {'✅ Yoqilgan' if topup_on else '❌ O‘chirilgan'}\n\n"
        "<i>Yordamchi adminlar hisobini «Yordamchi adminlar» bo'limidan qo'lda to'ldirishingiz mumkin.</i>"
    )
    kb = payment_settings_kb(topup_on)
    if isinstance(target, CallbackQuery) and target.message:
        try:
            await target.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await target.message.answer(text, reply_markup=kb)
    elif isinstance(target, Message):
        await target.answer(text, reply_markup=kb)


@router.callback_query(F.data == "pay_cfg:open")
async def open_payment_settings(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Faqat Super Admin ko'ra oladi!", show_alert=True)
        return
    await _render_payment_settings(callback, db)
    await callback.answer()


@router.callback_query(F.data.startswith("pay_cfg:toggle:"))
async def toggle_topup_setting(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    enabled = callback.data.split(":")[2] == "1"
    await db.set_topup_enabled(enabled)
    await _render_payment_settings(callback, db)
    await callback.answer(
        "Hisob to'ldirish yoqildi ✅" if enabled else "Hisob to'ldirish o'chirildi ❌"
    )
    helpers = await db.list_active_helper_admins()
    menu = main_menu_kb(True, is_helper=True, topup_enabled=enabled)
    for h in helpers:
        try:
            await bot.send_message(
                chat_id=h["user_id"],
                text=(
                    "💳 Hisob to'ldirish tugmasi yoqildi."
                    if enabled
                    else "⚠️ Hisob to'ldirish tugmasi vaqtincha o'chirildi."
                ),
                reply_markup=menu,
            )
        except Exception:
            pass


@router.callback_query(F.data == "pay_cfg:fee")
async def change_listing_fee_start(
    callback: CallbackQuery, state: FSMContext, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_listing_fee)
    if callback.message:
        await callback.message.answer(
            "💵 <b>Yordamchi adminlar uchun e'lon joylash narxini UZS da kiriting</b> (masalan: <code>2000</code>, bepul uchun <code>0</code>):",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_listing_fee)
async def change_listing_fee_finish(
    message: Message, state: FSMContext, db: Database, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    raw = re.sub(r"[^\d]", "", message.text or "")
    if not raw.isdigit() or int(raw) > 10_000_000:
        await message.answer("To'g'ri summa kiriting (masalan: <code>2000</code>).")
        return
    await state.clear()
    await db.set_listing_fee_uzs(int(raw))
    await message.answer(
        f"✅ E'lon joylash narxi <b>{format_price_uzs(int(raw))}</b> ga o'zgartirildi!",
        reply_markup=main_menu_kb(True, is_own=is_owner(message.from_user.id, config)),
    )
    await _render_payment_settings(message, db)


# ==================== SUPER ADMIN: KANAL / GURUHLAR BOSHQARUVI ====================


async def _render_admin_groups_list(
    target: CallbackQuery | Message, db: Database
) -> None:
    groups = await db.list_admin_groups()
    def_name = await db.get_default_admin_group_name()
    text = (
        f"📢 <b>Admin guruhlari / kanallari ({len(groups)} ta)</b>\n\n"
        f"• <b>Standart bo'lim nomi:</b> <code>{html.escape(def_name)}</code>\n\n"
        "Bu yerdan DIKTATOR SALE, JAST ME kabi guruhlarni qo'shishingiz, "
        "nomini tahrirlashingiz yoki o'chirishingiz mumkin:"
    )
    kb = admin_groups_list_kb(groups)
    if isinstance(target, CallbackQuery) and target.message:
        try:
            await target.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            await target.message.answer(text, reply_markup=kb)
    elif isinstance(target, Message):
        await target.answer(text, reply_markup=kb)


@router.callback_query(F.data == "ag:list")
async def admin_groups_list_cb(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    await _render_admin_groups_list(callback, db)
    await callback.answer()


@router.callback_query(F.data == "ag:def_name")
async def admin_default_group_name_start(
    callback: CallbackQuery, state: FSMContext, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    cur_name = await db.get_default_admin_group_name()
    await state.set_state(AdminStates.waiting_default_group_name)
    if callback.message:
        await callback.message.answer(
            f"✏️ <b>Hozirgi standart bo'lim nomi:</b> <code>{html.escape(cur_name)}</code>\n\n"
            "Yangi nomini yozing (masalan: <code>ONIX SALE</code>):",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_default_group_name)
async def admin_default_group_name_finish(
    message: Message, state: FSMContext, db: Database, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    new_name = (message.text or "").strip()[:50]
    if len(new_name) < 2:
        await message.answer("Kamida 2 ta belgi yozing.")
        return
    await state.clear()
    await db.set_default_admin_group_name(new_name)
    await message.answer(
        f"✅ Standart bo'lim nomi <b>{html.escape(new_name)}</b> ga o'zgartirildi!",
        reply_markup=main_menu_kb(True, is_own=is_owner(message.from_user.id, config)),
    )
    await _render_admin_groups_list(message, db)


@router.callback_query(F.data == "ag:add")
async def admin_group_add_start(
    callback: CallbackQuery, state: FSMContext, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_group_name)
    if callback.message:
        await callback.message.answer(
            "📢 <b>Yangi guruh / kanal nomini yozing</b> (masalan: <code>DIKTATOR SALE</code>):",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AdminStates.waiting_group_name)
async def admin_group_add_finish(
    message: Message, state: FSMContext, db: Database, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    name = (message.text or "").strip()[:50]
    if len(name) < 2:
        await message.answer("Kamida 2 ta belgi yozing.")
        return
    await state.clear()
    try:
        await db.create_admin_group(name)
        await message.answer(
            f"✅ Guruh qo'shildi: <b>{html.escape(name)}</b>",
            reply_markup=main_menu_kb(True, is_own=is_owner(message.from_user.id, config)),
        )
    except Exception:
        await message.answer(
            "⚠️ Bunday nomli guruh allaqachon mavjud.",
            reply_markup=main_menu_kb(True, is_own=is_owner(message.from_user.id, config)),
        )
    await _render_admin_groups_list(message, db)


@router.callback_query(F.data.startswith("ag:view:"))
async def admin_group_view_cb(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    gid = int(callback.data.split(":")[2])
    groups = await db.list_admin_groups()
    grp = next((g for g in groups if g["id"] == gid), None)
    if not grp:
        await callback.answer("Guruh topilmadi.", show_alert=True)
        return
    admins = [a for a in await db.list_helper_admins() if a.get("group_id") == gid]
    adm_lines = [
        f"• @{html.escape(a['username'])}" if a.get("username") else f"• ID {a['user_id']}"
        for a in admins
    ]
    text = (
        f"📢 <b>Guruh:</b> {html.escape(grp['name'])}\n"
        f"👥 <b>Adminlar ({len(admins)} ta):</b>\n"
        + ("\n".join(adm_lines) if adm_lines else "<i>Hali admin biriktirilmagan</i>")
    )
    if callback.message:
        try:
            await callback.message.edit_text(text, reply_markup=admin_group_detail_kb(gid))
        except TelegramBadRequest:
            await callback.message.answer(text, reply_markup=admin_group_detail_kb(gid))
    await callback.answer()


@router.callback_query(F.data.startswith("ag:rename:"))
async def admin_group_rename_start(
    callback: CallbackQuery, state: FSMContext, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    gid = int(callback.data.split(":")[2])
    await state.set_state(AdminStates.waiting_group_rename)
    await state.update_data(rename_group_id=gid)
    if callback.message:
        await callback.message.answer("✏️ <b>Yangi nomini yozing:</b>", reply_markup=cancel_kb())
    await callback.answer()


@router.message(AdminStates.waiting_group_rename)
async def admin_group_rename_finish(
    message: Message, state: FSMContext, db: Database, config: Config
) -> None:
    if not message.from_user or not is_super_admin(message.from_user.id, config):
        return
    new_name = (message.text or "").strip()[:50]
    if len(new_name) < 2:
        await message.answer("Kamida 2 ta belgi yozing.")
        return
    data = await state.get_data()
    gid = int(data.get("rename_group_id", 0))
    await state.clear()
    try:
        await db.rename_admin_group(gid, new_name)
        await message.answer(
            f"✅ Guruh nomi <b>{html.escape(new_name)}</b> ga o'zgartirildi!",
            reply_markup=main_menu_kb(True, is_own=is_owner(message.from_user.id, config)),
        )
    except Exception:
        await message.answer(
            "⚠️ Bunday nomli guruh allaqachon mavjud.",
            reply_markup=main_menu_kb(True, is_own=is_owner(message.from_user.id, config)),
        )
    await _render_admin_groups_list(message, db)


@router.callback_query(F.data.startswith("ag:del:"))
async def admin_group_delete_cb(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    gid = int(callback.data.split(":")[2])
    await db.delete_admin_group(gid)
    await _render_admin_groups_list(callback, db)
    await callback.answer("Guruh o'chirildi ✅")


@router.callback_query(F.data.startswith("ha_grp:"))
async def helper_assign_group_menu(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    target_id = int(callback.data.split(":")[1])
    groups = await db.list_admin_groups()
    def_name = await db.get_default_admin_group_name()
    if callback.message:
        try:
            await callback.message.edit_text(
                f"📢 <b>Admin (<code>{target_id}</code>) uchun guruh / kanalni tanlang:</b>",
                reply_markup=assign_admin_group_kb(target_id, groups, def_name),
            )
        except TelegramBadRequest:
            await callback.message.answer(
                f"📢 <b>Admin (<code>{target_id}</code>) uchun guruh / kanalni tanlang:</b>",
                reply_markup=assign_admin_group_kb(target_id, groups, def_name),
            )
    await callback.answer()


@router.callback_query(F.data.startswith("ha_setgrp:"))
async def helper_assign_group_save(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    if not callback.from_user or not is_super_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return
    _, uid_str, gid_str = callback.data.split(":")
    target_id = int(uid_str)
    gid = int(gid_str)
    await db.set_helper_admin_group(target_id, gid if gid > 0 else None)
    await callback.answer("Guruh saqlandi ✅")
    adm = await db.get_helper_admin_details(target_id)
    if adm and callback.message:
        uname = f"@{html.escape(adm['username'])}" if adm.get("username") else "yo'q"
        is_banned = bool(adm.get("is_banned"))
        status_str = "⛔ Bloklangan" if is_banned else "✅ Faol"
        grp_str = html.escape(adm.get("group_name") or "Biriktirilmagan")
        text = (
            f"👨‍💼 <b>Yordamchi admin ma'lumotlari</b>\n\n"
            f"🆔 <b>ID:</b> <code>{adm['user_id']}</code>\n"
            f"👤 <b>Ism:</b> {format_user_link(adm['user_id'], adm)}\n"
            f"🔗 <b>Username:</b> {uname}\n"
            f"📢 <b>Kanal / Guruh:</b> {grp_str}\n"
            f"🔒 <b>Holati:</b> {status_str}\n"
            f"📅 <b>Tayinlangan sana:</b> {adm['created_at']}\n"
            f"⏳ <b>Jarayondagi bitimlari:</b> {adm['active_cnt']} ta\n"
            f"✅ <b>Yopgan bitimlari:</b> {adm['closed_cnt']} ta\n"
            f"💵 <b>Jami keltirgan komissiya:</b> {format_price_uzs(adm['earned'])}"
        )
        try:
            await callback.message.edit_text(
                text, reply_markup=helper_admin_detail_kb(target_id, is_banned)
            )
        except TelegramBadRequest:
            pass
