from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import html
import re
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Message,
)

from bot.config import Config
from bot.db import Database
from bot.keyboards import (
    cancel_kb,
    choose_helper_admin_kb,
    edit_account_fields_kb,
    edit_photos_kb,
    helper_zakaz_contact_kb,
    main_menu_kb,
    moderation_kb,
    my_listings_kb,
    photos_upload_kb,
    skip_or_cancel_kb,
)
from bot.utils import (
    format_account_caption,
    format_price_uzs,
    format_user_link,
    is_any_admin,
    is_helper_only,
    notify_users_new_listing,
    num_tg_emoji,
    sanitize_public_text,
    tg_emoji,
)

router = Router()

MAX_ACTIVE_ACCOUNTS_PER_SELLER = 7
_VALID_USERNAME_RE = re.compile(r"^@[a-zA-Z][a-zA-Z0-9_]{3,31}$")

# Albom (media_group_id) orqali bittada yuborilgan rasmlarni yig'ish uchun bufer
_ALBUM_BUFFER: dict[tuple[int, str], list[str]] = {}
_ALBUM_LOCKS: dict[int, asyncio.Lock] = {}


class SellStates(StatesGroup):
    waiting_photos = State()
    waiting_price = State()
    waiting_level = State()
    waiting_collection = State()
    waiting_prokachka = State()
    waiting_guns = State()
    waiting_xsuits = State()
    waiting_mythics = State()
    waiting_supercars = State()
    waiting_inventory_extra = State()
    waiting_links = State()
    waiting_description = State()
    waiting_owner_username = State()
    editing_field = State()
    editing_add_photos = State()
    waiting_sell_request_msg = State()
    waiting_full_info = State()


_RP_SECTION_DEFS = [
    ("sec_guns", "🔫 QUROLLAR:", "Qurollar"),
    ("sec_xsuits", "👑 X-SUITLAR:", "X-Suitlar"),
    ("sec_mythics", "✨ MIFIK KIYIMLAR:", "Mifik kiyimlar"),
    ("sec_supercars", "🏎 SUPER CAR:", "Super Car"),
    ("sec_extra", "🎒 QO'SHIMCHA:", "Qo'shimcha"),
]


def _parse_rp_sections(rp_info: str) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {k: [] for k, _, _ in _RP_SECTION_DEFS}
    if not rp_info:
        return result
    blocks = rp_info.split("\n───────────────\n")
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        header = lines[0]
        for key, title, _ in _RP_SECTION_DEFS:
            if header == title:
                items = [ln[2:].strip() if ln.startswith("• ") else ln for ln in lines[1:]]
                result[key] = [it for it in items if it]
                break
    return result


def _build_rp_info(sections_map: dict[str, list[str]]) -> str:
    sections: list[str] = []
    for key, title, _ in _RP_SECTION_DEFS:
        items = sections_map.get(key, [])
        if items:
            block = [title] + [f"• {it}" for it in items]
            sections.append("\n".join(block))
    return ("\n───────────────\n".join(sections) if sections else "• Oddiy akkaunt")[:1500]


@router.message(F.text.in_({"Akkaunt sotish", "💰 Akkaunt sotish", "E'lon joylash"}))
async def start_sell(message: Message, state: FSMContext, db: Database, config: Config) -> None:
    user = message.from_user
    if not user:
        return
    await db.upsert_user(user.id, user.username, user.full_name)
    db_user = await db.get_user(user.id)
    if db_user and db_user["is_banned"]:
        e_ban = tg_emoji("5404849629118378018", "⛔")
        await message.answer(f"{e_ban}\u00A0 Siz bloklangansiz.")
        return

    adm = await is_any_admin(user.id, config, db)
    if not adm:
        custom_msg_html = await db.get_setting("sell_admins_message_html", "")
        if custom_msg_html:
            usernames = list(
                dict.fromkeys(
                    re.findall(r"@[a-zA-Z][a-zA-Z0-9_]{3,31}", custom_msg_html)
                )
            )
            kb = None
            if usernames:
                kb = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text=uname,
                                url=f"https://t.me/{uname[1:]}",
                                style="primary",
                                icon_custom_emoji_id="5972291697424473566",
                            )
                        ]
                        for uname in usernames[:15]
                    ]
                )
            await message.answer(custom_msg_html, reply_markup=kb)
            return

        admins = await db.list_active_helper_admins()
        if not admins:
            await message.answer("Hozircha faol yordamchi adminlar yo'q. Keyinroq urinib ko'ring.")
            return
        e_user = tg_emoji("5972291697424473566", "👨‍💼")
        default_gname = await db.get_default_admin_group_name()
        grouped: dict[str, list[dict]] = {}
        for a in admins:
            gname = a.get("group_name") or default_gname
            grouped.setdefault(gname, []).append(a)
        lines = [f"{e_user}\u00A0 <b>QAYSI ADMIN BILAN ISHLAYSIZ?</b>\n"]
        for gname, g_admins in grouped.items():
            lines.append(f"\n📢 <b>{html.escape(gname)}</b>")
            for idx, a in enumerate(g_admins, start=1):
                uname = (
                    f"@{html.escape(a['username'])}"
                    if a.get("username")
                    else html.escape(a.get("full_name") or str(a["user_id"]))
                )
                lines.append(f"{idx}) {uname}")
        lines.append("\nQuyidagi tugmalardan kerakli adminni tanlang:")
        await message.answer(
            "\n".join(lines),
            reply_markup=choose_helper_admin_kb(admins),
        )
        return

    helper = await is_helper_only(user.id, config, db)
    if helper:
        fee = await db.get_listing_fee_uzs()
        bal = await db.get_helper_balance(user.id)
        if fee > 0 and bal < fee:
            e_warn = tg_emoji("5211198457208926225", "⚠️")
            await message.answer(
                f"{e_warn}\u00A0 <b>Hisobingizda mablag' yetarli emas!</b>\n\n"
                f"• E'lon joylash narxi: <b>{format_price_uzs(fee)}</b>\n"
                f"• Sizning balansingiz: <b>{format_price_uzs(bal)}</b>\n\n"
                "Iltimos, avval <b>«Hisob to'ldirish»</b> tugmasi orqali hisobingizni to'ldiring."
            )
            return

    active_cnt = await db.count_seller_active_accounts(user.id)
    if active_cnt >= MAX_ACTIVE_ACCOUNTS_PER_SELLER and not adm:
        e_warn = tg_emoji("5211198457208926225", "⚠️")
        await message.answer(
            f"{e_warn}\u00A0 Siz maksimal <b>{MAX_ACTIVE_ACCOUNTS_PER_SELLER} ta</b> faol e'lon joylashingiz mumkin.\n"
            "Yangi e'lon qo'shish uchun «Mening e'lonlarim» bo'limidan eski e'loningizni o'chiring."
        )
        return

    await state.clear()
    await state.set_state(SellStates.waiting_photos)
    await state.update_data(photos=[])
    e_cam = tg_emoji("5971957540378910955", "📸")
    e_warn = tg_emoji("5211198457208926225", "⚠️")
    await message.answer(
        f"{e_cam}\u00A0 <b>1-qadam: Akkaunt rasmlarini yuboring</b> (1 tadan {config.max_photos_per_account} tagacha).\n\n"
        f"{e_warn}\u00A0 <b>Muhim:</b> Rasmlarda PUBG ID raqamingiz, nickingiz yoki Telegram @username ko'rinmasin (yopib/blur qilib tashlang), aks holda admin e'lonni rad etadi!\n\n"
        "Galereyadan birdaniga <b>10 tagacha rasmni belgilab (albom qilib)</b> yuboring yoki bitta-bitta tashlang, tugagach <b>«Rasmlar tugadi»</b> tugmasini bosing.",
        reply_markup=photos_upload_kb(0),
    )


@router.callback_query(F.data.startswith("sell_adm:"))
async def user_chose_helper_admin(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    admin_id = int(callback.data.split(":")[1])
    adm_row = await db.get_helper_admin_details(admin_id)
    if not adm_row or adm_row.get("is_banned"):
        await callback.answer("Bu admin hozir faol emas.", show_alert=True)
        return
    await state.set_state(SellStates.waiting_sell_request_msg)
    await state.update_data(chosen_admin_id=admin_id)
    adm_name = (
        f"@{html.escape(adm_row['username'])}"
        if adm_row.get("username")
        else html.escape(adm_row.get("full_name") or str(admin_id))
    )
    e_msg = tg_emoji("5402612462258268459", "✉️")
    if callback.message:
        await callback.message.answer(
            f"{e_msg}\u00A0 <b>Tanlangan admin:</b> {adm_name}\n\n"
            "Adminga yubormoqchi bo'lgan xabaringizni yozing "
            "(masalan: <i>Men siz bilan akkaunt sotmoqchiman, narxi ...</i>):",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(SellStates.waiting_sell_request_msg)
async def user_send_sell_request_msg(
    message: Message, state: FSMContext, bot: Bot, db: Database, config: Config
) -> None:
    user = message.from_user
    if not user:
        return
    txt = (message.text or "").strip()
    if len(txt) < 3:
        await message.answer("Iltimos, qisqacha xabar yozing.")
        return

    data = await state.get_data()
    admin_id = int(data.get("chosen_admin_id", 0))
    await state.clear()
    if not admin_id:
        return

    req_id = await db.create_sell_request(user.id, admin_id, txt[:1000])
    uz_time = (datetime.now(timezone.utc) + timedelta(hours=5)).strftime("%Y-%m-%d %H:%M")

    e_ok = tg_emoji("5971815857997750999", "✅")
    adm = await is_any_admin(user.id, config, db)
    helper = await is_helper_only(user.id, config, db)
    topup_on = await db.is_topup_enabled() if helper else True
    await message.answer(
        f"{e_ok}\u00A0 <b>Xabaringiz tanlangan adminga yuborildi!</b>\n"
        "Admin tez orada siz bilan bog'lanadi.",
        reply_markup=main_menu_kb(adm, is_helper=helper, topup_enabled=topup_on),
    )

    e_new = tg_emoji("5433780275421161370", "📩")
    e_user = tg_emoji("5972291697424473566", "👤")
    uname = f"@{html.escape(user.username)}" if user.username else format_user_link(user.id, None)
    try:
        await bot.send_message(
            chat_id=admin_id,
            text=(
                f"{e_new}\u00A0 <b>Yangi sotuv so'rovi #{req_id}</b>\n\n"
                f"{e_user}\u00A0 <b>Foydalanuvchi:</b> {uname}\n"
                f"🕒 <b>Vaqt:</b> <code>{uz_time}</code>\n\n"
                f"💬 <b>Xabar:</b>\n{html.escape(txt[:1000])}"
            ),
            reply_markup=helper_zakaz_contact_kb(user.id, user.username, req_id),
        )
    except Exception:
        pass


@router.message(SellStates.waiting_photos, F.photo)
async def collect_photo(message: Message, state: FSMContext, config: Config) -> None:
    user = message.from_user
    if not user:
        return
    file_id = message.photo[-1].file_id

    if message.media_group_id:
        key = (user.id, message.media_group_id)
        is_first = key not in _ALBUM_BUFFER
        _ALBUM_BUFFER.setdefault(key, []).append(file_id)
        if not is_first:
            return

        await asyncio.sleep(0.7)
        batch = _ALBUM_BUFFER.pop(key, [])
        lock = _ALBUM_LOCKS.setdefault(user.id, asyncio.Lock())
        async with lock:
            data = await state.get_data()
            photos: list[str] = data.get("photos", [])
            space = config.max_photos_per_account - len(photos)
            added = batch[: max(0, space)]
            photos.extend(added)
            await state.update_data(photos=photos)

        if len(batch) > len(added):
            e_warn = tg_emoji("5211198457208926225", "⚠️")
            await message.answer(
                f"{e_warn}\u00A0 {len(added)} ta rasm qo'shildi (maksimal {config.max_photos_per_account} ta limit to'ldi: {len(photos)}/{config.max_photos_per_account}). «Rasmlar tugadi» tugmasini bosing.",
                reply_markup=photos_upload_kb(len(photos)),
            )
        else:
            e_ok = tg_emoji("5971815857997750999", "✅")
            await message.answer(
                f"{e_ok}\u00A0 {len(added)} ta rasm qabul qilindi ({len(photos)}/{config.max_photos_per_account}). Yana yuborishingiz yoki «Rasmlar tugadi» tugmasini bosishingiz mumkin.",
                reply_markup=photos_upload_kb(len(photos)),
            )
        return

    data = await state.get_data()
    photos = data.get("photos", [])
    if len(photos) >= config.max_photos_per_account:
        e_warn = tg_emoji("5211198457208926225", "⚠️")
        await message.answer(
            f"{e_warn}\u00A0 Maksimal {config.max_photos_per_account} ta rasm yuklash mumkin. «Rasmlar tugadi» tugmasini bosing.",
            reply_markup=photos_upload_kb(len(photos)),
        )
        return

    photos.append(file_id)
    await state.update_data(photos=photos)
    e_ok = tg_emoji("5971815857997750999", "✅")
    await message.answer(
        f"{e_ok}\u00A0 Rasm qabul qilindi ({len(photos)}/{config.max_photos_per_account}). Yana yuborishingiz yoki tugatishingiz mumkin.",
        reply_markup=photos_upload_kb(len(photos)),
    )


@router.message(
    SellStates.waiting_photos,
    F.text.startswith("Rasmlar tugadi") | F.text.startswith("✅ Rasmlar tugadi"),
)
async def finish_photos(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    photos: list[str] = data.get("photos", [])
    if not photos:
        await message.answer("Kamida 1 ta rasm yuboring!")
        return

    await state.set_state(SellStates.waiting_full_info)
    e_desc = tg_emoji("5438598588777130209", "📝")
    await message.answer(
        f"{e_desc}\u00A0 <b>2-qadam: Akkauntning to'liq ma'lumotlarini yozib yuboring.</b>\n\n"
        "<i>(LVL, RP, skinlar, narxi, ulangan tarmoqlar va boshqa barcha ma'lumotlarni bitta xabarda yozing):</i>",
        reply_markup=cancel_kb(),
    )


@router.message(SellStates.waiting_full_info)
async def process_full_info(
    message: Message, state: FSMContext, bot: Bot, db: Database, config: Config
) -> None:
    user = message.from_user
    if not user:
        return

    full_text = (message.text or "").strip()
    if len(full_text) < 5:
        await message.answer("Iltimos, akkaunt ma'lumotlarini to'liqroq yozing.")
        return

    # Matndan taxminiy narx (UZS) va @username ni ajratib olish (filtrlar uchun)
    price_val = 0
    for m in re.finditer(r"(\d[\d\s.,]{3,14})", full_text):
        digits = re.sub(r"[^\d]", "", m.group(1))
        if digits.isdigit():
            cand = int(digits)
            if 5000 <= cand <= 500_000_000:
                price_val = cand
                break
    uname_m = re.search(r"@[a-zA-Z][a-zA-Z0-9_]{3,31}", full_text)
    owner_uname = uname_m.group(0) if uname_m else None

    data = await state.get_data()
    photos: list[str] = data["photos"]
    helper = await is_helper_only(user.id, config, db)
    fee_note = ""
    if helper:
        fee = await db.get_listing_fee_uzs()
        bal = await db.get_helper_balance(user.id)
        if fee > 0 and bal < fee:
            await state.clear()
            topup_on = await db.is_topup_enabled()
            await message.answer(
                f"⚠️ <b>Hisobingizda mablag' yetarli emas!</b>\n"
                f"Kerak: <b>{format_price_uzs(fee)}</b>, Balans: <b>{format_price_uzs(bal)}</b>",
                reply_markup=main_menu_kb(True, is_helper=True, topup_enabled=topup_on),
            )
            return
        if fee > 0:
            new_bal = await db.adjust_helper_balance(user.id, -fee)
            fee_note = f"\n💳 E'lon to'lovi yechildi: <b>{format_price_uzs(fee)}</b> (Qoldiq: <b>{format_price_uzs(new_bal)}</b>)"

    mode = await db.get_approval_mode()
    acc_status = "approved" if mode == "auto" else "pending"

    account_id = await db.create_account(
        seller_id=user.id,
        price_usd=price_val,
        level=0,
        rp_info="__RAW__",
        links_info="-",
        description=full_text[:3000],
        photo_file_ids=photos,
        owner_username=owner_uname,
        collection_lvl=0,
        prokachka_cnt=0,
        status=acc_status,
    )
    await state.clear()

    adm = await is_any_admin(user.id, config, db)
    topup_on = await db.is_topup_enabled() if helper else True
    menu = main_menu_kb(adm, is_helper=helper, topup_enabled=topup_on)
    e_ok = tg_emoji("5971815857997750999", "✅")
    if mode == "auto":
        await message.answer(
            f"{e_ok}\u00A0 <b>E'loningiz #{account_id} muvaffaqiyatli joylandi va katalogga chiqdi!</b>{fee_note}",
            reply_markup=menu,
        )
        acc_pub = await db.get_account(account_id)
        if acc_pub:
            asyncio.create_task(notify_users_new_listing(bot, db, config, acc_pub))
        return

    await message.answer(
        f"⏳\u00A0 <b>E'loningiz #{account_id} adminga tekshiruvga yuborildi!</b>\n"
        f"Admin tasdiqlaganidan so'ng katalogga chiqadi.{fee_note}",
        reply_markup=menu,
    )

    acc = await db.get_account(account_id)
    if not acc:
        return
    caption = format_account_caption(acc, for_moderation=False)
    mod_kb = moderation_kb(account_id)
    admin_ids = [
        aid for aid in await db.get_all_admin_ids(config.super_admin_ids)
        if aid != config.owner_id
    ]
    for adm_id in admin_ids:
        try:
            if len(photos) == 1 and len(caption) <= 1024:
                await bot.send_photo(
                    chat_id=adm_id,
                    photo=photos[0],
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=mod_kb,
                )
            else:
                if len(photos) == 1:
                    await bot.send_photo(chat_id=adm_id, photo=photos[0])
                else:
                    media = [InputMediaPhoto(media=fid) for fid in photos[:10]]
                    await bot.send_media_group(chat_id=adm_id, media=media)
                await bot.send_message(
                    chat_id=adm_id,
                    text=caption,
                    parse_mode="HTML",
                    reply_markup=mod_kb,
                )
        except Exception:
            pass


@router.message(SellStates.waiting_photos)
async def invalid_photo_step(message: Message) -> None:
    await message.answer("Iltimos, rasm yuboring yoki «Rasmlar tugadi» tugmasini bosing.")


@router.message(SellStates.waiting_price)
async def process_price(message: Message, state: FSMContext) -> None:
    raw = re.sub(
        r"[\s,._]",
        "",
        (message.text or "")
        .lower()
        .replace("so'm", "")
        .replace("som", "")
        .replace("uzs", "")
        .replace("$", ""),
    )
    if not raw.isdigit() or int(raw) < 1000 or int(raw) > 500_000_000:
        await message.answer(
            "Iltimos, to'g'ri narxni UZS so'mda kiriting (masalan: <code>250000</code>)."
        )
        return

    await state.update_data(price_usd=int(raw))
    await state.set_state(SellStates.waiting_level)
    e_lvl = tg_emoji("5273766875057104174", "🏅")
    await message.answer(f"{e_lvl} <b>3-qadam: Akkaunt darajasini (LVL) kiriting.</b>\nMasalan: <code>74</code>")


@router.message(SellStates.waiting_level)
async def process_level(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) <= 0 or int(raw) > 150:
        await message.answer("Iltimos, to'g'ri LVL kiriting (1–150 oralig'ida).")
        return

    await state.update_data(level=int(raw))
    await state.set_state(SellStates.waiting_collection)
    e_col = tg_emoji("5974263637169152381", "🏆")
    await message.answer(
        f"{e_col}\u00A0 <b>4-qadam: Kolleksiya darajasini kiriting</b> (masalan: <code>64</code>, yo'q bo'lsa <code>0</code>):"
    )


@router.message(SellStates.waiting_collection)
async def process_collection(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) < 0 or int(raw) > 500:
        await message.answer("Iltimos, to'g'ri raqam kiriting (masalan: <code>64</code> yoki <code>0</code>).")
        return

    await state.update_data(collection_lvl=int(raw))
    await state.set_state(SellStates.waiting_prokachka)
    e_rp = tg_emoji("5375050398694388933", "🎖")
    await message.answer(
        f"{e_rp}\u00A0 <b>5-qadam: RP darajasini kiriting</b> (masalan: <code>43</code>, yo'q bo'lsa <code>0</code>):"
    )


def _split_items_lines(raw: str) -> list[str]:
    if raw.strip().lower() in ("o'tkazib yuborish", "0", "yo'q", "yoq", "-"):
        return []
    items: list[str] = []
    for line in raw.splitlines():
        for part in line.split(","):
            cleaned = sanitize_public_text(part).strip()
            if cleaned and cleaned != "[yashirilgan]":
                items.append(cleaned)
    return items


@router.message(SellStates.waiting_prokachka)
async def process_prokachka(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) < 0 or int(raw) > 500:
        await message.answer("Iltimos, to'g'ri raqam kiriting (masalan: <code>43</code> yoki <code>0</code>).")
        return

    await state.update_data(prokachka_cnt=int(raw))
    await state.set_state(SellStates.waiting_guns)
    e_gun = tg_emoji("5226825352118021681", "🔫")
    await message.answer(
        f"{e_gun}\u00A0 <b>6-qadam: Qurollarni (prokachka qurollarni) yozing.</b>\n"
        "Har birini alohida qatorga yoki vergul bilan yozing (masalan: <code>M416 Lednik 7 lvl, UMP 4 lvl</code>).\n"
        "Yo'q bo'lsa <b>«O'tkazib yuborish»</b> tugmasini bosing:",
        reply_markup=skip_or_cancel_kb(),
    )


@router.message(SellStates.waiting_guns)
async def process_guns(message: Message, state: FSMContext) -> None:
    items = _split_items_lines(message.text or "")
    await state.update_data(guns_list=items)
    await state.set_state(SellStates.waiting_xsuits)
    e_out = tg_emoji("5226819163070151475", "👑")
    await message.answer(
        f"{e_out}\u00A0 <b>7-qadam: X-Suitlarni yozing.</b>\n"
        "Har birini alohida qatorga yoki vergul bilan yozing (masalan: <code>Poseidon 3 lvl, Ignis 2 lvl</code>).\n"
        "Yo'q bo'lsa <b>«O'tkazib yuborish»</b> ni bosing:",
        reply_markup=skip_or_cancel_kb(),
    )


@router.message(SellStates.waiting_xsuits)
async def process_xsuits(message: Message, state: FSMContext) -> None:
    items = _split_items_lines(message.text or "")
    await state.update_data(xsuits_list=items)
    await state.set_state(SellStates.waiting_mythics)
    e_rp = tg_emoji("5373027718206089176", "✨")
    await message.answer(
        f"{e_rp}\u00A0 <b>8-qadam: Mifik kiyimlarni yozing.</b>\n"
        "Har birini alohida qatorga yoki vergul bilan yozing (masalan: <code>Mifik Strelok, Kapitan Set</code>).\n"
        "Yo'q bo'lsa <b>«O'tkazib yuborish»</b> ni bosing:",
        reply_markup=skip_or_cancel_kb(),
    )


@router.message(SellStates.waiting_mythics)
async def process_mythics(message: Message, state: FSMContext) -> None:
    items = _split_items_lines(message.text or "")
    await state.update_data(mythics_list=items)
    await state.set_state(SellStates.waiting_supercars)
    await message.answer(
        "🏎\u00A0 <b>9-qadam: Super car mashinalarni yozing.</b>\n"
        "Har birini alohida qatorga yoki vergul bilan yozing (masalan: <code>Bugatti, Lamborghini</code>).\n"
        "Yo'q bo'lsa <b>«O'tkazib yuborish»</b> ni bosing:",
        reply_markup=skip_or_cancel_kb(),
    )


@router.message(SellStates.waiting_supercars)
async def process_supercars(message: Message, state: FSMContext) -> None:
    items = _split_items_lines(message.text or "")
    await state.update_data(supercars_list=items)
    await state.set_state(SellStates.waiting_inventory_extra)
    await message.answer(
        "🎒\u00A0 <b>10-qadam: Inventardagi qo'shimcha narsalarni yozing.</b>\n"
        "Har birini alohida qatorga yoki vergul bilan yozing (masalan: <code>3 ta material, S5 soch</code>).\n"
        "Yo'q bo'lsa <b>«O'tkazib yuborish»</b> ni bosing:",
        reply_markup=skip_or_cancel_kb(),
    )


@router.message(SellStates.waiting_inventory_extra)
async def process_inventory_extra(message: Message, state: FSMContext) -> None:
    extra_items = _split_items_lines(message.text or "")
    data = await state.get_data()

    sections: list[str] = []
    sec_defs = [
        ("🔫 QUROLLAR:", data.get("guns_list", [])),
        ("👑 X-SUITLAR:", data.get("xsuits_list", [])),
        ("✨ MIFIK KIYIMLAR:", data.get("mythics_list", [])),
        ("🏎 SUPER CAR:", data.get("supercars_list", [])),
        ("🎒 QO'SHIMCHA:", extra_items),
    ]
    for title, items in sec_defs:
        if items:
            block = [title] + [f"• {item}" for item in items]
            sections.append("\n".join(block))

    rp_info = "\n───────────────\n".join(sections) if sections else "• Oddiy akkaunt"
    await state.update_data(rp_info=rp_info[:1500])

    await state.set_state(SellStates.waiting_links)
    e_links = tg_emoji("6276229331618372151", "🔗")
    await message.answer(
        f"{e_links}\u00A0 <b>11-qadam: Akkaunt qaysi tarmoqlarga ulangan?</b>\n"
        "Masalan: <code>Faqat Google va Email</code> yoki <code>Twitter + VK (toza)</code>",
        reply_markup=cancel_kb(),
    )


@router.message(SellStates.waiting_links)
async def process_links(message: Message, state: FSMContext) -> None:
    text = sanitize_public_text(message.text or "")
    if len(text) < 2:
        await message.answer("Iltimos, ulangan tarmoqlarni kiriting.")
        return

    await state.update_data(links_info=text[:200])
    await state.set_state(SellStates.waiting_owner_username)
    e_user = tg_emoji("5404630293728503436", "👤")
    e_warn = tg_emoji("5211198457208926225", "⚠️")
    await message.answer(
        f"{e_user}\u00A0 <b>12-qadam: Akkaunt egasining Telegram @username ini kiriting.</b>\n"
        f"{e_warn}\u00A0 Faqat <b>@</b> bilan boshlanadigan username yozing (masalan: <code>@pubg_user</code>). "
        "Telefon raqami (+998, 77, 94, 50...) yozish mumkin emas!"
    )


@router.message(SellStates.waiting_owner_username)
async def process_owner_username(
    message: Message, state: FSMContext
) -> None:
    raw = (message.text or "").strip()
    if not _VALID_USERNAME_RE.match(raw):
        e_warn = tg_emoji("5211198457208926225", "⚠️")
        await message.answer(
            f"{e_warn}\u00A0 <b>Faqat akount egasining usernamesini yozing!</b>\n"
            "Username <b>@</b> bilan boshlanishi kerak (masalan: <code>@username</code>). Telefon raqam yoki boshqa matn yozish mumkin emas."
        )
        return

    await state.update_data(owner_username=raw)
    await state.set_state(SellStates.waiting_description)
    e_desc = tg_emoji("5438598588777130209", "📝")
    await message.answer(
        f"{e_desc}\u00A0 <b>13-qadam: Qo'shimcha tavsif yozing.</b>"
    )


@router.message(SellStates.waiting_description)
async def process_description(
    message: Message, state: FSMContext, bot: Bot, db: Database, config: Config
) -> None:
    user = message.from_user
    if not user:
        return

    desc = (message.text or "").strip()
    if len(desc) < 3:
        await message.answer("Iltimos, qisqacha tavsif yozing.")
        return

    data = await state.get_data()
    photos: list[str] = data["photos"]
    helper = await is_helper_only(user.id, config, db)
    fee_note = ""
    if helper:
        fee = await db.get_listing_fee_uzs()
        bal = await db.get_helper_balance(user.id)
        if fee > 0 and bal < fee:
            await state.clear()
            topup_on = await db.is_topup_enabled()
            await message.answer(
                f"⚠️ <b>Hisobingizda mablag' yetarli emas!</b>\n"
                f"Kerak: <b>{format_price_uzs(fee)}</b>, Balans: <b>{format_price_uzs(bal)}</b>",
                reply_markup=main_menu_kb(True, is_helper=True, topup_enabled=topup_on),
            )
            return
        if fee > 0:
            new_bal = await db.adjust_helper_balance(user.id, -fee)
            fee_note = f"\n💳 E'lon to'lovi yechildi: <b>{format_price_uzs(fee)}</b> (Qoldiq: <b>{format_price_uzs(new_bal)}</b>)"

    mode = await db.get_approval_mode()
    acc_status = "approved" if mode == "auto" else "pending"

    account_id = await db.create_account(
        seller_id=user.id,
        price_usd=data["price_usd"],
        level=data["level"],
        rp_info=data["rp_info"],
        links_info=data["links_info"],
        description=desc[:800],
        photo_file_ids=photos,
        owner_username=data.get("owner_username"),
        collection_lvl=data.get("collection_lvl", 0),
        prokachka_cnt=data.get("prokachka_cnt", 0),
        status=acc_status,
    )
    await state.clear()

    adm = await is_any_admin(user.id, config, db)
    topup_on = await db.is_topup_enabled() if helper else True
    menu = main_menu_kb(adm, is_helper=helper, topup_enabled=topup_on)
    e_ok = tg_emoji("5971815857997750999", "✅")
    if mode == "auto":
        await message.answer(
            f"{e_ok}\u00A0 <b>E'loningiz #{account_id} muvaffaqiyatli joylandi va katalogga chiqdi!</b>{fee_note}",
            reply_markup=menu,
        )
        acc_pub = await db.get_account(account_id)
        if acc_pub:
            asyncio.create_task(notify_users_new_listing(bot, db, config, acc_pub))
        return

    await message.answer(
        f"⏳\u00A0 <b>E'loningiz #{account_id} adminga tekshiruvga yuborildi!</b>\n"
        f"Admin tasdiqlaganidan so'ng katalogga chiqadi.{fee_note}",
        reply_markup=menu,
    )

    acc = await db.get_account(account_id)
    if not acc:
        return
    caption = format_account_caption(acc, for_moderation=False)
    mod_kb = moderation_kb(account_id)
    admin_ids = [
        aid for aid in await db.get_all_admin_ids(config.super_admin_ids)
        if aid != config.owner_id
    ]
    for adm_id in admin_ids:
        try:
            if len(photos) == 1 and len(caption) <= 1024:
                await bot.send_photo(
                    chat_id=adm_id,
                    photo=photos[0],
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=mod_kb,
                )
            else:
                if len(photos) == 1:
                    await bot.send_photo(chat_id=adm_id, photo=photos[0])
                else:
                    media = [InputMediaPhoto(media=fid) for fid in photos[:10]]
                    await bot.send_media_group(chat_id=adm_id, media=media)
                await bot.send_message(
                    chat_id=adm_id,
                    text=caption,
                    parse_mode="HTML",
                    reply_markup=mod_kb,
                )
        except Exception:
            pass


def _build_my_listings_text(accounts: list[dict]) -> str:
    e_box = tg_emoji("5434124787632877388", "📦")
    e_usd = tg_emoji("5409048419211682843", "💵")
    e_lvl = tg_emoji("5273766875057104174", "🏅")
    e_ok = tg_emoji("5971815857997750999", "✅")
    e_no = tg_emoji("5971958979192962630", "❌")
    e_deal = tg_emoji("5434151601113705962", "🤝")

    status_map = {
        "pending": "⏳\u00A0 Tekshiruvda",
        "approved": f"{e_ok}\u00A0 Sotuvda",
        "rejected": f"{e_no}\u00A0 Rad etilgan",
        "sold": f"{e_deal}\u00A0 Sotilgan",
    }
    lines = [f"{e_box}\u00A0 <b>Sizning e'lonlaringiz</b> (maks. {MAX_ACTIVE_ACCOUNTS_PER_SELLER} ta):\n"]
    for idx, acc in enumerate(accounts[:7], start=1):
        e_num = num_tg_emoji(idx)
        st = status_map.get(acc["status"], acc["status"])
        line = (
            f"{e_num}\u00A0 <b>#{acc['id']}</b> — "
            f"{e_usd}\u00A0 {format_price_uzs(acc['price_usd'])} | "
            f"{e_lvl}\u00A0 {acc['level']} LVL — {st}"
        )
        if acc["status"] == "rejected" and acc.get("reject_reason"):
            line += f"\n    <i>Sabab: {html.escape(acc['reject_reason'])}</i>"
        lines.append(line)
    return "\n".join(lines)


@router.message(F.text.in_({"Mening e'lonlarim", "📦 Mening e'lonlarim", "Joylangan e'lonlarim"}))
async def my_listings(message: Message, db: Database) -> None:
    user = message.from_user
    if not user:
        return
    accounts = await db.list_seller_accounts(user.id)
    if not accounts:
        await message.answer("Sizda hali e'lonlar yo'q.")
        return

    await message.answer(
        _build_my_listings_text(accounts),
        reply_markup=my_listings_kb(accounts),
    )


@router.callback_query(F.data == "my_list_back")
async def my_listings_back(callback: CallbackQuery, db: Database) -> None:
    user = callback.from_user
    if not user:
        return
    accounts = await db.list_seller_accounts(user.id)
    if callback.message:
        if not accounts:
            await callback.message.edit_text("Sizda hali e'lonlar yo'q.")
        else:
            try:
                await callback.message.edit_text(
                    _build_my_listings_text(accounts),
                    reply_markup=my_listings_kb(accounts),
                )
            except TelegramBadRequest:
                pass
    await callback.answer()


@router.callback_query(F.data.startswith("my_view:"))
async def view_my_listing_photos(
    callback: CallbackQuery, db: Database, config: Config
) -> None:
    user = callback.from_user
    if not user:
        return
    account_id = int(callback.data.split(":")[1])
    acc = await db.get_account(account_id)
    if not acc or acc["seller_id"] != user.id:
        await callback.answer("E'lon topilmadi.", show_alert=True)
        return
    if not acc["photos"]:
        await callback.answer("Bu e'londa rasmlar yo'q.", show_alert=True)
        return

    caption = format_account_caption(
        acc, fee_per_side=config.service_fee_per_side, for_moderation=True
    )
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


@router.callback_query(F.data.startswith("my_del:"))
async def delete_my_listing(callback: CallbackQuery, db: Database) -> None:
    user = callback.from_user
    if not user:
        return
    account_id = int(callback.data.split(":")[1])
    ok, msg = await db.delete_seller_account(account_id, user.id)
    if not ok:
        await callback.answer(msg, show_alert=True)
        return

    accounts = await db.list_seller_accounts(user.id)
    if callback.message:
        if not accounts:
            e_del = tg_emoji("5974547070650948587", "🗑")
            await callback.message.edit_text(
                f"{e_del}\u00A0 E'lon o'chirildi. Sizda boshqa e'lonlar qolmadi."
            )
        else:
            try:
                await callback.message.edit_text(
                    _build_my_listings_text(accounts),
                    reply_markup=my_listings_kb(accounts),
                )
            except TelegramBadRequest:
                pass
    await callback.answer("E'lon o'chirildi ✅")


@router.callback_query(F.data.startswith("my_edit:"))
async def edit_my_listing_menu(callback: CallbackQuery, db: Database) -> None:
    user = callback.from_user
    if not user:
        return
    account_id = int(callback.data.split(":")[1])
    acc = await db.get_account(account_id)
    if not acc or acc["seller_id"] != user.id:
        await callback.answer("E'lon topilmadi.", show_alert=True)
        return

    if callback.message:
        e_edit = tg_emoji("5433624716000668886", "✏️")
        try:
            await callback.message.edit_text(
                f"{e_edit}\u00A0 <b>Akkaunt #{account_id} ni tahrirlash</b>\n\n"
                "Qaysi ma'lumotni o'zgartirmoqchisiz?",
                reply_markup=edit_account_fields_kb(account_id),
            )
        except TelegramBadRequest:
            pass
    await callback.answer()


@router.callback_query(F.data.startswith("my_ef:"))
async def edit_my_listing_field_start(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    user = callback.from_user
    if not user:
        return
    _, acc_id_str, field = callback.data.split(":")
    account_id = int(acc_id_str)
    acc = await db.get_account(account_id)
    if not acc or acc["seller_id"] != user.id:
        await callback.answer("E'lon topilmadi.", show_alert=True)
        return

    sections_map = _parse_rp_sections(acc.get("rp_info") or "")
    old_values = {
        "price": format_price_uzs(acc.get("price_usd")),
        "level": str(acc.get("level") or 0),
        "collection": str(acc.get("collection_lvl") or 0),
        "rp_num": str(acc.get("prokachka_cnt") or 0),
        "sec_guns": ", ".join(sections_map["sec_guns"]) or "Yo'q",
        "sec_xsuits": ", ".join(sections_map["sec_xsuits"]) or "Yo'q",
        "sec_mythics": ", ".join(sections_map["sec_mythics"]) or "Yo'q",
        "sec_supercars": ", ".join(sections_map["sec_supercars"]) or "Yo'q",
        "sec_extra": ", ".join(sections_map["sec_extra"]) or "Yo'q",
        "links": acc.get("links_info") or "Yo'q",
        "owner": acc.get("owner_username") or "Yo'q",
        "desc": acc.get("description") or "Yo'q",
    }
    prompts = {
        "price": "Yangi narxni UZS so'mda kiriting (masalan: <code>250000</code>):",
        "level": "Yangi darajani (LVL) kiriting (1–150):",
        "collection": "Yangi Kolleksiya darajasini kiriting (masalan: <code>47</code>):",
        "rp_num": "Yangi RP darajasini kiriting (masalan: <code>20</code>):",
        "sec_guns": "Yangi Qurollarni yozing (vergul bilan yoki alohida qatorda; tozalash uchun <code>-</code> yozing):",
        "sec_xsuits": "Yangi X-Suitlarni yozing (vergul bilan yoki alohida qatorda; tozalash uchun <code>-</code> yozing):",
        "sec_mythics": "Yangi Mifik kiyimlarni yozing (vergul bilan yoki alohida qatorda; tozalash uchun <code>-</code> yozing):",
        "sec_supercars": "Yangi Super Car larni yozing (vergul bilan yoki alohida qatorda; tozalash uchun <code>-</code> yozing):",
        "sec_extra": "Yangi Qo'shimcha narsalarni yozing (vergul bilan yoki alohida qatorda; tozalash uchun <code>-</code> yozing):",
        "links": "Yangi ulangan tarmoqlarni yozing:",
        "owner": "Yangi Joylovchi @username ini kiriting (masalan: <code>@username</code>):",
        "desc": "Yangi tavsifni yozing:",
    }
    await state.set_state(SellStates.editing_field)
    await state.update_data(edit_account_id=account_id, edit_field=field)
    if callback.message:
        e_edit = tg_emoji("5433624716000668886", "✏️")
        old_val = html.escape(old_values.get(field, "—"))
        await callback.message.answer(
            f"{e_edit}\u00A0 <b>#{account_id} tahrirlash</b>\n\n"
            f"📌 <b>Hozirgi qiymat:</b>\n<code>{old_val}</code>\n\n"
            f"{prompts.get(field, 'Yangi qiymatni kiriting:')}",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(SellStates.editing_field)
async def edit_my_listing_field_finish(
    message: Message, state: FSMContext, db: Database, config: Config
) -> None:
    user = message.from_user
    if not user:
        return
    data = await state.get_data()
    account_id = int(data.get("edit_account_id", 0))
    field = str(data.get("edit_field", ""))
    raw = (message.text or "").strip()

    db_field = field
    value: int | str
    if field == "price":
        cleaned = re.sub(
            r"[\s,._]",
            "",
            raw.lower()
            .replace("so'm", "")
            .replace("som", "")
            .replace("uzs", "")
            .replace("$", ""),
        )
        if not cleaned.isdigit() or int(cleaned) < 1000 or int(cleaned) > 500_000_000:
            await message.answer(
                "To'g'ri narxni UZS so'mda kiriting (masalan: <code>250000</code>)."
            )
            return
        value = int(cleaned)
    elif field == "level":
        if not raw.isdigit() or int(raw) <= 0 or int(raw) > 150:
            await message.answer("To'g'ri LVL kiriting (1–150).")
            return
        value = int(raw)
    elif field in ("collection", "rp_num"):
        if not raw.isdigit() or int(raw) < 0 or int(raw) > 999:
            await message.answer("To'g'ri raqam kiriting (0–999).")
            return
        value = int(raw)
    elif field == "owner":
        if not _VALID_USERNAME_RE.match(raw):
            e_warn = tg_emoji("5211198457208926225", "⚠️")
            await message.answer(
                f"{e_warn}\u00A0 <b>Faqat @ bilan boshlanadigan Telegram username yozing!</b> (masalan: <code>@username</code>)"
            )
            return
        value = raw
    elif field.startswith("sec_"):
        acc = await db.get_account(account_id)
        if not acc or acc["seller_id"] != user.id:
            await state.clear()
            await message.answer("E'lon topilmadi.")
            return
        sections_map = _parse_rp_sections(acc.get("rp_info") or "")
        if raw in ("-", "yo'q", "yoq"):
            sections_map[field] = []
        else:
            items = _split_items_lines(raw)
            if not items:
                await message.answer("Kamida 1 ta nom yozing yoki tozalash uchun <code>-</code> yuboring.")
                return
            sections_map[field] = items
        db_field = "rp"
        value = _build_rp_info(sections_map)
    else:
        sanitized = raw.strip() if field == "desc" else sanitize_public_text(raw)
        if len(sanitized) < 2:
            await message.answer("Matn juda qisqa, qaytadan kiriting.")
            return
        value = sanitized[:800] if field == "desc" else sanitized[:300]

    ok = await db.update_seller_account_field(account_id, user.id, db_field, value)
    await state.clear()
    adm = await is_any_admin(user.id, config, db)

    if ok:
        e_ok = tg_emoji("5971815857997750999", "✅")
        await message.answer(
            f"{e_ok}\u00A0 E'lon <b>#{account_id}</b> yangilandi!",
            reply_markup=main_menu_kb(adm),
        )
        e_edit = tg_emoji("5433624716000668886", "✏️")
        await message.answer(
            f"{e_edit}\u00A0 <b>Akkaunt #{account_id} ni tahrirlash</b>\n\n"
            "Yana boshqa qismini o'zgartirmoqchimisiz?",
            reply_markup=edit_account_fields_kb(account_id),
        )
    else:
        await message.answer(
            "E'lonni yangilab bo'lmadi.",
            reply_markup=main_menu_kb(adm),
        )


async def _send_photo_editor(bot: Bot, chat_id: int, acc: dict) -> None:
    photos: list[str] = acc.get("photos", [])
    if len(photos) == 1:
        await bot.send_photo(chat_id=chat_id, photo=photos[0], caption="1-rasm")
    elif len(photos) >= 2:
        media = [
            InputMediaPhoto(media=fid, caption=f"{i + 1}-rasm" if i == 0 else None)
            for i, fid in enumerate(photos[:10])
        ]
        await bot.send_media_group(chat_id=chat_id, media=media)
    e_photo = tg_emoji("5438256705085400686", "🖼")
    await bot.send_message(
        chat_id=chat_id,
        text=(
            f"{e_photo}\u00A0 <b>Akkaunt #{acc['id']} rasmlari ({len(photos)}/10 ta):</b>\n\n"
            "O'chirmoqchi bo'lgan rasmni tanlang yoki yangi rasm qo'shing:"
        ),
        reply_markup=edit_photos_kb(acc["id"], len(photos)),
    )


@router.callback_query(F.data.startswith("my_photos:"))
async def edit_my_photos_open(
    callback: CallbackQuery, bot: Bot, db: Database
) -> None:
    user = callback.from_user
    if not user:
        return
    account_id = int(callback.data.split(":")[1])
    acc = await db.get_account(account_id)
    if not acc or acc["seller_id"] != user.id:
        await callback.answer("E'lon topilmadi.", show_alert=True)
        return
    await callback.answer()
    if callback.message:
        await _send_photo_editor(bot, callback.message.chat.id, acc)


@router.callback_query(F.data.startswith("my_pdel:"))
async def edit_my_photo_delete(
    callback: CallbackQuery, bot: Bot, db: Database
) -> None:
    user = callback.from_user
    if not user:
        return
    _, acc_id_str, idx_str = callback.data.split(":")
    account_id = int(acc_id_str)
    idx = int(idx_str)
    acc = await db.get_account(account_id)
    if not acc or acc["seller_id"] != user.id:
        await callback.answer("E'lon topilmadi.", show_alert=True)
        return
    photos: list[str] = list(acc.get("photos", []))
    if len(photos) <= 1:
        await callback.answer(
            "Kamida 1 ta rasm qolishi kerak! Avval yangi rasm qo'shing.",
            show_alert=True,
        )
        return
    if idx < 0 or idx >= len(photos):
        await callback.answer("Rasm topilmadi.", show_alert=True)
        return
    photos.pop(idx)
    await db.replace_account_photos(account_id, user.id, photos)
    await callback.answer(f"{idx + 1}-rasm o'chirildi ✅")
    updated = await db.get_account(account_id)
    if updated and callback.message:
        await _send_photo_editor(bot, callback.message.chat.id, updated)


@router.callback_query(F.data.startswith("my_padd:"))
async def edit_my_photo_add_start(
    callback: CallbackQuery, state: FSMContext, db: Database
) -> None:
    user = callback.from_user
    if not user:
        return
    account_id = int(callback.data.split(":")[1])
    acc = await db.get_account(account_id)
    if not acc or acc["seller_id"] != user.id:
        await callback.answer("E'lon topilmadi.", show_alert=True)
        return
    cur_photos: list[str] = list(acc.get("photos", []))
    if len(cur_photos) >= 10:
        await callback.answer("Maksimal 10 ta rasm yuklangan!", show_alert=True)
        return
    await state.set_state(SellStates.editing_add_photos)
    await state.update_data(edit_photo_account_id=account_id, edit_new_photos=cur_photos)
    if callback.message:
        await callback.message.answer(
            f"📷 <b>Akkaunt #{account_id} ga yangi rasm yuboring</b> "
            f"(hozir {len(cur_photos)}/10 ta, yana {10 - len(cur_photos)} ta qo'shish mumkin).\n"
            "Yuklab bo'lgach <b>«Rasmlar tugadi»</b> ni bosing:",
            reply_markup=photos_upload_kb(),
        )
    await callback.answer()


@router.message(SellStates.editing_add_photos, F.photo)
async def edit_my_photo_add_receive(
    message: Message, state: FSMContext
) -> None:
    user = message.from_user
    if not user or not message.photo:
        return
    file_id = message.photo[-1].file_id
    mg_id = message.media_group_id

    if mg_id:
        key = (user.id, mg_id)
        is_first = key not in _ALBUM_BUFFER
        _ALBUM_BUFFER.setdefault(key, []).append(file_id)
        if not is_first:
            return
        await asyncio.sleep(0.9)
        batch = _ALBUM_BUFFER.pop(key, [])
    else:
        batch = [file_id]

    lock = _ALBUM_LOCKS.setdefault(user.id, asyncio.Lock())
    async with lock:
        data = await state.get_data()
        photos: list[str] = list(data.get("edit_new_photos", []))
        for fid in batch:
            if len(photos) < 10:
                photos.append(fid)
        await state.update_data(edit_new_photos=photos)
        await message.answer(
            f"📷 Jami <b>{len(photos)}/10 ta</b> rasm. Yana yuboring yoki <b>«Rasmlar tugadi»</b> ni bosing:",
            reply_markup=photos_upload_kb(),
        )


@router.message(
    SellStates.editing_add_photos,
    F.text.in_({"Rasmlar tugadi", "✅ Rasmlar tugadi"}),
)
async def edit_my_photo_add_done(
    message: Message, state: FSMContext, db: Database, config: Config
) -> None:
    user = message.from_user
    if not user:
        return
    data = await state.get_data()
    account_id = int(data.get("edit_photo_account_id", 0))
    photos: list[str] = list(data.get("edit_new_photos", []))
    await state.clear()
    adm = await is_any_admin(user.id, config, db)

    if not photos or not account_id:
        await message.answer("Rasm saqlanmadi.", reply_markup=main_menu_kb(adm))
        return

    await db.replace_account_photos(account_id, user.id, photos)
    e_ok = tg_emoji("5971815857997750999", "✅")
    await message.answer(
        f"{e_ok}\u00A0 Akkaunt <b>#{account_id}</b> rasmlari yangilandi ({len(photos)} ta)!",
        reply_markup=main_menu_kb(adm),
    )
    e_edit = tg_emoji("5433624716000668886", "✏️")
    await message.answer(
        f"{e_edit}\u00A0 <b>Akkaunt #{account_id} ni tahrirlash</b>",
        reply_markup=edit_account_fields_kb(account_id),
    )
