from __future__ import annotations

from pathlib import Path
import time
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, FSInputFile, Message, ReplyKeyboardRemove, TelegramObject

from bot.config import Config
from bot.db import Database
from bot.keyboards import force_sub_kb
from bot.utils import get_unsubscribed_channels, is_any_admin, is_owner, is_super_admin, tg_emoji

DEFAULT_MAINTENANCE_TEXT = (
    "🛠 <b>Botda vaqtincha texnik ishlar olib borilmoqda.</b>\n\n"
    "Tez orada bot yana to'liq ishga tushadi. Noqulayliklar uchun uzr so'raymiz!"
)
MAINTENANCE_IMAGE_PATH = Path("bot/assets/maintenance.jpg")


class MaintenanceMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        db: Database | None = data.get("db")
        config: Config | None = data.get("config")
        bot = data.get("bot")

        if not user or not db or not config or not bot:
            return await handler(event, data)

        # Faqat OWNER_ID (6147785763) texnik ish paytida ham botdan foydalana oladi
        if is_owner(user.id, config):
            return await handler(event, data)

        if not is_super_admin(user.id, config) and await db.is_user_banned(user.id):
            if isinstance(event, CallbackQuery):
                await event.answer("Siz botdan bloklangansiz ⛔", show_alert=True)
            elif isinstance(event, Message):
                await event.answer("⛔ Siz botdan bloklangansiz.")
            return None

        enabled, custom_text, photo_fid = await db.get_maintenance_state()
        if not enabled:
            return await handler(event, data)

        caption = custom_text or DEFAULT_MAINTENANCE_TEXT
        target_chat = (
            event.chat.id
            if isinstance(event, Message)
            else (event.message.chat.id if isinstance(event, CallbackQuery) and event.message else user.id)
        )

        try:
            photo_arg: str | FSInputFile = (
                photo_fid if photo_fid else FSInputFile(str(MAINTENANCE_IMAGE_PATH))
            )
            sent = await bot.send_photo(
                chat_id=target_chat,
                photo=photo_arg,
                caption=caption,
                reply_markup=ReplyKeyboardRemove(),
            )
            if not photo_fid and sent.photo:
                await db.set_setting("maintenance_photo_file_id", sent.photo[-1].file_id)
        except Exception:
            await bot.send_message(
                chat_id=target_chat,
                text=caption,
                reply_markup=ReplyKeyboardRemove(),
            )

        if isinstance(event, CallbackQuery):
            await event.answer()
        return None


class ForceSubMiddleware(BaseMiddleware):
    def __init__(self, cache_ttl_seconds: int = 45) -> None:
        self._ttl = cache_ttl_seconds
        self._verified_until: dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        db: Database | None = data.get("db")
        config: Config | None = data.get("config")
        bot = data.get("bot")

        if not user or not db or not config or not bot:
            return await handler(event, data)

        # Faqat shaxsiy chatda va oddiy foydalanuvchilar uchun tekshiriladi
        if isinstance(event, Message) and event.chat.type != "private":
            return await handler(event, data)
        if isinstance(event, CallbackQuery) and event.data == "check_sub":
            self._verified_until.pop(user.id, None)
            return await handler(event, data)
        if isinstance(event, Message) and (event.text or "").startswith("/start"):
            self._verified_until.pop(user.id, None)
            return await handler(event, data)

        if await is_any_admin(user.id, config, db):
            return await handler(event, data)

        now = time.monotonic()
        if self._verified_until.get(user.id, 0.0) > now:
            return await handler(event, data)

        unsub = await get_unsubscribed_channels(bot, user.id, db)
        if unsub:
            self._verified_until.pop(user.id, None)
            e_horn = tg_emoji("5972024421609643895", "📢")
            prompt = (
                f"{e_horn}\u00A0 <b>Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling va «Tasdiqlash» tugmasini bosing:</b>"
            )
            kb = force_sub_kb(unsub)
            if isinstance(event, Message):
                await event.answer(prompt, reply_markup=kb)
            elif isinstance(event, CallbackQuery):
                if event.message:
                    await event.message.answer(prompt, reply_markup=kb)
                await event.answer()
            return None

        self._verified_until[user.id] = now + self._ttl
        return await handler(event, data)
