"""
Фоновая синхронизация данных из aa.mts.ru → наш PostgreSQL.
Запускается как asyncio task при старте бота.
"""
import asyncio
import logging

import asyncpg

from aa_client import AAClient, AAClientError
from config import Config
import db

log = logging.getLogger(__name__)


async def sync_once(pool: asyncpg.Pool, client: AAClient, cfg: Config) -> None:
    """Один цикл синхронизации: агенты → очереди → звонки."""

    # 1. Агенты (нужны раньше звонков для вычисления is_missed)
    try:
        agents = await client.get_agents()
        await db.upsert_agents(pool, agents)
        log.info("sync: agents=%d", len(agents))
    except AAClientError as exc:
        log.error("sync agents failed: %s", exc)
        agents = []

    # 2. Очереди
    try:
        queues = await client.get_queues()
        await db.upsert_queues(pool, queues)
        log.info("sync: queues=%d", len(queues))
    except AAClientError as exc:
        log.error("sync queues failed: %s", exc)

    # 3. Мобильные номера агентов для расчёта is_missed
    mobile_numbers = await db.get_mobile_numbers(pool)

    # 4. Звонки
    try:
        calls = await client.get_statistics(days=cfg.sync_days, limit=500)
        n = await db.upsert_calls(pool, calls, mobile_numbers)
        log.info("sync: calls=%d (mobile_numbers tracked=%d)", n, len(mobile_numbers))
    except AAClientError as exc:
        log.error("sync calls failed: %s", exc)


async def sync_loop(pool: asyncpg.Pool, client: AAClient, cfg: Config) -> None:
    """Бесконечный цикл синхронизации каждые SYNC_INTERVAL_SEC секунд."""
    log.info("Sync loop started (interval=%ds, days=%d)", cfg.sync_interval_sec, cfg.sync_days)
    while True:
        try:
            await sync_once(pool, client, cfg)
        except Exception as exc:
            log.exception("Unexpected sync error: %s", exc)
        await asyncio.sleep(cfg.sync_interval_sec)
