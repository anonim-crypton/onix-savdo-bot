from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import aiosqlite


@dataclass
class Database:
    path: str

    async def init(self) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("PRAGMA foreign_keys = ON;")
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    full_name TEXT NOT NULL,
                    is_banned INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    seller_id INTEGER NOT NULL,
                    price_usd INTEGER NOT NULL,
                    level INTEGER NOT NULL,
                    rp_info TEXT NOT NULL,
                    links_info TEXT NOT NULL,
                    description TEXT NOT NULL,
                    owner_username TEXT,
                    status TEXT NOT NULL DEFAULT 'approved', -- pending, approved, hidden, rejected, sold
                    reject_reason TEXT,
                    moderated_by INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (seller_id) REFERENCES users(user_id)
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS account_photos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    file_id TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS admin_groups (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS admins (
                    user_id INTEGER PRIMARY KEY,
                    added_by INTEGER NOT NULL,
                    balance_uzs INTEGER NOT NULL DEFAULT 0,
                    group_id INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            cur_adm = await db.execute("PRAGMA table_info(admins)")
            adm_cols = {r[1] for r in await cur_adm.fetchall()}
            if "balance_uzs" not in adm_cols:
                await db.execute("ALTER TABLE admins ADD COLUMN balance_uzs INTEGER NOT NULL DEFAULT 0")
            if "group_id" not in adm_cols:
                await db.execute("ALTER TABLE admins ADD COLUMN group_id INTEGER")
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS sell_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    admin_id INTEGER NOT NULL,
                    message_text TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL DEFAULT (datetime('now', '+5 hours'))
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS topup_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_id INTEGER NOT NULL,
                    amount_uzs INTEGER NOT NULL,
                    exact_amount_uzs INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL DEFAULT (datetime('now', '+5 hours')),
                    completed_at TEXT
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS channels (
                    chat_id INTEGER PRIMARY KEY,
                    title TEXT NOT NULL,
                    invite_link TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS support_tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    ticket_type TEXT NOT NULL, -- bot, account
                    message_text TEXT NOT NULL,
                    photo_file_id TEXT,
                    status TEXT NOT NULL DEFAULT 'open', -- open, answered, rejected
                    handled_by INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS deal_messages (
                    deal_id INTEGER NOT NULL,
                    chat_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS bot_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            # Eski bazalar uchun yangi ustunlar yo'q bo'lsa qo'shish
            cur = await db.execute("PRAGMA table_info(accounts)")
            cols = {r[1] for r in await cur.fetchall()}
            if "owner_username" not in cols:
                await db.execute("ALTER TABLE accounts ADD COLUMN owner_username TEXT")
            if "collection_lvl" not in cols:
                await db.execute("ALTER TABLE accounts ADD COLUMN collection_lvl INTEGER NOT NULL DEFAULT 0")
            if "prokachka_cnt" not in cols:
                await db.execute("ALTER TABLE accounts ADD COLUMN prokachka_cnt INTEGER NOT NULL DEFAULT 0")
            if "moderated_at" not in cols:
                await db.execute("ALTER TABLE accounts ADD COLUMN moderated_at TEXT")
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS deals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    buyer_id INTEGER NOT NULL,
                    seller_id INTEGER NOT NULL,
                    admin_id INTEGER,
                    status TEXT NOT NULL DEFAULT 'open', -- open, in_progress, completed, cancelled
                    fee_total_usd INTEGER NOT NULL DEFAULT 10,
                    group_message_id INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    closed_at TEXT,
                    FOREIGN KEY (account_id) REFERENCES accounts(id),
                    FOREIGN KEY (buyer_id) REFERENCES users(user_id),
                    FOREIGN KEY (seller_id) REFERENCES users(user_id)
                );
                """
            )
            await db.commit()

    async def upsert_user(self, user_id: int, username: str | None, full_name: str) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT INTO users (user_id, username, full_name)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = excluded.username,
                    full_name = excluded.full_name;
                """,
                (user_id, username, full_name),
            )
            await db.commit()

    async def get_user(self, user_id: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
            return dict(row) if row else None

    async def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        clean = username.lstrip("@").strip()
        if not clean:
            return None
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM users WHERE LOWER(username) = LOWER(?) LIMIT 1",
                (clean,),
            )
            row = await cur.fetchone()
            return dict(row) if row else None

    async def set_ban(self, user_id: int, banned: bool) -> bool:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT INTO users (user_id, full_name, is_banned)
                VALUES (?, '', ?)
                ON CONFLICT(user_id) DO UPDATE SET is_banned = excluded.is_banned
                """,
                (user_id, 1 if banned else 0),
            )
            await db.commit()
            return True

    async def is_user_banned(self, user_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "SELECT is_banned FROM users WHERE user_id = ?",
                (user_id,),
            )
            row = await cur.fetchone()
            return bool(row and row[0])

    async def count_users(self) -> int:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT COUNT(*) FROM users")
            row = await cur.fetchone()
            return int(row[0]) if row else 0

    async def list_all_user_ids(self) -> list[int]:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT user_id FROM users WHERE is_banned = 0")
            return [int(r[0]) for r in await cur.fetchall()]

    async def list_users(self, offset: int = 0, limit: int = 10) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT u.*,
                       (SELECT COUNT(*) FROM accounts a WHERE a.seller_id = u.user_id) AS accounts_cnt
                FROM users u
                ORDER BY u.created_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            )
            return [dict(r) for r in await cur.fetchall()]

    async def get_user_full_details(self, user_id: int) -> dict[str, Any] | None:
        user = await self.get_user(user_id)
        if not user:
            return None
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM accounts WHERE seller_id = ? ORDER BY id DESC",
                (user_id,),
            )
            accounts = [dict(r) for r in await cur.fetchall()]
            for acc in accounts:
                p_cur = await db.execute(
                    "SELECT file_id FROM account_photos WHERE account_id = ? ORDER BY position ASC",
                    (acc["id"],),
                )
                acc["photos"] = [r["file_id"] for r in await p_cur.fetchall()]
            user["accounts"] = accounts
        return user

    async def is_helper_admin(self, user_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "SELECT 1 FROM admins WHERE user_id = ? LIMIT 1", (user_id,)
            )
            return (await cur.fetchone()) is not None

    async def add_helper_admin(
        self, user_id: int, added_by: int, group_id: int | None = None
    ) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT INTO admins (user_id, added_by, group_id)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET group_id = COALESCE(excluded.group_id, admins.group_id)
                """,
                (user_id, added_by, group_id),
            )
            await db.commit()

    async def remove_helper_admin(self, user_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
            await db.commit()
            return cur.rowcount > 0

    async def list_helper_admins(self) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT a.user_id, a.created_at, a.group_id, g.name AS group_name,
                       u.username, u.full_name,
                       (SELECT COUNT(*) FROM deals d WHERE d.admin_id = a.user_id AND d.status = 'completed') AS closed_cnt,
                       (SELECT COUNT(*) FROM deals d WHERE d.admin_id = a.user_id AND d.status = 'in_progress') AS active_cnt,
                       (SELECT COALESCE(SUM(d.fee_total_usd), 0) FROM deals d WHERE d.admin_id = a.user_id AND d.status = 'completed') AS earned
                FROM admins a
                LEFT JOIN users u ON u.user_id = a.user_id
                LEFT JOIN admin_groups g ON g.id = a.group_id
                ORDER BY COALESCE(g.id, 999999) ASC, a.created_at DESC
                """
            )
            return [dict(r) for r in await cur.fetchall()]

    async def get_helper_admin_details(self, user_id: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT a.user_id, a.created_at, a.added_by, a.balance_uzs, a.group_id, g.name AS group_name,
                       u.username, u.full_name,
                       COALESCE(u.is_banned, 0) AS is_banned,
                       (SELECT COUNT(*) FROM deals d WHERE d.admin_id = a.user_id AND d.status = 'completed') AS closed_cnt,
                       (SELECT COUNT(*) FROM deals d WHERE d.admin_id = a.user_id AND d.status = 'in_progress') AS active_cnt,
                       (SELECT COALESCE(SUM(d.fee_total_usd), 0) FROM deals d WHERE d.admin_id = a.user_id AND d.status = 'completed') AS earned
                FROM admins a
                LEFT JOIN users u ON u.user_id = a.user_id
                LEFT JOIN admin_groups g ON g.id = a.group_id
                WHERE a.user_id = ?
                """,
                (user_id,),
            )
            row = await cur.fetchone()
            return dict(row) if row else None

    async def list_active_helper_admins(self) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT a.user_id, a.balance_uzs, a.group_id, g.name AS group_name,
                       u.username, u.full_name
                FROM admins a
                LEFT JOIN users u ON u.user_id = a.user_id
                LEFT JOIN admin_groups g ON g.id = a.group_id
                WHERE COALESCE(u.is_banned, 0) = 0
                ORDER BY COALESCE(g.id, 999999) ASC, a.created_at ASC
                """
            )
            return [dict(r) for r in await cur.fetchall()]

    async def list_admin_groups(self) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT g.*,
                       (SELECT COUNT(*) FROM admins a WHERE a.group_id = g.id) AS admins_cnt
                FROM admin_groups g
                ORDER BY g.id ASC
                """
            )
            return [dict(r) for r in await cur.fetchall()]

    async def create_admin_group(self, name: str) -> int:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "INSERT INTO admin_groups (name) VALUES (?)",
                (name.strip(),),
            )
            await db.commit()
            return int(cur.lastrowid)

    async def get_or_create_admin_group(self, name: str) -> int:
        cleaned = name.strip()[:50]
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "SELECT id FROM admin_groups WHERE LOWER(name) = LOWER(?) LIMIT 1",
                (cleaned,),
            )
            row = await cur.fetchone()
            if row:
                return int(row[0])
            ins = await db.execute(
                "INSERT INTO admin_groups (name) VALUES (?)",
                (cleaned,),
            )
            await db.commit()
            return int(ins.lastrowid)

    async def rename_admin_group(self, group_id: int, new_name: str) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "UPDATE admin_groups SET name = ? WHERE id = ?",
                (new_name.strip(), group_id),
            )
            await db.commit()
            return cur.rowcount > 0

    async def delete_admin_group(self, group_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("UPDATE admins SET group_id = NULL WHERE group_id = ?", (group_id,))
            cur = await db.execute("DELETE FROM admin_groups WHERE id = ?", (group_id,))
            await db.commit()
            return cur.rowcount > 0

    async def set_helper_admin_group(self, user_id: int, group_id: int | None) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "UPDATE admins SET group_id = ? WHERE user_id = ?",
                (group_id, user_id),
            )
            await db.commit()
            return cur.rowcount > 0

    async def get_default_admin_group_name(self) -> str:
        val = await self.get_setting("default_admin_group_name", "Boshqa adminlar")
        return val.strip() or "Boshqa adminlar"

    async def set_default_admin_group_name(self, name: str) -> None:
        cleaned = name.strip()[:50] or "Boshqa adminlar"
        await self.set_setting("default_admin_group_name", cleaned)

    async def get_helper_balance(self, user_id: int) -> int:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "SELECT balance_uzs FROM admins WHERE user_id = ?",
                (user_id,),
            )
            row = await cur.fetchone()
            return int(row[0]) if row else 0

    async def adjust_helper_balance(self, user_id: int, delta_uzs: int) -> int:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE admins SET balance_uzs = MAX(0, balance_uzs + ?) WHERE user_id = ?",
                (delta_uzs, user_id),
            )
            cur = await db.execute(
                "SELECT balance_uzs FROM admins WHERE user_id = ?",
                (user_id,),
            )
            row = await cur.fetchone()
            await db.commit()
            return int(row[0]) if row else 0

    async def get_listing_fee_uzs(self) -> int:
        raw = await self.get_setting("listing_fee_uzs", "2000")
        try:
            return max(0, int(raw))
        except ValueError:
            return 2000

    async def set_listing_fee_uzs(self, fee: int) -> None:
        await self.set_setting("listing_fee_uzs", str(max(0, fee)))

    async def is_topup_enabled(self) -> bool:
        return (await self.get_setting("topup_enabled", "1")) == "1"

    async def set_topup_enabled(self, enabled: bool) -> None:
        await self.set_setting("topup_enabled", "1" if enabled else "0")

    async def get_payment_cards(self) -> dict[str, tuple[str, str]]:
        uz_num = await self.get_setting("uzcard_number", "")
        uz_hold = await self.get_setting("uzcard_holder", "")
        hm_num = await self.get_setting("humo_number", "")
        hm_hold = await self.get_setting("humo_holder", "")
        cards: dict[str, tuple[str, str]] = {}
        if uz_num:
            cards["uzcard"] = (uz_num, uz_hold)
        if hm_num:
            cards["humo"] = (hm_num, hm_hold)
        return cards

    async def set_payment_card(self, card_type: str, number: str, holder: str = "") -> None:
        key_prefix = "uzcard" if card_type == "uzcard" else "humo"
        await self.set_setting(f"{key_prefix}_number", number.strip())
        await self.set_setting(f"{key_prefix}_holder", holder.strip())

    async def create_topup_request(self, admin_id: int, base_amount: int) -> tuple[int, int]:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                """
                SELECT exact_amount_uzs FROM topup_requests
                WHERE status = 'pending'
                  AND created_at >= datetime('now', '+5 hours', '-30 minutes')
                """
            )
            used = {int(r[0]) for r in await cur.fetchall()}
            exact = base_amount
            for offset in range(1, 100):
                cand = base_amount + offset
                if cand not in used:
                    exact = cand
                    break
            ins = await db.execute(
                """
                INSERT INTO topup_requests (admin_id, amount_uzs, exact_amount_uzs, status)
                VALUES (?, ?, ?, 'pending')
                """,
                (admin_id, base_amount, exact),
            )
            await db.commit()
            return int(ins.lastrowid), exact

    async def complete_topup_by_exact_amount(self, amount_uzs: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT id, admin_id, exact_amount_uzs
                FROM topup_requests
                WHERE status = 'pending'
                  AND exact_amount_uzs = ?
                  AND created_at >= datetime('now', '+5 hours', '-30 minutes')
                ORDER BY id DESC
                LIMIT 1
                """,
                (amount_uzs,),
            )
            row = await cur.fetchone()
            if not row:
                return None
            req_id = int(row["id"])
            admin_id = int(row["admin_id"])
            await db.execute(
                """
                UPDATE topup_requests
                SET status = 'completed', completed_at = datetime('now', '+5 hours')
                WHERE id = ?
                """,
                (req_id,),
            )
            await db.execute(
                "UPDATE admins SET balance_uzs = balance_uzs + ? WHERE user_id = ?",
                (amount_uzs, admin_id),
            )
            bal_cur = await db.execute(
                "SELECT balance_uzs FROM admins WHERE user_id = ?",
                (admin_id,),
            )
            bal_row = await bal_cur.fetchone()
            await db.commit()
            return {
                "id": req_id,
                "admin_id": admin_id,
                "exact_amount_uzs": amount_uzs,
                "new_balance": int(bal_row[0]) if bal_row else amount_uzs,
            }

    async def create_sell_request(
        self, user_id: int, admin_id: int, message_text: str
    ) -> int:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                """
                INSERT INTO sell_requests (user_id, admin_id, message_text)
                VALUES (?, ?, ?)
                """,
                (user_id, admin_id, message_text),
            )
            await db.commit()
            return int(cur.lastrowid)

    async def list_admin_sell_requests(self, admin_id: int) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT s.*, u.username, u.full_name
                FROM sell_requests s
                LEFT JOIN users u ON u.user_id = s.user_id
                WHERE s.admin_id = ? AND s.status = 'open'
                ORDER BY s.id DESC
                LIMIT 20
                """,
                (admin_id,),
            )
            return [dict(r) for r in await cur.fetchall()]

    async def close_sell_request(self, req_id: int, admin_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "UPDATE sell_requests SET status = 'closed' WHERE id = ? AND admin_id = ?",
                (req_id, admin_id),
            )
            await db.commit()
            return cur.rowcount > 0

    async def list_manually_approved_accounts(
        self, offset: int = 0, limit: int = 10
    ) -> tuple[list[dict[str, Any]], int]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur_cnt = await db.execute(
                "SELECT COUNT(*) FROM accounts WHERE status = 'approved' AND moderated_by IS NOT NULL"
            )
            total = int((await cur_cnt.fetchone())[0])
            cur = await db.execute(
                """
                SELECT a.id, a.price_usd, a.level, a.moderated_by, a.moderated_at,
                       ua.username AS admin_username, ua.full_name AS admin_name
                FROM accounts a
                LEFT JOIN users ua ON ua.user_id = a.moderated_by
                WHERE a.status = 'approved' AND a.moderated_by IS NOT NULL
                ORDER BY a.id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            )
            return [dict(r) for r in await cur.fetchall()], total

    async def list_accounts_by_status(
        self, status: str, offset: int = 0, limit: int = 10
    ) -> tuple[list[dict[str, Any]], int]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur_cnt = await db.execute(
                "SELECT COUNT(*) FROM accounts WHERE status = ?",
                (status,),
            )
            total = int((await cur_cnt.fetchone())[0])
            cur = await db.execute(
                """
                SELECT a.id, a.price_usd, a.level, a.status, a.created_at,
                       a.seller_id, a.owner_username,
                       u.username AS seller_username, u.full_name AS seller_name
                FROM accounts a
                LEFT JOIN users u ON u.user_id = a.seller_id
                WHERE a.status = ?
                ORDER BY a.id DESC
                LIMIT ? OFFSET ?
                """,
                (status, limit, offset),
            )
            return [dict(r) for r in await cur.fetchall()], total

    async def list_deals_by_statuses(
        self, statuses: tuple[str, ...], offset: int = 0, limit: int = 10
    ) -> tuple[list[dict[str, Any]], int]:
        placeholders = ",".join("?" for _ in statuses)
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur_cnt = await db.execute(
                f"SELECT COUNT(*) FROM deals WHERE status IN ({placeholders})",
                statuses,
            )
            total = int((await cur_cnt.fetchone())[0])
            cur = await db.execute(
                f"""
                SELECT d.id, d.account_id, d.status, d.created_at, d.closed_at,
                       d.buyer_id, d.seller_id, d.admin_id,
                       a.price_usd, a.level,
                       ub.username AS buyer_username, ub.full_name AS buyer_name,
                       us.username AS seller_username, us.full_name AS seller_name,
                       ua.username AS admin_username, ua.full_name AS admin_name
                FROM deals d
                LEFT JOIN accounts a ON a.id = d.account_id
                LEFT JOIN users ub ON ub.user_id = d.buyer_id
                LEFT JOIN users us ON us.user_id = d.seller_id
                LEFT JOIN users ua ON ua.user_id = d.admin_id
                WHERE d.status IN ({placeholders})
                ORDER BY d.id DESC
                LIMIT ? OFFSET ?
                """,
                (*statuses, limit, offset),
            )
            return [dict(r) for r in await cur.fetchall()], total

    async def get_all_admin_ids(self, super_admin_ids: set[int] | int) -> list[int]:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT user_id FROM admins")
            ids = {super_admin_ids} if isinstance(super_admin_ids, int) else set(super_admin_ids)
            for r in await cur.fetchall():
                ids.add(int(r[0]))
            return list(ids)

    async def list_channels(self) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM channels ORDER BY created_at ASC")
            return [dict(r) for r in await cur.fetchall()]

    async def add_channel(self, chat_id: int, title: str, invite_link: str) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT INTO channels (chat_id, title, invite_link)
                VALUES (?, ?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET
                    title = excluded.title,
                    invite_link = excluded.invite_link
                """,
                (chat_id, title, invite_link),
            )
            await db.commit()

    async def remove_channel(self, chat_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("DELETE FROM channels WHERE chat_id = ?", (chat_id,))
            await db.commit()
            return cur.rowcount > 0

    async def create_support_ticket(
        self,
        user_id: int,
        ticket_type: str,
        message_text: str,
        photo_file_id: str | None = None,
    ) -> int:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                """
                INSERT INTO support_tickets (user_id, ticket_type, message_text, photo_file_id, status)
                VALUES (?, ?, ?, ?, 'open')
                """,
                (user_id, ticket_type, message_text, photo_file_id),
            )
            await db.commit()
            return int(cur.lastrowid)

    async def get_support_ticket(self, ticket_id: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM support_tickets WHERE id = ?", (ticket_id,)
            )
            row = await cur.fetchone()
            return dict(row) if row else None

    async def close_support_ticket(
        self, ticket_id: int, admin_id: int, answered: bool
    ) -> bool:
        new_status = "answered" if answered else "rejected"
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                """
                UPDATE support_tickets
                SET status = ?, handled_by = ?
                WHERE id = ? AND status = 'open'
                """,
                (new_status, admin_id, ticket_id),
            )
            await db.commit()
            return cur.rowcount > 0

    async def get_setting(self, key: str, default: str | None = None) -> str | None:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT value FROM bot_settings WHERE key = ?", (key,))
            row = await cur.fetchone()
            return str(row[0]) if row else default

    async def set_setting(self, key: str, value: str) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """
                INSERT INTO bot_settings (key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )
            await db.commit()

    async def get_maintenance_state(self) -> tuple[bool, str | None, str | None]:
        enabled = (await self.get_setting("maintenance_enabled", "0")) == "1"
        text = await self.get_setting("maintenance_text")
        photo_fid = await self.get_setting("maintenance_photo_file_id")
        return enabled, text, photo_fid

    async def set_maintenance_state(
        self, enabled: bool, text: str | None = None
    ) -> None:
        await self.set_setting("maintenance_enabled", "1" if enabled else "0")
        if text is not None:
            await self.set_setting("maintenance_text", text)

    async def create_account(
        self,
        seller_id: int,
        price_usd: int,
        level: int,
        rp_info: str,
        links_info: str,
        description: str,
        photo_file_ids: list[str],
        owner_username: str | None = None,
        collection_lvl: int = 0,
        prokachka_cnt: int = 0,
        status: str = "approved",
    ) -> int:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("PRAGMA foreign_keys = ON;")
            cur = await db.execute(
                """
                INSERT INTO accounts (
                    seller_id, price_usd, level, collection_lvl, prokachka_cnt,
                    rp_info, links_info, description, owner_username, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    seller_id,
                    price_usd,
                    level,
                    collection_lvl,
                    prokachka_cnt,
                    rp_info,
                    links_info,
                    description,
                    owner_username,
                    status,
                ),
            )
            account_id = cur.lastrowid
            for idx, file_id in enumerate(photo_file_ids):
                await db.execute(
                    "INSERT INTO account_photos (account_id, file_id, position) VALUES (?, ?, ?)",
                    (account_id, file_id, idx),
                )
            await db.commit()
            return int(account_id)

    async def get_account(self, account_id: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM accounts WHERE id = ?", (account_id,))
            row = await cur.fetchone()
            if not row:
                return None
            acc = dict(row)
            p_cur = await db.execute(
                "SELECT file_id FROM account_photos WHERE account_id = ? ORDER BY position ASC",
                (account_id,),
            )
            acc["photos"] = [r["file_id"] for r in await p_cur.fetchall()]
            return acc

    async def moderate_account(
        self,
        account_id: int,
        admin_id: int,
        approve: bool,
        reject_reason: str | None = None,
    ) -> bool:
        new_status = "approved" if approve else "rejected"
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                """
                UPDATE accounts
                SET status = ?, moderated_by = ?, moderated_at = datetime('now', '+5 hours'), reject_reason = ?
                WHERE id = ? AND status = 'pending'
                """,
                (new_status, admin_id, reject_reason, account_id),
            )
            await db.commit()
            return cur.rowcount > 0

    async def list_approved_accounts(
        self,
        min_price: int = 0,
        max_price: int | None = None,
        keyword: str | None = None,
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM accounts WHERE status = 'approved' AND price_usd >= ?"
        params: list[Any] = [min_price]
        if max_price is not None:
            query += " AND price_usd <= ?"
            params.append(max_price)
        if keyword:
            like = f"%{keyword.strip()}%"
            query += " AND (rp_info LIKE ? OR description LIKE ? OR links_info LIKE ?)"
            params.extend([like, like, like])
        query += " ORDER BY id DESC"

        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(query, params)
            rows = [dict(r) for r in await cur.fetchall()]
            for acc in rows:
                p_cur = await db.execute(
                    "SELECT file_id FROM account_photos WHERE account_id = ? ORDER BY position ASC",
                    (acc["id"],),
                )
                acc["photos"] = [r["file_id"] for r in await p_cur.fetchall()]
            return rows

    async def list_seller_accounts(self, seller_id: int) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM accounts WHERE seller_id = ? ORDER BY id DESC LIMIT 20",
                (seller_id,),
            )
            return [dict(r) for r in await cur.fetchall()]

    async def count_seller_active_accounts(self, seller_id: int) -> int:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "SELECT COUNT(*) FROM accounts WHERE seller_id = ? AND status IN ('pending', 'approved')",
                (seller_id,),
            )
            row = await cur.fetchone()
            return int(row[0]) if row else 0

    async def delete_seller_account(self, account_id: int, seller_id: int) -> tuple[bool, str]:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("PRAGMA foreign_keys = ON;")
            cur = await db.execute(
                "SELECT status FROM accounts WHERE id = ? AND seller_id = ?",
                (account_id, seller_id),
            )
            row = await cur.fetchone()
            if not row:
                return False, "E'lon topilmadi."
            d_cur = await db.execute(
                "SELECT 1 FROM deals WHERE account_id = ? AND status IN ('open', 'in_progress') LIMIT 1",
                (account_id,),
            )
            if await d_cur.fetchone():
                return False, "Bu e'lon bo'yicha faol bitim bor, o'chirib bo'lmaydi."
            await db.execute("DELETE FROM account_photos WHERE account_id = ?", (account_id,))
            await db.execute("DELETE FROM deals WHERE account_id = ?", (account_id,))
            await db.execute(
                "DELETE FROM accounts WHERE id = ? AND seller_id = ?",
                (account_id, seller_id),
            )
            await db.commit()
            return True, "O'chirildi"

    async def update_seller_account_field(
        self, account_id: int, seller_id: int, field: str, value: Any
    ) -> bool:
        allowed = {
            "price": "price_usd",
            "level": "level",
            "collection": "collection_lvl",
            "rp_num": "prokachka_cnt",
            "rp": "rp_info",
            "links": "links_info",
            "owner": "owner_username",
            "desc": "description",
        }
        col = allowed.get(field)
        if not col:
            return False
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                f"UPDATE accounts SET {col} = ? WHERE id = ? AND seller_id = ?",
                (value, account_id, seller_id),
            )
            await db.commit()
            return cur.rowcount > 0

    async def replace_account_photos(
        self, account_id: int, seller_id: int, photo_file_ids: list[str]
    ) -> bool:
        if not photo_file_ids:
            return False
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "SELECT 1 FROM accounts WHERE id = ? AND seller_id = ?",
                (account_id, seller_id),
            )
            if not await cur.fetchone():
                return False
            await db.execute(
                "DELETE FROM account_photos WHERE account_id = ?",
                (account_id,),
            )
            for idx, fid in enumerate(photo_file_ids[:10]):
                await db.execute(
                    "INSERT INTO account_photos (account_id, file_id, position) VALUES (?, ?, ?)",
                    (account_id, fid, idx),
                )
            await db.commit()
            return True

    async def set_account_visibility(self, account_id: int, hide: bool) -> bool:
        target_status = "hidden" if hide else "approved"
        expected_status = "approved" if hide else "hidden"
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "UPDATE accounts SET status = ? WHERE id = ? AND status = ?",
                (target_status, account_id, expected_status),
            )
            await db.commit()
            return cur.rowcount > 0

    async def admin_delete_account(self, account_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("PRAGMA foreign_keys = ON;")
            await db.execute("DELETE FROM account_photos WHERE account_id = ?", (account_id,))
            await db.execute("DELETE FROM deals WHERE account_id = ?", (account_id,))
            cur = await db.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
            await db.commit()
            return cur.rowcount > 0

    async def get_approval_mode(self) -> str:
        val = await self.get_setting("approval_mode", "manual")
        return val if val in ("manual", "auto") else "manual"

    async def set_approval_mode(self, mode: str) -> None:
        await self.set_setting("approval_mode", "auto" if mode == "auto" else "manual")

    async def list_pending_accounts(self) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM accounts WHERE status = 'pending' ORDER BY id ASC LIMIT 20"
            )
            return [dict(r) for r in await cur.fetchall()]

    async def has_active_deal(self, account_id: int, buyer_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                """
                SELECT 1 FROM deals
                WHERE account_id = ? AND buyer_id = ? AND status IN ('open', 'in_progress')
                LIMIT 1
                """,
                (account_id, buyer_id),
            )
            return (await cur.fetchone()) is not None

    async def create_deal(
        self,
        account_id: int,
        buyer_id: int,
        seller_id: int,
        fee_total_usd: int,
    ) -> int:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                """
                INSERT INTO deals (account_id, buyer_id, seller_id, fee_total_usd, status)
                VALUES (?, ?, ?, ?, 'open')
                """,
                (account_id, buyer_id, seller_id, fee_total_usd),
            )
            await db.commit()
            return int(cur.lastrowid)

    async def set_deal_group_message(self, deal_id: int, message_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE deals SET group_message_id = ? WHERE id = ?",
                (message_id, deal_id),
            )
            await db.commit()

    async def add_deal_message(self, deal_id: int, chat_id: int, message_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO deal_messages (deal_id, chat_id, message_id) VALUES (?, ?, ?)",
                (deal_id, chat_id, message_id),
            )
            await db.commit()

    async def list_deal_messages(self, deal_id: int) -> list[tuple[int, int]]:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "SELECT chat_id, message_id FROM deal_messages WHERE deal_id = ?",
                (deal_id,),
            )
            return [(int(r[0]), int(r[1])) for r in await cur.fetchall()]

    async def claim_deal(self, deal_id: int, admin_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                """
                UPDATE deals
                SET admin_id = ?, status = 'in_progress'
                WHERE id = ? AND status = 'open'
                """,
                (admin_id, deal_id),
            )
            if cur.rowcount == 0:
                await db.commit()
                return False
            d_cur = await db.execute("SELECT account_id FROM deals WHERE id = ?", (deal_id,))
            row = await d_cur.fetchone()
            if row:
                await db.execute(
                    "UPDATE accounts SET status = 'reserved' WHERE id = ? AND status = 'approved'",
                    (row[0],),
                )
            await db.commit()
            return True

    async def get_deal(self, deal_id: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM deals WHERE id = ?", (deal_id,))
            row = await cur.fetchone()
            return dict(row) if row else None

    async def close_deal(self, deal_id: int, admin_id: int, completed: bool) -> bool:
        new_status = "completed" if completed else "cancelled"
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                """
                UPDATE deals
                SET status = ?, closed_at = CURRENT_TIMESTAMP
                WHERE id = ? AND admin_id = ? AND status = 'in_progress'
                """,
                (new_status, deal_id, admin_id),
            )
            if cur.rowcount == 0:
                await db.commit()
                return False
            d_cur = await db.execute("SELECT account_id FROM deals WHERE id = ?", (deal_id,))
            row = await d_cur.fetchone()
            if row:
                acc_id = row[0]
                if completed:
                    await db.execute("DELETE FROM account_photos WHERE account_id = ?", (acc_id,))
                    await db.execute("DELETE FROM accounts WHERE id = ?", (acc_id,))
                else:
                    await db.execute(
                        "UPDATE accounts SET status = 'approved' WHERE id = ?",
                        (acc_id,),
                    )
            await db.commit()
            return True

    async def list_admin_active_deals(self, admin_id: int) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT d.*, a.price_usd, a.level
                FROM deals d
                JOIN accounts a ON a.id = d.account_id
                WHERE d.admin_id = ? AND d.status = 'in_progress'
                ORDER BY d.id DESC
                """,
                (admin_id,),
            )
            return [dict(r) for r in await cur.fetchall()]

    async def list_admin_sold_accounts(self, admin_id: int) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """
                SELECT d.id AS deal_id, d.account_id, d.fee_total_usd, d.closed_at,
                       COALESCE(a.price_usd, 0) AS price_usd,
                       COALESCE(a.level, 0) AS level,
                       a.owner_username
                FROM deals d
                LEFT JOIN accounts a ON a.id = d.account_id
                WHERE d.admin_id = ? AND d.status = 'completed'
                ORDER BY d.closed_at DESC, d.id DESC
                LIMIT 30
                """,
                (admin_id,),
            )
            return [dict(r) for r in await cur.fetchall()]

    async def get_stats(self) -> dict[str, Any]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            acc_cur = await db.execute(
                "SELECT status, COUNT(*) as cnt FROM accounts GROUP BY status"
            )
            acc_counts = {r["status"]: r["cnt"] for r in await acc_cur.fetchall()}

            deal_cur = await db.execute(
                "SELECT status, COUNT(*) as cnt, COALESCE(SUM(fee_total_usd), 0) as fee FROM deals GROUP BY status"
            )
            deal_rows = await deal_cur.fetchall()
            deal_counts = {r["status"]: r["cnt"] for r in deal_rows}
            total_revenue = sum(r["fee"] for r in deal_rows if r["status"] == "completed")

            admin_cur = await db.execute(
                """
                SELECT d.admin_id, u.full_name, u.username,
                       COUNT(*) as closed_cnt,
                       COALESCE(SUM(d.fee_total_usd), 0) as earned
                FROM deals d
                LEFT JOIN users u ON u.user_id = d.admin_id
                WHERE d.status = 'completed'
                GROUP BY d.admin_id
                ORDER BY closed_cnt DESC
                """
            )
            admin_stats = [dict(r) for r in await admin_cur.fetchall()]

            return {
                "accounts": acc_counts,
                "deals": deal_counts,
                "total_revenue": total_revenue,
                "admin_stats": admin_stats,
            }
