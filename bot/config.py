from __future__ import annotations

from dataclasses import dataclass
import os
from dotenv import load_dotenv

load_dotenv()


def _parse_int_set(raw: str) -> set[int]:
    result: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part and part.lstrip("-").isdigit():
            result.add(int(part))
    return result


@dataclass(frozen=True)
class Config:
    bot_token: str
    owner_id: int
    super_admin_ids: set[int]
    admin_group_id: int | None
    service_fee_per_side: int
    max_photos_per_account: int
    db_path: str
    backup_dir: str

    @property
    def total_service_fee(self) -> int:
        return self.service_fee_per_side * 2


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN .env faylida ko'rsatilmagan!")

    raw_owner = os.getenv("OWNER_ID", "6147785763").strip()
    owner_id = int(raw_owner) if raw_owner.lstrip("-").isdigit() else 6147785763

    raw_super = os.getenv("SUPER_ADMIN_ID", "").strip() or os.getenv("SUPER_ADMIN_IDS", "").strip()
    super_admin_ids = _parse_int_set(raw_super) | {owner_id}

    raw_group = os.getenv("ADMIN_GROUP_ID", "").strip()
    admin_group_id = int(raw_group) if raw_group and raw_group.lstrip("-").isdigit() else None

    return Config(
        bot_token=token,
        owner_id=owner_id,
        super_admin_ids=super_admin_ids,
        admin_group_id=admin_group_id,
        service_fee_per_side=int(os.getenv("SERVICE_FEE_PER_SIDE", "5")),
        max_photos_per_account=int(os.getenv("MAX_PHOTOS_PER_ACCOUNT", "10")),
        db_path=os.getenv("DB_PATH", "pubg_market.db"),
        backup_dir=os.getenv("BACKUP_DIR", "backups"),
    )
