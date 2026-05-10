"""
Клиент к внешней базе данных infobot.
Конфигурируется через env-переменные:
  INFOBOT_DB_DSN              — строка подключения к PostgreSQL
  INFOBOT_RECORDING_QUERY     — SQL с параметром $1 (call_id)
  INFOBOT_RECORDING_MODE      — 'file_path' | 'bytea'
"""
import asyncio
import logging
from pathlib import Path

import asyncpg

from config import Config

log = logging.getLogger(__name__)

_pool: asyncpg.Pool | None = None


async def init_infobot_pool(cfg: Config) -> asyncpg.Pool | None:
    global _pool
    if not cfg.infobot_enabled:
        return None
    _pool = await asyncpg.create_pool(cfg.infobot_dsn, min_size=1, max_size=5)
    log.info("Infobot DB pool ready")
    return _pool


async def close_infobot_pool() -> None:
    if _pool:
        await _pool.close()


async def get_recording(cfg: Config, call_id: int) -> bytes | None:
    """
    Ищет запись в infobot по call_id.
    Возвращает байты аудио или None если не найдено.
    """
    if not cfg.infobot_enabled or _pool is None:
        return None

    try:
        row = await _pool.fetchrow(cfg.infobot_recording_query, call_id)
    except Exception as exc:
        log.warning("infobot query failed for call_id=%s: %s", call_id, exc)
        return None

    if row is None:
        return None

    if cfg.infobot_recording_mode == "bytea":
        # Колонка содержит бинарные данные напрямую
        return bytes(row[0]) if row[0] else None

    # file_path — читаем файл с диска / NFS-монтированного пути
    file_path = row[0]
    if not file_path:
        return None
    try:
        return Path(file_path).read_bytes()
    except OSError as exc:
        log.warning("infobot: cannot read file %s: %s", file_path, exc)
        return None
