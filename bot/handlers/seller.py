from __future__ import annotations

import asyncio
import html
import re
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InputMediaPhoto, Message

from bot.config import Config
from bot.db import Database
from bot.keyboards import (
    cancel_kb,
    edit_account_fields_kb,
    main_menu_kb,
    moderation_kb,
    my_listings_kb,
    photos_upload_kb,
    skip_or_cancel_kb,
)
from bot.utils import (
    format_account_caption,
    format_price_uzs,
    is_any_admin,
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


@router.message(F.text.in_({"Akkaunt sotish", "💰 Akkaunt sotish"}))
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

    active_cnt = await db.count_seller_active_accounts(user.id)
    if active_cnt >= MAX_ACTIVE_ACCOUNTS_PER_SELLER:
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

    await state.set_state(SellStates.waiting_price)
    e_price = tg_emoji("5409048419211682843", "💵")
    await message.answer(
        f"{e_price} <b>2-qadam: Akkaunt narxini UZS so'mda kiriting (faqat raqam).</b>\nMasalan: <code>250000</code>",
        reply_markup=cancel_kb(),
    )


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
        f"{e_rp}\u00A0 <b>5-qadam: Prokachka / RP sonini kiriting</b> (masalan: <code>43</code>, yo'q bo'lsa <code>0</code>):"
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
    e_ok = tg_emoji("5971815857997750999", "✅")
    if mode == "auto":
        await message.answer(
            f"{e_ok}\u00A0 <b>E'loningiz #{account_id} muvaffaqiyatli joylandi va katalogga chiqdi!</b>",
            reply_markup=main_menu_kb(adm),
        )
        return

    await message.answer(
        f"⏳\u00A0 <b>E'loningiz #{account_id} adminga tekshiruvga yuborildi!</b>\n"
        "Admin tasdiqlaganidan so'ng katalogga chiqadi.",
        reply_markup=main_menu_kb(adm),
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


@router.message(F.text.in_({"Mening e'lonlarim", "📦 Mening e'lonlarim"}))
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

    prompts = {
        "price": "Yangi narxni UZS so'mda kiriting (masalan: 250000):",
        "level": "Yangi darajani (LVL) kiriting (1–150):",
        "rp": "Yangi RP / Skinlar ma'lumotini yozing:",
        "links": "Yangi ulangan tarmoqlarni yozing:",
        "desc": "Yangi tavsifni yozing:",
    }
    await state.set_state(SellStates.editing_field)
    await state.update_data(edit_account_id=account_id, edit_field=field)
    if callback.message:
        e_edit = tg_emoji("5433624716000668886", "✏️")
        await message.answer(
            f"{e_edit}\u00A0 <b>#{account_id}:</b> {prompts.get(field, 'Yangi qiymatni kiriting:')}",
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
    account_id = data.get("edit_account_id")
    field = data.get("edit_field")
    raw = (message.text or "").strip()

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
    else:
        sanitized = raw.strip() if field == "desc" else sanitize_public_text(raw)
        if len(sanitized) < 2:
            await message.answer("Matn juda qisqa, qaytadan kiriting.")
            return
        value = sanitized[:800] if field == "desc" else sanitized[:300]

    ok = await db.update_seller_account_field(int(account_id), user.id, str(field), value)
    await state.clear()
    adm = await is_any_admin(user.id, config, db)

    if ok:
        e_ok = tg_emoji("5971815857997750999", "✅")
        await message.answer(
            f"{e_ok}\u00A0 E'lon <b>#{account_id}</b> yangilandi!",
            reply_markup=main_menu_kb(adm),
        )
        accounts = await db.list_seller_accounts(user.id)
        if accounts:
            await message.answer(
                _build_my_listings_text(accounts),
                reply_markup=my_listings_kb(accounts),
            )
    else:
        await message.answer(
            "E'lonni yangilab bo'lmadi.",
            reply_markup=main_menu_kb(adm),
        )
