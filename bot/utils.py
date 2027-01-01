from __future__ import annotations

import asyncio
import html
import logging
import re
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.config import Config
from bot.db import Database

_USERNAME_RE = re.compile(r"@\w{3,}", re.IGNORECASE)
_LINK_RE = re.compile(r"(https?://\S+|t\.me/\S+|telegram\.me/\S+)", re.IGNORECASE)
_PHONE_RE = re.compile(r"(\+?\d[\d\-\s]{7,}\d)")


def format_price_uzs(amount: int | float | None) -> str:
    val = int(amount or 0)
    if val >= 1_000_000:
        return f"{val:,} UZS"
    return f"{val:,}".replace(",", ".") + " UZS"


def sanitize_public_text(text: str) -> str:
    """Sotuvchi tavsifidan @username, havola va telefon raqamlarni yashiradi."""
    cleaned = _USERNAME_RE.sub("[yashirilgan]", text)
    cleaned = _LINK_RE.sub("[havola yashirilgan]", cleaned)
    cleaned = _PHONE_RE.sub("[raqam yashirilgan]", cleaned)
    return cleaned.strip()


NUMBER_EMOJI_IDS = [
    "5431532418387455769",  # 1
    "5433806947168071951",  # 2
    "5434115626467632676",  # 3
    "5431825854848085115",  # 4
    "5433862111728023104",  # 5
    "5434001960158149605",  # 6
    "5434124830582551015",  # 7
]


def tg_emoji(emoji_id: str, fallback: str) -> str:
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'


_NUMBER_FALLBACKS = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣"]


def num_tg_emoji(index_1_based: int) -> str:
    if 1 <= index_1_based <= len(NUMBER_EMOJI_IDS):
        return tg_emoji(
            NUMBER_EMOJI_IDS[index_1_based - 1],
            _NUMBER_FALLBACKS[index_1_based - 1],
        )
    return f"{index_1_based}."


def format_account_caption(
    acc: dict[str, Any],
    photo_idx: int = 0,
    total_photos: int | None = None,
    fee_per_side: int = 5,
    for_moderation: bool = False,
) -> str:
    total = total_photos if total_photos is not None else len(acc.get("photos", []))
    desc = html.escape(acc["description"])
    rp = html.escape(acc["rp_info"])
    links = html.escape(acc["links_info"])

    e_title = tg_emoji("5465645565503123133", "🎮")
    e_price = tg_emoji("5409048419211682843", "💵")
    e_lvl = tg_emoji("5273766875057104174", "🏅")
    e_col = tg_emoji("5974263637169152381", "🏆")
    e_rp = tg_emoji("5375050398694388933", "🎖")
    e_gun = tg_emoji("5226825352118021681", "🔫")
    e_xsuit = tg_emoji("5226819163070151475", "👑")
    e_mythic = tg_emoji("5373027718206089176", "✨")
    e_car = tg_emoji("5204041461145823165", "🏎")
    e_extra = tg_emoji("5339237110249430878", "🎒")
    e_bullet = tg_emoji("5440660757194744323", "▪️")

    rp = (
        rp.replace("🔫 QUROLLAR:", f"{e_gun}\u00A0 <b>QUROLLAR:</b>")
        .replace("👑 X-SUITLAR:", f"{e_xsuit}\u00A0 <b>X-SUITLAR:</b>")
        .replace("✨ MIFIK KIYIMLAR:", f"{e_mythic}\u00A0 <b>MIFIK KIYIMLAR:</b>")
        .replace("🏎 SUPER CAR:", f"{e_car}\u00A0 <b>SUPER CAR:</b>")
        .replace("🎒 QO'SHIMCHA:", f"{e_extra}\u00A0 <b>QO'SHIMCHA:</b>")
        .replace("\n• ", f"\n{e_bullet}\u00A0 ")
    )
    if rp.startswith("• "):
        rp = f"{e_bullet}\u00A0 " + rp[2:]

    e_links = tg_emoji("6276229331618372151", "🔗")
    e_owner = tg_emoji("5404630293728503436", "👤")
    e_desc = tg_emoji("5438598588777130209", "📝")
    e_photo = tg_emoji("5438256705085400686", "🖼")
    e_note = tg_emoji("5211198457208926225", "🛡")

    onix_emojis = " ".join(
        tg_emoji(eid, "🔴")
        for eid in (
            "5377777952035455712",
            "5375251025206721299",
            "5375544105185066508",
            "5375255702426107710",
        )
    )
    sale_emojis = " ".join(
        tg_emoji(eid, "🔴")
        for eid in (
            "5375384929402108702",
            "5375458772774828569",
            "5375352210341249457",
            "5375374196278835986",
        )
    )
    banner_top_emojis = f"{onix_emojis}\u00A0\u00A0\u00A0{sale_emojis}"

    header = (
        f"{e_note}\u00A0 <b>MODERATSIYA — Akkaunt #{acc['id']}</b>"
        if for_moderation
        else f"{e_title}\u00A0 <b>PUBG Akkaunt #{acc['id']}</b>"
    )

    if acc.get("rp_info") == "__RAW__":
        raw_lines = [
            *([banner_top_emojis, ""] if not for_moderation else []),
            header,
            "",
            desc,
        ]
        if not for_moderation:
            e_safe = tg_emoji("5271586238556574482", "🛡")
            raw_lines.extend(["", f"{e_safe}\u00A0 <i>Sifatli va xavfsiz smena qilib beramiz.</i>"])
        return "\n".join(raw_lines)

    col_lvl = acc.get("collection_lvl", 0) or 0
    prok_cnt = acc.get("prokachka_cnt", 0) or 0

    lines = [
        *([banner_top_emojis, ""] if not for_moderation else []),
        header,
        "",
        f"{e_price}\u00A0 <b>Narxi:</b> {format_price_uzs(acc['price_usd'])}",
        "",
        f"{e_lvl}\u00A0 <b>Daraja (LVL):</b> {acc['level']}",
        "",
    ]
    if col_lvl > 0:
        lines.append(f"{e_col}\u00A0 <b>Kolleksiya:</b> {col_lvl}")
        lines.append("")
    if prok_cnt > 0:
        lines.append(f"{e_rp}\u00A0 <b>RP:</b> {prok_cnt}")
    else:
        lines.append(f"{e_rp}\u00A0 <b>RP:</b>")
    lines.append("")

    lines.append(rp)
    lines.append("───────────────")
    lines.append(f"{e_links}\u00A0 <b>Ulangan tarmoqlar:</b> {links}")
    lines.append("")
    if acc.get("owner_username"):
        lines.append(
            f"{e_owner}\u00A0 <b>Joylovchi:</b> {html.escape(acc['owner_username'])}"
        )
        lines.append("")
    lines.extend(
        [
            f"{e_desc}\u00A0 <b>Tavsif:</b>\n{desc}",
            "",
        ]
    )
    if not for_moderation:
        e_safe = tg_emoji("5271586238556574482", "🛡")
        lines.append(
            f"{e_safe}\u00A0 <i>Sifatli va xavfsiz smena qilib beramiz.</i>"
        )
    return "\n".join(lines)


def format_user_link(user_id: int, user_row: dict[str, Any] | None) -> str:
    if not user_row:
        return f'<a href="tg://user?id={user_id}">Foydalanuvchi ({user_id})</a>'
    name = html.escape(user_row.get("full_name") or str(user_id))
    uname = user_row.get("username")
    if uname:
        return f'<a href="tg://user?id={user_id}">{name}</a> (@{html.escape(uname)})'
    return f'<a href="tg://user?id={user_id}">{name}</a> [ID: <code>{user_id}</code>]'


def is_owner(user_id: int, config: Config) -> bool:
    return user_id == config.owner_id


def is_super_admin(user_id: int, config: Config) -> bool:
    return user_id in config.super_admin_ids


async def is_any_admin(user_id: int, config: Config, db: Database) -> bool:
    if is_super_admin(user_id, config):
        return True
    return await db.is_helper_admin(user_id)


async def is_helper_only(user_id: int, config: Config, db: Database) -> bool:
    if is_super_admin(user_id, config):
        return False
    return await db.is_helper_admin(user_id)


async def get_unsubscribed_channels(bot: Any, user_id: int, db: Database) -> list[dict[str, Any]]:
    channels = await db.list_channels()
    unsub: list[dict[str, Any]] = []
    for ch in channels:
        try:
            member = await bot.get_chat_member(chat_id=ch["chat_id"], user_id=user_id)
            if member.status not in ("member", "administrator", "creator"):
                unsub.append(ch)
        except Exception as exc:
            logging.warning(
                "Kanal obunasini tekshirib bo'lmadi (chat_id=%s, user_id=%s): %s",
                ch["chat_id"],
                user_id,
                exc,
            )
    return unsub


async def notify_users_new_listing(
    bot: Any, db: Database, config: Config, acc: dict[str, Any]
) -> None:
    """Yangi e'lon tasdiqlanganda barcha oddiy foydalanuvchilarga xabar yuboradi."""
    admin_ids = set(await db.get_all_admin_ids(config.super_admin_ids))
    admin_ids.add(config.owner_id)
    user_ids = [uid for uid in await db.list_all_user_ids() if uid not in admin_ids]
    if not user_ids:
        return

    caption = "🆕 <b>Yangi akkaunt sotuvga chiqdi!</b>\n\n" + format_account_caption(
        acc, for_moderation=False
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Smena uchun",
                    callback_data=f"b_buy:{acc['id']}",
                    style="success",
                    icon_custom_emoji_id="5974587847070457906",
                )
            ]
        ]
    )
    photos = acc.get("photos") or []
    for uid in user_ids:
        try:
            if photos and len(caption) <= 1024:
                await bot.send_photo(
                    chat_id=uid,
                    photo=photos[0],
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=kb,
                )
            else:
                if photos:
                    await bot.send_photo(chat_id=uid, photo=photos[0])
                await bot.send_message(
                    chat_id=uid,
                    text=caption,
                    parse_mode="HTML",
                    reply_markup=kb,
                )
        except Exception:
            pass
        await asyncio.sleep(0.05)
