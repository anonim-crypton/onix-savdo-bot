from __future__ import annotations

import calendar
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from bot.utils import format_price_uzs


def main_menu_kb(
    is_adm: bool = False,
    is_helper: bool = False,
    topup_enabled: bool = True,
    is_own: bool = False,
) -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardBuilder()
    if is_own:
        kb.row(
            KeyboardButton(
                text="Akkaunt sotib olish",
                style="success",
                icon_custom_emoji_id="5431898225047026767",
            ),
        )
        kb.row(
            KeyboardButton(
                text="Admin panel",
                style="danger",
                icon_custom_emoji_id="5211080779399980763",
            )
        )
        return kb.as_markup(resize_keyboard=True)
    if is_helper:
        kb.row(
            KeyboardButton(
                text="Zakazlar",
                style="primary",
                icon_custom_emoji_id="5983591923883972553",
            ),
            KeyboardButton(
                text="E'lon joylash",
                style="success",
                icon_custom_emoji_id="5434151601113705962",
            ),
        )
        row2 = [
            KeyboardButton(
                text="Joylangan e'lonlarim",
                style="primary",
                icon_custom_emoji_id="5434124787632877388",
            )
        ]
        if topup_enabled:
            row2.append(
                KeyboardButton(
                    text="Hisob to'ldirish",
                    style="success",
                    icon_custom_emoji_id="5409048419211682843",
                )
            )
        kb.row(*row2)
        kb.row(
            KeyboardButton(
                text="Admin panel",
                style="danger",
                icon_custom_emoji_id="5211080779399980763",
            )
        )
        return kb.as_markup(resize_keyboard=True)

    kb.row(
        KeyboardButton(
            text="Akkaunt sotib olish",
            style="success",
            icon_custom_emoji_id="5431898225047026767",
        ),
        KeyboardButton(
            text="Akkaunt sotish",
            style="danger",
            icon_custom_emoji_id="5434151601113705962",
        ),
    )
    if is_adm:
        kb.row(
            KeyboardButton(
                text="Mening e'lonlarim",
                style="primary",
                icon_custom_emoji_id="5434124787632877388",
            ),
            KeyboardButton(
                text="Yordam",
                style="primary",
                icon_custom_emoji_id="5974259690094206575",
            ),
        )
        kb.row(
            KeyboardButton(
                text="Admin panel",
                style="danger",
                icon_custom_emoji_id="5211080779399980763",
            )
        )
    else:
        kb.row(
            KeyboardButton(
                text="Yordam",
                style="primary",
                icon_custom_emoji_id="5974259690094206575",
            ),
        )
    return kb.as_markup(resize_keyboard=True)


def choose_helper_admin_kb(admins: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for a in admins:
        name = (
            f"@{a['username']}"
            if a.get("username")
            else (a.get("full_name") or f"Admin {a['user_id']}")
        )
        grp = a.get("group_name")
        btn_text = f"{grp} | {name}" if grp else name
        kb.row(
            InlineKeyboardButton(
                text=btn_text[:48],
                callback_data=f"sell_adm:{a['user_id']}",
                style="primary",
                icon_custom_emoji_id="5972291697424473566",
            )
        )
    return kb.as_markup()


def helper_zakaz_contact_kb(
    user_id: int, username: str | None, req_id: int | None = None
) -> InlineKeyboardMarkup:
    url = f"https://t.me/{username}" if username else f"tg://user?id={user_id}"
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text="Xaridorga yozish",
                url=url,
                style="success",
                icon_custom_emoji_id="5402612462258268459",
            )
        ]
    ]
    if req_id is not None:
        rows.append(
            [
                InlineKeyboardButton(
                    text="Yopish",
                    callback_data=f"sr_close:{req_id}",
                    style="danger",
                    icon_custom_emoji_id="5971958979192962630",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text="Bekor qilish",
                    style="danger",
                    icon_custom_emoji_id="5971958979192962630",
                )
            ]
        ],
        resize_keyboard=True,
    )


def photos_upload_kb(count: int) -> ReplyKeyboardMarkup:
    rows = []
    if count > 0:
        rows.append(
            [
                KeyboardButton(
                    text=f"Rasmlar tugadi ({count} ta)",
                    style="success",
                    icon_custom_emoji_id="5974587847070457906",
                )
            ]
        )
    rows.append(
        [
            KeyboardButton(
                text="Bekor qilish",
                style="danger",
                icon_custom_emoji_id="5971958979192962630",
            )
        ]
    )
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def skip_or_cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text="O'tkazib yuborish",
                    style="primary",
                    icon_custom_emoji_id="5972181638887513495",
                )
            ],
            [
                KeyboardButton(
                    text="Bekor qilish",
                    style="danger",
                    icon_custom_emoji_id="5971958979192962630",
                )
            ],
        ],
        resize_keyboard=True,
    )


def budget_filter_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="(100-300) UZS",
            callback_data="filter:0:300000",
            style="success",
            icon_custom_emoji_id="5409048419211682843",
        ),
        InlineKeyboardButton(
            text="(300-700) UZS",
            callback_data="filter:300000:700000",
            style="success",
            icon_custom_emoji_id="5409048419211682843",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="(700-1.5M) UZS",
            callback_data="filter:700000:1500000",
            style="success",
            icon_custom_emoji_id="5409048419211682843",
        ),
        InlineKeyboardButton(
            text="(1.5M-3M) UZS",
            callback_data="filter:1500000:3000000",
            style="success",
            icon_custom_emoji_id="5409048419211682843",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="(3M-5M) UZS",
            callback_data="filter:3000000:5000000",
            style="success",
            icon_custom_emoji_id="5409048419211682843",
        ),
        InlineKeyboardButton(
            text="(5M+) UZS",
            callback_data="filter:5000000:999999999",
            style="success",
            icon_custom_emoji_id="5409048419211682843",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="Kalit so'z bilan qidirish",
            callback_data="filter:kw",
            style="primary",
            icon_custom_emoji_id="5402277858536106240",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="Barcha akkauntlar",
            callback_data="filter:0:999999999",
            style="primary",
            icon_custom_emoji_id="5789437115519471340",
        ),
    )
    return kb.as_markup()


def buyer_carousel_kb(
    acc_idx: int,
    total_accs: int,
    account_id: int,
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()

    # 1-qator: Akkauntlar orasida o'tish (e'lon 1 ta bo'lsa ham ko'rinadi)
    if total_accs >= 1:
        prev_a = (acc_idx - 1) % total_accs
        next_a = (acc_idx + 1) % total_accs
        kb.row(
            InlineKeyboardButton(
                text="Oldingi",
                callback_data=f"b_nav:{prev_a}",
                style="primary",
                icon_custom_emoji_id="5971875759906626201",
            ),
            InlineKeyboardButton(
                text=f"{acc_idx + 1}/{total_accs}",
                callback_data="noop",
                style="primary",
            ),
            InlineKeyboardButton(
                text="Keyingi",
                callback_data=f"b_nav:{next_a}",
                style="primary",
                icon_custom_emoji_id="5972181638887513495",
            ),
        )

    # 2-qator: Smena uchun
    kb.row(
        InlineKeyboardButton(
            text="Smena uchun",
            callback_data=f"b_buy:{account_id}",
            style="success",
            icon_custom_emoji_id="5974587847070457906",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="Byudjetni o'zgartirish",
            callback_data="b_filter",
            style="primary",
            icon_custom_emoji_id="5972335128133772846",
        ),
    )
    return kb.as_markup()


def moderation_kb(account_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="Tasdiqlash",
            callback_data=f"mod_ok:{account_id}",
            style="success",
            icon_custom_emoji_id="5404637341769839442",
        ),
        InlineKeyboardButton(
            text="Rad etish",
            callback_data=f"mod_no:{account_id}",
            style="danger",
            icon_custom_emoji_id="5971958979192962630",
        ),
    )
    return kb.as_markup()


def deal_claim_kb(deal_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Buyurtmani olish (Band qilish)",
                    callback_data=f"deal_claim:{deal_id}",
                    style="success",
                    icon_custom_emoji_id="5434151601113705962",
                )
            ]
        ]
    )


def deal_claimed_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Band qilindi",
                    callback_data="noop",
                    style="danger",
                    icon_custom_emoji_id="5404628270798910076",
                )
            ]
        ]
    )


def deal_manage_kb(deal_id: int, total_fee: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Smena tugadi",
                    callback_data=f"deal_done:{deal_id}",
                    style="success",
                    icon_custom_emoji_id="5971815857997750999",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Bekor qilindi",
                    callback_data=f"deal_cancel:{deal_id}",
                    style="danger",
                    icon_custom_emoji_id="5971958979192962630",
                )
            ],
        ]
    )


def my_listings_kb(accounts: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for idx, acc in enumerate(accounts[:7], start=1):
        kb.row(
            InlineKeyboardButton(
                text=f"{idx}. Rasmlarni ko'rish (#{acc['id']})",
                callback_data=f"my_view:{acc['id']}",
                style="primary",
                icon_custom_emoji_id="5971957540378910955",
            )
        )
        if acc["status"] == "sold":
            continue
        kb.row(
            InlineKeyboardButton(
                text=f"Tahrirlash (#{acc['id']})",
                callback_data=f"my_edit:{acc['id']}",
                style="primary",
                icon_custom_emoji_id="5433624716000668886",
            ),
            InlineKeyboardButton(
                text=f"O'chirish (#{acc['id']})",
                callback_data=f"my_del:{acc['id']}",
                style="danger",
                icon_custom_emoji_id="5974547070650948587",
            ),
        )
    return kb.as_markup()


def edit_account_fields_kb(account_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="Narx",
            callback_data=f"my_ef:{account_id}:price",
            style="success",
            icon_custom_emoji_id="5409048419211682843",
        ),
        InlineKeyboardButton(
            text="LVL",
            callback_data=f"my_ef:{account_id}:level",
            style="primary",
            icon_custom_emoji_id="5273766875057104174",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="Kolleksiya",
            callback_data=f"my_ef:{account_id}:collection",
            style="primary",
            icon_custom_emoji_id="5974263637169152381",
        ),
        InlineKeyboardButton(
            text="RP",
            callback_data=f"my_ef:{account_id}:rp_num",
            style="primary",
            icon_custom_emoji_id="5375050398694388933",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="Qurollar",
            callback_data=f"my_ef:{account_id}:sec_guns",
            style="primary",
            icon_custom_emoji_id="5226825352118021681",
        ),
        InlineKeyboardButton(
            text="X-Suitlar",
            callback_data=f"my_ef:{account_id}:sec_xsuits",
            style="primary",
            icon_custom_emoji_id="5226819163070151475",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="Mifik kiyimlar",
            callback_data=f"my_ef:{account_id}:sec_mythics",
            style="primary",
            icon_custom_emoji_id="5373027718206089176",
        ),
        InlineKeyboardButton(
            text="Super Car",
            callback_data=f"my_ef:{account_id}:sec_supercars",
            style="primary",
            icon_custom_emoji_id="5204041461145823165",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="Qo'shimcha",
            callback_data=f"my_ef:{account_id}:sec_extra",
            style="primary",
            icon_custom_emoji_id="5339237110249430878",
        ),
        InlineKeyboardButton(
            text="Ulangan tarmoqlar",
            callback_data=f"my_ef:{account_id}:links",
            style="primary",
            icon_custom_emoji_id="6276229331618372151",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="Joylovchi",
            callback_data=f"my_ef:{account_id}:owner",
            style="primary",
            icon_custom_emoji_id="5404630293728503436",
        ),
        InlineKeyboardButton(
            text="Tavsif",
            callback_data=f"my_ef:{account_id}:desc",
            style="primary",
            icon_custom_emoji_id="5438598588777130209",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="Rasmlarni almashtirish",
            callback_data=f"my_photos:{account_id}",
            style="success",
            icon_custom_emoji_id="5438256705085400686",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="Orqaga",
            callback_data="my_list_back",
            style="primary",
            icon_custom_emoji_id="5971875759906626201",
        )
    )
    return kb.as_markup()


def edit_photos_kb(account_id: int, photo_count: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    del_row: list[InlineKeyboardButton] = []
    for idx in range(photo_count):
        del_row.append(
            InlineKeyboardButton(
                text=f"{idx + 1}-rasmni o'chirish",
                callback_data=f"my_pdel:{account_id}:{idx}",
                style="danger",
                icon_custom_emoji_id="5974547070650948587",
            )
        )
        if len(del_row) == 2:
            kb.row(*del_row)
            del_row = []
    if del_row:
        kb.row(*del_row)
    if photo_count < 10:
        kb.row(
            InlineKeyboardButton(
                text="Yangi rasm qo'shish",
                callback_data=f"my_padd:{account_id}",
                style="success",
                icon_custom_emoji_id="5433930672290967521",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text="Orqaga",
            callback_data=f"my_edit:{account_id}",
            style="primary",
            icon_custom_emoji_id="5971875759906626201",
        )
    )
    return kb.as_markup()


def admin_panel_kb(is_super: bool, is_own: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    second_top_btn = (
        InlineKeyboardButton(
            text="Server holati",
            callback_data="own:server",
            style="primary",
            icon_custom_emoji_id="5404767187221131509",
        )
        if is_own
        else InlineKeyboardButton(
            text="Sotgan akkauntlarim",
            callback_data="adm:my_sold",
            style="success",
            icon_custom_emoji_id="5971815857997750999",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="Mening bitimlarim",
            callback_data="adm:my_deals",
            style="primary",
            icon_custom_emoji_id="5983591923883972553",
        ),
        second_top_btn,
    )
    if is_super:
        kb.row(
            InlineKeyboardButton(
                text="Foydalanuvchilar",
                callback_data="u_page:0",
                style="primary",
                icon_custom_emoji_id="5972291697424473566",
            ),
            InlineKeyboardButton(
                text="Yordamchi adminlar",
                callback_data="adm:helpers",
                style="primary",
                icon_custom_emoji_id="5433714150104671547",
            ),
        )
        kb.row(
            InlineKeyboardButton(
                text="Statistika",
                callback_data="adm:stats",
                style="primary",
                icon_custom_emoji_id="5404767187221131509",
            ),
            InlineKeyboardButton(
                text="Majburiy obuna",
                callback_data="adm:channels",
                style="primary",
                icon_custom_emoji_id="5433930672290967521",
            ),
        )
        kb.row(
            InlineKeyboardButton(
                text="Yangilik / Xabar yuborish",
                callback_data="adm:broadcast",
                style="success",
                icon_custom_emoji_id="5434124787632877388",
            ),
            InlineKeyboardButton(
                text="Tasdiqlangan e'lonlar",
                callback_data="adm_appr:0",
                style="primary",
                icon_custom_emoji_id="5404637341769839442",
            ),
        )
        kb.row(
            InlineKeyboardButton(
                text="E'lon tasdiqlash",
                callback_data="app_mode:open",
                style="primary",
                icon_custom_emoji_id="5983114499614315995",
            ),
        )
        kb.row(
            InlineKeyboardButton(
                text="Userbotni ulash",
                callback_data="ub:open",
                style="primary",
                icon_custom_emoji_id="5433714150104671547",
            ),
            InlineKeyboardButton(
                text="To'lov sozlamalari",
                callback_data="pay_cfg:open",
                style="primary",
                icon_custom_emoji_id="5409048419211682843",
            ),
        )
    if is_own:
        kb.row(
            InlineKeyboardButton(
                text="Faol e'lonlar",
                callback_data="own_acc:approved:0",
                style="primary",
                icon_custom_emoji_id="5465645565503123133",
            ),
            InlineKeyboardButton(
                text="Yakunlangan zakazlar",
                callback_data="own_deal:completed:0",
                style="primary",
                icon_custom_emoji_id="5971815857997750999",
            ),
        )
        kb.row(
            InlineKeyboardButton(
                text="Rad etilgan / Yakunlanmagan",
                callback_data="own_deal:unfinished:0",
                style="danger",
                icon_custom_emoji_id="5402480696956595387",
            ),
        )
        kb.row(
            InlineKeyboardButton(
                text="Database Backup (Kalendar)",
                callback_data="bk:open",
                style="success",
                icon_custom_emoji_id="5434124787632877388",
            ),
            InlineKeyboardButton(
                text="Texnik ish",
                callback_data="mnt:open",
                style="danger",
                icon_custom_emoji_id="5972220186218995202",
            ),
        )
    return kb.as_markup()


def userbot_menu_kb(connected: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if connected:
        kb.row(
            InlineKeyboardButton(
                text="Uzish",
                callback_data="ub:disconnect",
                style="danger",
                icon_custom_emoji_id="5971958979192962630",
            )
        )
    else:
        kb.row(
            InlineKeyboardButton(
                text="Telegram hisobini ulash",
                callback_data="ub:connect",
                style="success",
                icon_custom_emoji_id="5404637341769839442",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text="Admin panel",
            callback_data="adm:home",
            style="primary",
            icon_custom_emoji_id="5433866226306692071",
        )
    )
    return kb.as_markup()


def payment_settings_kb(topup_enabled: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="E'lon narxini o'zgartirish",
            callback_data="pay_cfg:fee",
            style="primary",
            icon_custom_emoji_id="5409048419211682843",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="Uzcard karta",
            callback_data="pay_cfg:card:uzcard",
            style="primary",
            icon_custom_emoji_id="5434124787632877388",
        ),
        InlineKeyboardButton(
            text="Humo karta",
            callback_data="pay_cfg:card:humo",
            style="primary",
            icon_custom_emoji_id="5434124787632877388",
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="Hisob to'ldirishni o'chirish" if topup_enabled else "Hisob to'ldirishni yoqish",
            callback_data=f"pay_cfg:toggle:{0 if topup_enabled else 1}",
            style="danger" if topup_enabled else "success",
            icon_custom_emoji_id="5971958979192962630" if topup_enabled else "5404637341769839442",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="Admin panel",
            callback_data="adm:home",
            style="primary",
            icon_custom_emoji_id="5433866226306692071",
        )
    )
    return kb.as_markup()


def approval_mode_kb(mode: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text="Avtomatik tasdiqlash",
            callback_data="app_mode:set:auto",
            style="success" if mode == "auto" else "primary",
            icon_custom_emoji_id="5972216342223264916",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="Qo'lda tasdiqlash",
            callback_data="app_mode:set:manual",
            style="success" if mode == "manual" else "primary",
            icon_custom_emoji_id="5983114499614315995",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="Admin panel",
            callback_data="adm:home",
            style="primary",
            icon_custom_emoji_id="5433866226306692071",
        )
    )
    return kb.as_markup()


def approved_accounts_list_kb(
    rows: list[dict], page: int, total_pages: int
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for r in rows:
        adm_label = (
            f"@{r['admin_username']}"
            if r.get("admin_username")
            else (r.get("admin_name") or f"ID {r.get('moderated_by')}")
        )
        kb.row(
            InlineKeyboardButton(
                text=f"#{r['id']} ({format_price_uzs(r['price_usd'])}) — {adm_label}",
                callback_data=f"adm_appr_v:{r['id']}:{page}",
                style="primary",
                icon_custom_emoji_id="5465645565503123133",
            )
        )
    if total_pages > 1:
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(
                InlineKeyboardButton(
                    text="Oldingi",
                    callback_data=f"adm_appr:{page - 1}",
                    style="primary",
                    icon_custom_emoji_id="5971875759906626201",
                )
            )
        nav.append(
            InlineKeyboardButton(
                text=f"{page + 1}/{total_pages}",
                callback_data="noop",
                style="primary",
            )
        )
        if page + 1 < total_pages:
            nav.append(
                InlineKeyboardButton(
                    text="Keyingi",
                    callback_data=f"adm_appr:{page + 1}",
                    style="primary",
                    icon_custom_emoji_id="5972181638887513495",
                )
            )
        kb.row(*nav)
    kb.row(
        InlineKeyboardButton(
            text="Admin panel",
            callback_data="adm:home",
            style="primary",
            icon_custom_emoji_id="5433866226306692071",
        )
    )
    return kb.as_markup()


def approved_account_back_kb(page: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Ro'yxatga qaytish",
                    callback_data=f"adm_appr:{page}",
                    style="primary",
                    icon_custom_emoji_id="5433866226306692071",
                )
            ]
        ]
    )


def owner_list_nav_kb(prefix: str, page: int, total_pages: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if total_pages > 1:
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(
                InlineKeyboardButton(
                    text="Oldingi",
                    callback_data=f"{prefix}:{page - 1}",
                    style="primary",
                    icon_custom_emoji_id="5971875759906626201",
                )
            )
        nav.append(
            InlineKeyboardButton(
                text=f"{page + 1}/{total_pages}",
                callback_data="noop",
                style="primary",
            )
        )
        if page + 1 < total_pages:
            nav.append(
                InlineKeyboardButton(
                    text="Keyingi",
                    callback_data=f"{prefix}:{page + 1}",
                    style="primary",
                    icon_custom_emoji_id="5972181638887513495",
                )
            )
        kb.row(*nav)
    kb.row(
        InlineKeyboardButton(
            text="Admin panel",
            callback_data="adm:home",
            style="primary",
            icon_custom_emoji_id="5433866226306692071",
        )
    )
    return kb.as_markup()


def maintenance_menu_kb(enabled: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if enabled:
        kb.row(
            InlineKeyboardButton(
                text="O'chirish",
                callback_data="mnt:off",
                style="danger",
                icon_custom_emoji_id="5971958979192962630",
            )
        )
    else:
        kb.row(
            InlineKeyboardButton(
                text="Yoqish",
                callback_data="mnt:on",
                style="success",
                icon_custom_emoji_id="5852565159016417673",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text="Admin panel",
            callback_data="adm:home",
            style="primary",
            icon_custom_emoji_id="5433866226306692071",
        )
    )
    return kb.as_markup()


def maintenance_text_choice_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Default xabarni yuborish",
                    callback_data="mnt:use_default",
                    style="success",
                    icon_custom_emoji_id="5404637341769839442",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Qo'lda xabar kiritish",
                    callback_data="mnt:custom_text",
                    style="primary",
                    icon_custom_emoji_id="5433624716000668886",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Orqaga",
                    callback_data="mnt:open",
                    style="primary",
                    icon_custom_emoji_id="5971875759906626201",
                )
            ],
        ]
    )


_UZ_MONTHS = [
    "",
    "Yanvar",
    "Fevral",
    "Mart",
    "Aprel",
    "May",
    "Iyun",
    "Iyul",
    "Avgust",
    "Sentabr",
    "Oktabr",
    "Noyabr",
    "Dekabr",
]


_CAL_DIGIT_EMOJI_IDS = {
    "0": "5390989804013886505",
    "1": "5388698417486635644",
    "2": "5389082529296818078",
    "3": "5391259820017852273",
    "4": "5388592421988737192",
    "5": "5388728619696660710",
    "6": "5388569564172788588",
    "7": "5388951747542655425",
    "8": "5388997965685727221",
    "9": "5388977684850156721",
}


def backup_calendar_kb(
    year: int, month: int, backup_dates: set[str]
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    prev_y, prev_m = (year - 1, 12) if month == 1 else (year, month - 1)
    next_y, next_m = (year + 1, 1) if month == 12 else (year, month + 1)

    kb.row(
        InlineKeyboardButton(
            text="Oldingi",
            callback_data=f"bk_cal:{prev_y}:{prev_m}",
            style="primary",
            icon_custom_emoji_id="5971875759906626201",
        ),
        InlineKeyboardButton(
            text=f"{_UZ_MONTHS[month]} {year}",
            callback_data="noop",
            style="primary",
        ),
        InlineKeyboardButton(
            text="Keyingi",
            callback_data=f"bk_cal:{next_y}:{next_m}",
            style="primary",
            icon_custom_emoji_id="5972181638887513495",
        ),
    )

    _, num_days = calendar.monthrange(year, month)
    days_row = []
    for day in range(1, num_days + 1):
        date_str = f"{year:04d}-{month:02d}-{day:02d}"
        if date_str in backup_dates:
            days_row.append(
                InlineKeyboardButton(
                    text=f"{day}",
                    callback_data=f"bk_dl:{date_str}",
                    style="success",
                    icon_custom_emoji_id="5388863653468449825",
                )
            )
        else:
            days_row.append(
                InlineKeyboardButton(
                    text=f"{day}",
                    callback_data=f"bk_none:{date_str}",
                    style="primary",
                )
            )
        if len(days_row) == 7:
            kb.row(*days_row)
            days_row = []
    if days_row:
        kb.row(*days_row)

    kb.row(
        InlineKeyboardButton(
            text="Backup .db faylni yuklab olish",
            callback_data=f"bk_now:{year}:{month}",
            style="primary",
            icon_custom_emoji_id="5971952742900441015",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="Admin panel",
            callback_data="adm:home",
            style="primary",
            icon_custom_emoji_id="5433866226306692071",
        )
    )
    return kb.as_markup()


def force_sub_kb(channels: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for ch in channels:
        kb.row(
            InlineKeyboardButton(
                text=ch["title"],
                url=ch["invite_link"],
                style="primary",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text="Tasdiqlash",
            callback_data="check_sub",
            style="success",
            icon_custom_emoji_id="5404637341769839442",
        )
    )
    return kb.as_markup()


def channels_manage_kb(channels: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for ch in channels:
        kb.row(
            InlineKeyboardButton(text=ch["title"][:32], url=ch["invite_link"], style="primary"),
            InlineKeyboardButton(
                text="O'chirish",
                callback_data=f"ch_del:{ch['chat_id']}",
                style="danger",
                icon_custom_emoji_id="5974547070650948587",
            ),
        )
    kb.row(
        InlineKeyboardButton(
            text="Qo'shish",
            callback_data="ch_add",
            style="success",
            icon_custom_emoji_id="5433930672290967521",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="Admin panel",
            callback_data="adm:home",
            style="primary",
            icon_custom_emoji_id="5433866226306692071",
        )
    )
    return kb.as_markup()


def channel_confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Tasdiqlash",
                    callback_data="ch_add_confirm",
                    style="success",
                    icon_custom_emoji_id="5404637341769839442",
                ),
                InlineKeyboardButton(
                    text="Bekor qilish",
                    callback_data="adm:channels",
                    style="danger",
                    icon_custom_emoji_id="5971958979192962630",
                ),
            ]
        ]
    )


def broadcast_buttons_step_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Tugmasiz davom etish",
                    callback_data="bc:skip_btns",
                    style="primary",
                    icon_custom_emoji_id="5972181638887513495",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Bekor qilish",
                    callback_data="adm:home",
                    style="danger",
                    icon_custom_emoji_id="5971958979192962630",
                )
            ],
        ]
    )


def broadcast_confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Hammaga yuborish",
                    callback_data="bc:send",
                    style="success",
                    icon_custom_emoji_id="5404637341769839442",
                ),
                InlineKeyboardButton(
                    text="Bekor qilish",
                    callback_data="adm:home",
                    style="danger",
                    icon_custom_emoji_id="5971958979192962630",
                ),
            ]
        ]
    )


def build_custom_url_kb(
    buttons: list[tuple[str, str]] | list[tuple[str, str, str | None]] | list[list[Any]]
) -> InlineKeyboardMarkup | None:
    if not buttons:
        return None
    rows: list[list[InlineKeyboardButton]] = []
    for item in buttons:
        if len(item) >= 3:
            label, url, emoji_id = item[0], item[1], item[2]
        else:
            label, url = item[0], item[1]
            emoji_id = None
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    url=url,
                    style="success",
                    icon_custom_emoji_id=emoji_id if emoji_id else None,
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def support_type_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Bot bo'yicha muammo",
                    callback_data="supp_type:bot",
                    style="primary",
                    icon_custom_emoji_id="5404557837630223195",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Akkaunt bo'yicha muammo",
                    callback_data="supp_type:account",
                    style="primary",
                    icon_custom_emoji_id="5404557837630223195",
                )
            ],
        ]
    )


def support_ticket_actions_kb(ticket_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Javob berish",
                    callback_data=f"supp_reply:{ticket_id}",
                    style="success",
                    icon_custom_emoji_id="5402612462258268459",
                ),
                InlineKeyboardButton(
                    text="Rad etish",
                    callback_data=f"supp_reject:{ticket_id}",
                    style="danger",
                    icon_custom_emoji_id="5971877739886549978",
                ),
            ]
        ]
    )


def admin_sold_accounts_kb(sold_list: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for s in sold_list[:15]:
        kb.row(
            InlineKeyboardButton(
                text=f"Akkaunt #{s['account_id']} ({format_price_uzs(s['price_usd'])} | {s['level']} LVL)",
                callback_data=f"adm_sold_view:{s['account_id']}",
                style="success",
                icon_custom_emoji_id="5465645565503123133",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text="Admin panel",
            callback_data="adm:home",
            style="primary",
            icon_custom_emoji_id="5433866226306692071",
        )
    )
    return kb.as_markup()


def users_list_kb(
    users: list[dict], page: int, total_pages: int
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for u in users:
        uname = f"@{u['username']}" if u.get("username") else u["full_name"]
        label = f"{uname} (ID:{u['user_id']}) | {u['accounts_cnt']} e'lon"
        btn_kwargs: dict = {
            "text": label[:60],
            "callback_data": f"u_view:{u['user_id']}:{page}",
            "icon_custom_emoji_id": (
                "5404389655300842060" if u["is_banned"] else "5972291697424473566"
            ),
        }
        btn_kwargs["style"] = "danger" if u["is_banned"] else "primary"
        kb.row(InlineKeyboardButton(**btn_kwargs))
    nav = []
    if page > 0:
        nav.append(
            InlineKeyboardButton(
                text="Oldingi",
                callback_data=f"u_page:{page - 1}",
                style="primary",
                icon_custom_emoji_id="5971875759906626201",
            )
        )
    if total_pages > 1:
        nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="noop", style="primary"))
    if page + 1 < total_pages:
        nav.append(
            InlineKeyboardButton(
                text="Keyingi",
                callback_data=f"u_page:{page + 1}",
                style="primary",
                icon_custom_emoji_id="5972181638887513495",
            )
        )
    if nav:
        kb.row(*nav)
    kb.row(
        InlineKeyboardButton(
            text="Admin panel",
            callback_data="adm:home",
            style="primary",
            icon_custom_emoji_id="5433866226306692071",
        )
    )
    return kb.as_markup()


def user_detail_kb(
    user_id: int, is_banned: bool, accounts: list[dict], back_page: int
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if is_banned:
        kb.row(
            InlineKeyboardButton(
                text="Blokdan chiqarish",
                callback_data=f"u_ban:{user_id}:0:{back_page}",
                style="success",
                icon_custom_emoji_id="5402418754938254377",
            )
        )
    else:
        kb.row(
            InlineKeyboardButton(
                text="Botdan bloklash",
                callback_data=f"u_ban:{user_id}:1:{back_page}",
                style="danger",
                icon_custom_emoji_id="5404389655300842060",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text="Habar yuborish",
            callback_data=f"u_msg:{user_id}:{back_page}",
            style="primary",
            icon_custom_emoji_id="5402612462258268459",
        )
    )
    for acc in accounts[:10]:
        photos_cnt = len(acc.get("photos", []))
        kb.row(
            InlineKeyboardButton(
                text=f"Akkaunt #{acc['id']} ({format_price_uzs(acc['price_usd'])}, {photos_cnt} rasm) [{acc['status']}]",
                callback_data=f"u_acc:{acc['id']}:0:{user_id}:{back_page}",
                style="primary",
                icon_custom_emoji_id="5972291697424473566",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text="Ro'yxatga qaytish",
            callback_data=f"u_page:{back_page}",
            style="primary",
            icon_custom_emoji_id="5433866226306692071",
        )
    )
    return kb.as_markup()


def user_account_photos_kb(
    account_id: int,
    user_id: int,
    back_page: int,
    status: str = "approved",
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    ctrl_row = []
    if status == "approved":
        ctrl_row.append(
            InlineKeyboardButton(
                text="Yashirish",
                callback_data=f"sa_hide:{account_id}:1:{user_id}:{back_page}",
                style="primary",
                icon_custom_emoji_id="5404676700850137007",
            )
        )
    elif status == "hidden":
        ctrl_row.append(
            InlineKeyboardButton(
                text="Ochish",
                callback_data=f"sa_hide:{account_id}:0:{user_id}:{back_page}",
                style="success",
                icon_custom_emoji_id="5971993132772892584",
            )
        )
    ctrl_row.append(
        InlineKeyboardButton(
            text="O'chirish",
            callback_data=f"sa_del:{account_id}:{user_id}:{back_page}",
            style="danger",
            icon_custom_emoji_id="5974547070650948587",
        )
    )
    kb.row(*ctrl_row)
    kb.row(
        InlineKeyboardButton(
            text="Foydalanuvchiga qaytish",
            callback_data=f"u_view:{user_id}:{back_page}",
            style="primary",
            icon_custom_emoji_id="5971875759906626201",
        )
    )
    return kb.as_markup()


def helper_admins_list_kb(admins: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for a in admins:
        name = f"@{a['username']}" if a.get("username") else (a.get("full_name") or str(a["user_id"]))
        grp = f" [{a['group_name']}]" if a.get("group_name") else ""
        kb.row(
            InlineKeyboardButton(
                text=f"{name}{grp} | {a['closed_cnt']} ta",
                callback_data=f"ha_view:{a['user_id']}",
                style="primary",
                icon_custom_emoji_id="5972291697424473566",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text="Kanal / Guruhlarni boshqarish",
            callback_data="ag:list",
            style="primary",
            icon_custom_emoji_id="5434124787632877388",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="Yangi admin qo'shish",
            callback_data="ha_add",
            style="success",
            icon_custom_emoji_id="5974531823517050320",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="Admin panel",
            callback_data="adm:home",
            style="primary",
            icon_custom_emoji_id="5433866226306692071",
        )
    )
    return kb.as_markup()


def admin_groups_list_kb(groups: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for g in groups:
        kb.row(
            InlineKeyboardButton(
                text=f"📢 {g['name']} ({g['admins_cnt']} admin)",
                callback_data=f"ag:view:{g['id']}",
                style="primary",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text="Standart bo'lim nomini o'zgartirish",
            callback_data="ag:def_name",
            style="primary",
            icon_custom_emoji_id="5433624716000668886",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="Yangi guruh / kanal qo'shish",
            callback_data="ag:add",
            style="success",
            icon_custom_emoji_id="5974531823517050320",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="⬅️ Yordamchi adminlar",
            callback_data="adm:helpers",
            style="primary",
        )
    )
    return kb.as_markup()


def admin_group_detail_kb(group_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Nomini o'zgartirish",
                    callback_data=f"ag:rename:{group_id}",
                    style="primary",
                    icon_custom_emoji_id="5433624716000668886",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Guruhni o'chirish",
                    callback_data=f"ag:del:{group_id}",
                    style="danger",
                    icon_custom_emoji_id="5974547070650948587",
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Guruhlar ro'yxati",
                    callback_data="ag:list",
                    style="primary",
                )
            ],
        ]
    )


def assign_admin_group_kb(
    user_id: int, groups: list[dict], default_name: str = "Boshqa adminlar"
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for g in groups:
        kb.row(
            InlineKeyboardButton(
                text=f"📢 {g['name']}",
                callback_data=f"ha_setgrp:{user_id}:{g['id']}",
                style="primary",
            )
        )
    kb.row(
        InlineKeyboardButton(
            text=default_name[:45],
            callback_data=f"ha_setgrp:{user_id}:0",
            style="danger",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="Orqaga",
            callback_data=f"ha_view:{user_id}",
            style="primary",
        )
    )
    return kb.as_markup()


def helper_admin_detail_kb(user_id: int, is_banned: bool = False) -> InlineKeyboardMarkup:
    ban_btn = (
        InlineKeyboardButton(
            text="Blokdan ochish",
            callback_data=f"ha_ban:{user_id}:0",
            style="success",
            icon_custom_emoji_id="5404637341769839442",
        )
        if is_banned
        else InlineKeyboardButton(
            text="Bloklash",
            callback_data=f"ha_ban:{user_id}:1",
            style="danger",
            icon_custom_emoji_id="5402480696956595387",
        )
    )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Guruhini almashtirish",
                    callback_data=f"ha_grp:{user_id}",
                    style="primary",
                    icon_custom_emoji_id="5433624716000668886",
                )
            ],
            [ban_btn],
            [
                InlineKeyboardButton(
                    text="Adminlikdan olish",
                    callback_data=f"ha_del:{user_id}",
                    style="danger",
                    icon_custom_emoji_id="5404849629118378018",
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Yordamchi adminlar",
                    callback_data="adm:helpers",
                    style="primary",
                )
            ],
        ]
    )
