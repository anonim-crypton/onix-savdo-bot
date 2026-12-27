from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from bot.config import Config
from bot.db import Database
from bot.keyboards import force_sub_kb
from bot.utils import get_unsubscribed_channels, is_any_admin, tg_emoji


class ForceSubMiddleware(BaseMiddleware):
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
            return await handler(event, data)
        if isinstance(event, Message) and (event.text or "").startswith("/start"):
            return await handler(event, data)

        if await is_any_admin(user.id, config, db):
            return await handler(event, data)

        unsub = await get_unsubscribed_channels(bot, user.id, db)
        if unsub:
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

        return await handler(event, data)
