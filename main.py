import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from bot.backup import backup_loop
from bot.config import load_config
from bot.db import Database
from bot.handlers import admin, buyer, common, seller, support
from bot.middlewares import ForceSubMiddleware, MaintenanceMiddleware
from bot.userbot import UserbotManager


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    config = load_config()
    db = Database(config.db_path)
    await db.init()

    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    maint_mw = MaintenanceMiddleware()
    dp.message.middleware(maint_mw)
    dp.callback_query.middleware(maint_mw)

    force_sub_mw = ForceSubMiddleware()
    dp.message.middleware(force_sub_mw)
    dp.callback_query.middleware(force_sub_mw)

    dp.include_router(common.router)
    dp.include_router(seller.router)
    dp.include_router(buyer.router)
    dp.include_router(admin.router)
    dp.include_router(support.router)

    userbot = UserbotManager(db=db, bot=bot)
    await userbot.start_from_db()

    backup_task = asyncio.create_task(
        backup_loop(config.db_path, config.backup_dir, interval_seconds=3600)
    )
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        logging.info("Bot ishga tushdi...")
        await dp.start_polling(bot, db=db, config=config, userbot=userbot)
    finally:
        await userbot.stop_listener()
        backup_task.cancel()
        try:
            await backup_task
        except asyncio.CancelledError:
            pass
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("Bot to'xtatildi.")
