"""
Маршрутизация записей разговоров.

Приоритет:
1. Если rec_dur > 0 → запись зафиксирована в aa.mts.ru → берём оттуда.
2. Иначе → проверяем infobot.
3. Если нашли — обновляем поле recording_source в нашей БД.
"""
import logging

import asyncpg

from aa_client import AAClient, AAClientError
from config import Config
from db import update_recording_source
import infobot as infobot_client

log = logging.getLogger(__name__)


class RecordingNotFoundError(Exception):
    pass


async def get_recording(
    cfg: Config,
    pool: asyncpg.Pool,
    aa: AAClient,
    call_id: int,
    rec_dur: int,
    fmt: str = "mp3",
) -> tuple[bytes, str]:
    """
    Возвращает (аудио_байты, источник).
    источник: 'aa.mts.ru' | 'infobot'
    Raises RecordingNotFoundError если нигде не нашлось.
    """
    # 1. aa.mts.ru — только если API говорит что запись есть
    if rec_dur > 0:
        try:
            data = await aa.get_record(call_id, fmt)
            await update_recording_source(pool, call_id, "aa")
            return data, "aa.mts.ru"
        except AAClientError as exc:
            log.warning("aa.mts.ru recording fetch failed call_id=%s: %s", call_id, exc)

    # 2. infobot
    data = await infobot_client.get_recording(cfg, call_id)
    if data:
        await update_recording_source(pool, call_id, "infobot")
        return data, "infobot"

    raise RecordingNotFoundError(f"Запись #{call_id} не найдена ни в aa.mts.ru, ни в infobot")
