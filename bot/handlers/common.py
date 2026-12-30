from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.config import Config
from bot.db import Database
from bot.keyboards import force_sub_kb, main_menu_kb
from bot.utils import get_unsubscribed_channels, is_any_admin, is_helper_only, is_owner, tg_emoji

router = Router()


@router.message(CommandStart())
async def cmd_start(
    message: Message, state: FSMContext, db: Database, bot: Bot, config: Config
) -> None:
    await state.clear()
    user = message.from_user
    if user:
        await db.upsert_user(user.id, user.username, user.full_name)
        db_user = await db.get_user(user.id)
        if db_user and db_user["is_banned"]:
            e_ban = tg_emoji("5404849629118378018", "⛔")
            await message.answer(f"{e_ban}\u00A0 Siz botdan foydalanishdan bloklangansiz.")
            return

        if not await is_any_admin(user.id, config, db):
            unsub = await get_unsubscribed_channels(bot, user.id, db)
            if unsub:
                e_horn = tg_emoji("5972024421609643895", "📢")
                await message.answer(
                    f"{e_horn}\u00A0 <b>Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling va «Tasdiqlash» tugmasini bosing:</b>",
                    reply_markup=force_sub_kb(unsub),
                )
                return

    adm = await is_any_admin(user.id, config, db) if user else False
    helper = await is_helper_only(user.id, config, db) if user else False
    own = is_owner(user.id, config) if user else False
    topup_on = await db.is_topup_enabled() if helper else True
    await _send_welcome(message, adm, helper, topup_on, own)


async def _send_welcome(
    message: Message,
    adm: bool,
    helper: bool = False,
    topup_on: bool = True,
    own: bool = False,
) -> None:
    e_wave = tg_emoji("5787347261742649411", "👋")
    e_shield = tg_emoji("5402372176017927517", "🛡")
    e_safe = tg_emoji("5271586238556574482", "🛡")
    e_down = tg_emoji("5433679326509837124", "👇")
    await message.answer(
        f"{e_wave}\u00A0 <b>PUBG Akkaunt Savdo Botiga xush kelibsiz!</b>\n\n"
        "Bu yerda xavfsiz tarzda PUBG Mobile akkauntlarini sotishingiz yoki sotib olishingiz mumkin.\n"
        f"{e_shield}\u00A0 Barcha savdolar <b>faqat admin kafolati (smena)</b> orqali amalga oshiriladi.\n"
        f"{e_safe}\u00A0 <b>Sifatli va xavfsiz smena qilib beramiz.</b>\n\n"
        f"Kerakli bo'limni tanlang {e_down}",
        reply_markup=main_menu_kb(adm, is_helper=helper, topup_enabled=topup_on, is_own=own),
    )


@router.callback_query(F.data == "check_sub")
async def check_subscription_cb(
    callback: CallbackQuery, db: Database, bot: Bot, config: Config
) -> None:
    user = callback.from_user
    if not user:
        return
    unsub = await get_unsubscribed_channels(bot, user.id, db)
    if unsub:
        e_err = tg_emoji("5402480696956595387", "❌")
        if callback.message:
            try:
                await callback.message.edit_text(
                    f"{e_err}\u00A0 <b>Siz kanallarga obuna bo'lmadingiz.</b>\n\n"
                    "Iltimos, barcha kanallarga obuna bo'lib qayta «Tasdiqlash» tugmasini bosing:",
                    reply_markup=force_sub_kb(unsub),
                )
            except TelegramBadRequest:
                pass
        await callback.answer()
        return

    await callback.answer()
    adm = await is_any_admin(user.id, config, db)
    helper = await is_helper_only(user.id, config, db)
    own = is_owner(user.id, config)
    topup_on = await db.is_topup_enabled() if helper else True
    if callback.message:
        try:
            await callback.message.delete()
        except TelegramBadRequest:
            pass
        await _send_welcome(callback.message, adm, helper, topup_on, own)


@router.message(F.text.in_({"Bekor qilish", "❌ Bekor qilish"}))
async def cancel_action(
    message: Message, state: FSMContext, db: Database, config: Config
) -> None:
    await state.clear()
    adm = await is_any_admin(message.from_user.id, config, db) if message.from_user else False
    helper = await is_helper_only(message.from_user.id, config, db) if message.from_user else False
    own = is_owner(message.from_user.id, config) if message.from_user else False
    topup_on = await db.is_topup_enabled() if helper else True
    await message.answer(
        "Amal bekor qilindi. Bosh menyu:",
        reply_markup=main_menu_kb(adm, is_helper=helper, topup_enabled=topup_on, is_own=own),
    )


@router.message(F.text.in_({"Qoidalar va xizmat haqi", "ℹ️ Qoidalar va xizmat haqi"}))
async def show_rules(message: Message, config: Config) -> None:
    e_title = tg_emoji("5434124787632877388", "📜")
    e_1 = tg_emoji("5431532418387455769", "1️⃣")
    e_2 = tg_emoji("5433806947168071951", "2️⃣")
    e_3 = tg_emoji("5434115626467632676", "3️⃣")
    e_4 = tg_emoji("5431825854848085115", "4️⃣")
    e_safe = tg_emoji("5271586238556574482", "🛡")
    await message.answer(
        f"{e_title} <b>Bot qoidalari va xavfsizlik tartibi:</b>\n\n"
        f"{e_1} <b>Anonimlik:</b> E'lonlarda faqat joylovchining Telegram @username i ko'rsatiladi; telefon raqami va PUBG ID si ko'rsatilmaydi.\n\n"
        f"{e_2} <b>E'lon tekshiruvi:</b> Barcha e'lonlar adminlar tomonidan tekshirilib tasdiqlanadi; qoidaga zid yoki yolg'on e'lonlar rad etiladi.\n\n"
        f"{e_3} <b>Smena va kelishuv:</b> {e_safe}\u00A0 Sifatli va xavfsiz smena qilib beramiz. Shartlar va xizmat haqi admin bilan shaxsiy chatda (lichkada) kelishiladi.\n\n"
        f"{e_4} <b>Taqiqlanadi:</b> Adminsiz savdo qilishga urinish, soxta chek yoki yolg'on ma'lumot berish — darhol bloklanishga olib keladi."
    )


@router.callback_query(F.data == "noop")
async def noop_callback(callback: CallbackQuery) -> None:
    await callback.answer()
