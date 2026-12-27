from __future__ import annotations

import asyncio
from datetime import datetime
import logging
from pathlib import Path
import sqlite3


def _run_sqlite_backup(db_path: str, backup_dir: str) -> Path:
    bdir = Path(backup_dir)
    bdir.mkdir(parents=True, exist_ok=True)
    date_str = datetime.now().strftime("%Y-%m-%d")
    target = bdir / f"{date_str}.db"
    tmp_target = bdir / f"{date_str}.db.tmp"

    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(str(tmp_target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    tmp_target.replace(target)
    return target


async def create_daily_backup(db_path: str, backup_dir: str = "backups") -> Path:
    return await asyncio.to_thread(_run_sqlite_backup, db_path, backup_dir)


def list_backup_dates(backup_dir: str = "backups") -> set[str]:
    bdir = Path(backup_dir)
    if not bdir.exists():
        return set()
    dates: set[str] = set()
    for p in bdir.glob("*.db"):
        # YYYY-MM-DD.db
        if len(p.stem) == 10 and p.stem[4] == "-" and p.stem[7] == "-":
            dates.add(p.stem)
    return dates


async def backup_loop(
    db_path: str,
    backup_dir: str = "backups",
    interval_seconds: int = 3600,
) -> None:
    while True:
        try:
            path = await create_daily_backup(db_path, backup_dir)
            logging.info("Kunlik DB backup yangilandi: %s", path)
        except Exception as exc:
            logging.exception("DB backup olishda xato: %s", exc)
        await asyncio.sleep(interval_seconds)
