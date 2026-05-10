from datetime import datetime

import asyncpg
from config import Config


def _parse_dt(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None

_pool: asyncpg.Pool | None = None


async def init_pool(cfg: Config) -> asyncpg.Pool:
    global _pool
    _pool = await asyncpg.create_pool(cfg.database_url, min_size=2, max_size=10)
    return _pool


def get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("DB pool not initialised")
    return _pool


async def close_pool() -> None:
    if _pool:
        await _pool.close()


# ── Агенты ──────────────────────────────────────────────────────────────────

async def upsert_agents(pool: asyncpg.Pool, agents: list[dict]) -> None:
    async with pool.acquire() as conn:
        await conn.executemany(
            """
            INSERT INTO agents
                (agent_id, name, login, trunk_id, office_position,
                 role, short_number, sim_number, other_number, synced_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,NOW())
            ON CONFLICT (agent_id) DO UPDATE SET
                name            = EXCLUDED.name,
                login           = EXCLUDED.login,
                trunk_id        = EXCLUDED.trunk_id,
                office_position = EXCLUDED.office_position,
                role            = EXCLUDED.role,
                short_number    = EXCLUDED.short_number,
                sim_number      = EXCLUDED.sim_number,
                other_number    = EXCLUDED.other_number,
                synced_at       = EXCLUDED.synced_at
            """,
            [
                (
                    a["agentId"],
                    a.get("name"),
                    a.get("login"),
                    a.get("trunkId"),
                    a.get("officePosition"),
                    a.get("role", 0),
                    a.get("shortNumber", ""),
                    a.get("simNumber", ""),
                    a.get("otherNumber", ""),
                )
                for a in agents
            ],
        )


async def get_mobile_numbers(pool: asyncpg.Pool) -> set[str]:
    rows = await pool.fetch(
        "SELECT other_number FROM agents WHERE other_number != '' AND other_number IS NOT NULL"
    )
    return {r["other_number"] for r in rows}


async def fetch_agents(pool: asyncpg.Pool) -> list[asyncpg.Record]:
    return await pool.fetch("SELECT * FROM agents ORDER BY name")


# ── Очереди ─────────────────────────────────────────────────────────────────

async def upsert_queues(pool: asyncpg.Pool, queues: list[dict]) -> None:
    async with pool.acquire() as conn:
        await conn.executemany(
            """
            INSERT INTO queues (queue_id, name, short_number, calling_type, agents_count, synced_at)
            VALUES ($1,$2,$3,$4,$5,NOW())
            ON CONFLICT (queue_id) DO UPDATE SET
                name         = EXCLUDED.name,
                short_number = EXCLUDED.short_number,
                calling_type = EXCLUDED.calling_type,
                agents_count = EXCLUDED.agents_count,
                synced_at    = EXCLUDED.synced_at
            """,
            [
                (
                    q["queueId"],
                    q.get("name"),
                    q.get("short"),
                    q.get("callingType", 0),
                    q.get("agentsCount", 0),
                )
                for q in queues
            ],
        )


async def fetch_queues(pool: asyncpg.Pool) -> list[asyncpg.Record]:
    return await pool.fetch("SELECT * FROM queues ORDER BY name")


# ── Звонки ──────────────────────────────────────────────────────────────────

def _is_missed(call: dict, mobile_numbers: set[str]) -> bool:
    """
    Пропущенный = никто не ответил (duration == 0).
    Если duration == 0 но AN-номер — это мобильный агента,
    значит агент перезвонил сам — тоже не пропущенный.
    """
    if call.get("duration", 0) > 0:
        return False
    if call.get("an", "") in mobile_numbers:
        return False
    return True


def _answered_mobile(call: dict) -> bool:
    """duration > 0 но записи нет → ответили с мобильного (запись не ведётся)."""
    return call.get("duration", 0) > 0 and call.get("recDur", 0) == 0


async def upsert_calls(
    pool: asyncpg.Pool,
    calls: list[dict],
    mobile_numbers: set[str],
) -> int:
    """Возвращает количество обработанных строк."""
    if not calls:
        return 0
    async with pool.acquire() as conn:
        await conn.executemany(
            """
            INSERT INTO calls
                (call_id, start_time, trunk_id, an, an_name, dn, dn_name, via,
                 duration, wait, rec_dur, rel,
                 is_missed, answered_mobile, synced_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,NOW())
            ON CONFLICT (call_id) DO UPDATE SET
                duration        = EXCLUDED.duration,
                wait            = EXCLUDED.wait,
                rec_dur         = EXCLUDED.rec_dur,
                rel             = EXCLUDED.rel,
                is_missed       = EXCLUDED.is_missed,
                answered_mobile = EXCLUDED.answered_mobile,
                synced_at       = EXCLUDED.synced_at
            """,
            [
                (
                    c["callId"],
                    _parse_dt(c.get("startTime")),
                    c.get("trunkId"),
                    c.get("an"),
                    c.get("anName"),
                    c.get("dn"),
                    c.get("dnName"),
                    c.get("via"),
                    c.get("duration", 0),
                    c.get("wait", 0),
                    c.get("recDur", 0),
                    c.get("rel", 0),
                    _is_missed(c, mobile_numbers),
                    _answered_mobile(c),
                )
                for c in calls
            ],
        )
    return len(calls)


async def fetch_missed_calls(
    pool: asyncpg.Pool, limit: int = 20
) -> list[asyncpg.Record]:
    return await pool.fetch(
        """
        SELECT * FROM calls
        WHERE is_missed = TRUE
        ORDER BY start_time DESC
        LIMIT $1
        """,
        limit,
    )


async def fetch_recent_calls(
    pool: asyncpg.Pool, limit: int = 20
) -> list[asyncpg.Record]:
    return await pool.fetch(
        "SELECT * FROM calls ORDER BY start_time DESC LIMIT $1",
        limit,
    )


async def fetch_call(pool: asyncpg.Pool, call_id: int) -> asyncpg.Record | None:
    return await pool.fetchrow("SELECT * FROM calls WHERE call_id = $1", call_id)


async def update_recording_source(
    pool: asyncpg.Pool, call_id: int, source: str
) -> None:
    await pool.execute(
        "UPDATE calls SET recording_source = $1 WHERE call_id = $2",
        source,
        call_id,
    )


async def fetch_stats_summary(pool: asyncpg.Pool, days: int = 7) -> dict:
    row = await pool.fetchrow(
        """
        SELECT
            COUNT(*)                                          AS total,
            COUNT(*) FILTER (WHERE is_missed)                AS missed,
            COUNT(*) FILTER (WHERE answered_mobile)          AS mobile,
            COUNT(*) FILTER (WHERE rec_dur > 0)              AS with_recording,
            ROUND(AVG(duration) FILTER (WHERE duration > 0)) AS avg_duration
        FROM calls
        WHERE start_time >= NOW() - ($1 || ' days')::interval
        """,
        str(days),
    )
    return dict(row)
