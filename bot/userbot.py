from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from aiogram import Bot
from telethon import TelegramClient, events
from telethon.errors import SessionPasswordNeededError
from telethon.sessions import StringSession

from bot.db import Database
from bot.utils import format_price_uzs, tg_emoji

_CARD_BOT_USERNAMES = ("CardXabarBot", "HUMOcardbot")
_DEBIT_HINTS = ("➖", "списание", "chiqim", "оплата", "снятие", "перевод с карты")
_CREDIT_HINTS = ("➕", "пополнение", "kirim", "зачисление", "получено", "p2p", "o'tkazma")
_AMOUNT_RE = re.compile(r"(?:[➕+]\s*)?(\d[\d\s.,]{2,15})(?:\s*(?:uzs|so'm|som|сум))?", re.IGNORECASE)


def _extract_uzs_amount(text: str) -> int | None:
    low = text.lower()
    if any(h in low for h in _DEBIT_HINTS) and not any(h in low for h in _CREDIT_HINTS):
        return None
    if not any(h in low for h in _CREDIT_HINTS):
        return None

    for line in text.splitlines():
        l_low = line.lower()
        if any(h in l_low for h in ("баланс", "balans", "остаток", "qoldiq", "karta", "карта")):
            continue
        m = _AMOUNT_RE.search(line)
        if not m:
            continue
        raw_num = m.group(1).strip()
        # Strip decimal .00 or ,00 at the end
        raw_num = re.sub(r"[.,]\d{2}$", "", raw_num)
        digits = re.sub(r"[^\d]", "", raw_num)
        if digits and digits.isdigit():
            val = int(digits)
            if 1000 <= val <= 500_000_000:
                return val
    return None


class UserbotManager:
    def __init__(self, db: Database, bot: Bot) -> None:
        self.db = db
        self.bot = bot
        self._client: TelegramClient | None = None
        self._listen_task: asyncio.Task[None] | None = None
        self._pending_client: TelegramClient | None = None
        self._pending_phone: str | None = None
        self._pending_phone_hash: str | None = None
        self._pending_api_id: int | None = None
        self._pending_api_hash: str | None = None

    async def start_from_db(self) -> None:
        session_str = await self.db.get_setting("userbot_session", "")
        raw_id = await self.db.get_setting("userbot_api_id", "")
        api_hash = await self.db.get_setting("userbot_api_hash", "")
        if not session_str or not raw_id.isdigit() or not api_hash:
            return
        await self._start_listener(int(raw_id), api_hash, session_str)

    async def _start_listener(self, api_id: int, api_hash: str, session_str: str) -> None:
        await self.stop_listener()
        client = TelegramClient(StringSession(session_str), api_id, api_hash)
        await client.connect()
        if not await client.is_user_authorized():
            await client.disconnect()
            return

        @client.on(events.NewMessage(chats=list(_CARD_BOT_USERNAMES)))
        async def _on_card_msg(event: events.NewMessage.Event) -> None:
            txt = event.raw_text or ""
            amount = _extract_uzs_amount(txt)
            if not amount:
                return
            res = await self.db.complete_topup_by_exact_amount(amount)
            if not res:
                return
            e_ok = tg_emoji("5971815857997750999", "✅")
            try:
                await self.bot.send_message(
                    chat_id=res["admin_id"],
                    text=(
                        f"{e_ok}\u00A0 <b>Hisobingiz muvaffaqiyatli to'ldirildi!</b>\n\n"
                        f"➕ <b>Kirim:</b> {format_price_uzs(res['exact_amount_uzs'])}\n"
                        f"💳 <b>Joriy balans:</b> {format_price_uzs(res['new_balance'])}"
                    ),
                )
            except Exception as exc:
                logging.warning("Topup notification failed: %s", exc)

        self._client = client
        self._listen_task = asyncio.create_task(client.run_until_disconnected())
        logging.info("Userbot listener started for @CardXabarBot and @HUMOcardbot")

    async def stop_listener(self) -> None:
        if self._listen_task and not self._listen_task.done():
            self._listen_task.cancel()
        self._listen_task = None
        if self._client:
            try:
                await self._client.disconnect()
            except Exception:
                pass
            self._client = None

    async def get_status(self) -> dict[str, Any] | None:
        if not self._client or not self._client.is_connected():
            return None
        try:
            me = await self._client.get_me()
            if not me:
                return None
            return {
                "id": me.id,
                "first_name": me.first_name or "",
                "username": me.username or "",
                "phone": me.phone or "",
            }
        except Exception:
            return None

    async def disconnect_account(self) -> None:
        await self.stop_listener()
        await self.db.set_setting("userbot_session", "")

    async def begin_login(self, api_id: int, api_hash: str, phone: str) -> None:
        if self._pending_client:
            try:
                await self._pending_client.disconnect()
            except Exception:
                pass
        client = TelegramClient(StringSession(), api_id, api_hash)
        await client.connect()
        sent = await client.send_code_request(phone)
        self._pending_client = client
        self._pending_phone = phone
        self._pending_phone_hash = sent.phone_code_hash
        self._pending_api_id = api_id
        self._pending_api_hash = api_hash

    async def verify_code(self, code: str) -> str:
        """Returns 'ok', '2fa', or raises on invalid code."""
        if not self._pending_client or not self._pending_phone:
            raise RuntimeError("Login sessiyasi topilmadi.")
        clean_code = re.sub(r"[^\d]", "", code)
        try:
            await self._pending_client.sign_in(
                phone=self._pending_phone,
                code=clean_code,
                phone_code_hash=self._pending_phone_hash,
            )
        except SessionPasswordNeededError:
            return "2fa"
        await self._finalize_login()
        return "ok"

    async def verify_password(self, password: str) -> None:
        if not self._pending_client:
            raise RuntimeError("Login sessiyasi topilmadi.")
        await self._pending_client.sign_in(password=password)
        await self._finalize_login()

    async def _finalize_login(self) -> None:
        assert self._pending_client is not None
        assert self._pending_api_id is not None
        assert self._pending_api_hash is not None
        session_str = self._pending_client.session.save()
        api_id = self._pending_api_id
        api_hash = self._pending_api_hash
        await self._pending_client.disconnect()
        self._pending_client = None
        await self.db.set_setting("userbot_api_id", str(api_id))
        await self.db.set_setting("userbot_api_hash", api_hash)
        await self.db.set_setting("userbot_session", session_str)
        await self._start_listener(api_id, api_hash, session_str)
