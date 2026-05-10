import asyncio
import logging
from datetime import datetime

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import BufferedInputFile, Message

import db
import infobot as infobot_client
import sync as sync_module
from aa_client import AAClient
from config import Config
from recording import RecordingNotFoundError, get_recording

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

router = Router()

# Глобальные объекты, инициализируются в main()
cfg: Config
aa: AAClient


# ─────────────────────────── helpers ────────────────────────────

def _chunk(text: str, size: int = 4000):
    for i in range(0, len(text), size):
        yield text[i : i + size]


async def send_long(msg: Message, text: str, parse_mode: str = "HTML") -> None:
    for part in _chunk(text):
        await msg.answer(part, parse_mode=parse_mode)


def _fmt_dt(value) -> str:
    if not value:
        return "—"
    try:
        if isinstance(value, str):
            value = datetime.fromisoformat(value)
        return value.strftime("%d.%m %H:%M")
    except Exception:
        return str(value)[:16]


def _fmt_call_row(r) -> str:
    """Форматирование одной строки звонка из БД."""
    call_id = r["call_id"]
    an = r["an"] or "—"
    dn = r["dn"] or r["dn_name"] or "—"
    dur = r["duration"]
    rec = " 🎙" if r["rec_dur"] > 0 else ""
    mob = " 📱" if r["answered_mobile"] else ""
    dt = _fmt_dt(r["start_time"])

    if r["is_missed"]:
        icon = "❌"
    elif r["answered_mobile"]:
        icon = "📱"
    else:
        icon = "✅"

    return f"{icon} <code>#{call_id}</code> {an}→{dn} {dur}с{rec}{mob} {dt}"


# ─────────────────────────── /start /help ────────────────────────────

HELP_TEXT = (
    "Бот Автосекретарь 2.0 (aa.mts.ru)\n\n"
    "<b>Команды:</b>\n"
    "/stats [дней] — сводка звонков (по умолч. 7)\n"
    "/missed [N] — пропущенные звонки (по умолч. 20)\n"
    "/calls [N] — последние N звонков\n"
    "/record <call_id> [mp3|wav] — скачать запись\n"
    "/stt <call_id> — расшифровка разговора\n"
    "/agents — список агентов\n"
    "/queues — список очередей\n"
    "/trunks — список транков\n"
    "/sync — принудительная синхронизация"
)


@router.message(Command("start"))
async def cmd_start(msg: Message) -> None:
    await msg.answer(HELP_TEXT, parse_mode="HTML")


@router.message(Command("help"))
async def cmd_help(msg: Message) -> None:
    await msg.answer(HELP_TEXT, parse_mode="HTML")


# ─────────────────────────── /trunks ────────────────────────────

@router.message(Command("trunks"))
async def cmd_trunks(msg: Message) -> None:
    await msg.answer("Загружаю транки из aa.mts.ru…")
    try:
        trunks = await aa.get_trunks()
    except Exception as e:
        await msg.answer(f"Ошибка: {e}")
        return
    if not trunks:
        await msg.answer("Транков не найдено.")
        return
    lines = ["📡 <b>Транки:</b>"]
    for t in trunks:
        status = "✅" if t.get("provisioningStatus") else "❌"
        lines.append(f"{status} <code>{t.get('trunkId')}</code> — {t.get('name')}")
    await msg.answer("\n".join(lines), parse_mode="HTML")


# ─────────────────────────── /agents ────────────────────────────

@router.message(Command("agents"))
async def cmd_agents(msg: Message) -> None:
    pool = db.get_pool()
    rows = await db.fetch_agents(pool)
    if not rows:
        await msg.answer("Агентов нет. Попробуйте /sync")
        return
    lines = [f"👤 <b>Агенты ({len(rows)}):</b>"]
    for r in rows:
        mob = f" 📱{r['other_number']}" if r["other_number"] else ""
        short = f" ⌨️{r['short_number']}" if r["short_number"] else ""
        lines.append(f"<code>{r['agent_id']}</code> {r['name']}{short}{mob}")
    await send_long(msg, "\n".join(lines))


# ─────────────────────────── /queues ────────────────────────────

@router.message(Command("queues"))
async def cmd_queues(msg: Message) -> None:
    pool = db.get_pool()
    rows = await db.fetch_queues(pool)
    if not rows:
        await msg.answer("Очередей нет. Попробуйте /sync")
        return
    lines = [f"📋 <b>Очереди ({len(rows)}):</b>"]
    for r in rows:
        lines.append(
            f"<code>{r['queue_id']}</code> {r['name']} "
            f"| #{r['short_number']} | агентов: {r['agents_count']}"
        )
    await send_long(msg, "\n".join(lines))


# ─────────────────────────── /stats ────────────────────────────

@router.message(Command("stats"))
async def cmd_stats(msg: Message, command: CommandObject) -> None:
    try:
        days = int(command.args.strip()) if command.args and command.args.strip().isdigit() else 7
    except Exception:
        days = 7
    days = min(max(days, 1), 90)

    pool = db.get_pool()
    s = await db.fetch_stats_summary(pool, days)

    total = s["total"] or 0
    missed = s["missed"] or 0
    mobile = s["mobile"] or 0
    with_rec = s["with_recording"] or 0
    avg_dur = int(s["avg_duration"] or 0)

    answered = total - missed
    miss_pct = round(missed / total * 100) if total else 0

    text = (
        f"📊 <b>Статистика за {days} дн.</b>\n\n"
        f"Всего звонков:   <b>{total}</b>\n"
        f"✅ Отвечено:     {answered} "
        f"(из них 📱 с мобильного: {mobile})\n"
        f"❌ Пропущено:    {missed} ({miss_pct}%)\n"
        f"🎙 С записью:    {with_rec}\n"
        f"⏱ Ср. длит.:    {avg_dur}с\n\n"
        f"Показать /missed — пропущенные\n"
        f"Показать /calls — последние звонки"
    )
    await msg.answer(text, parse_mode="HTML")


# ─────────────────────────── /missed ────────────────────────────

@router.message(Command("missed"))
async def cmd_missed(msg: Message, command: CommandObject) -> None:
    try:
        limit = int(command.args.strip()) if command.args and command.args.strip().isdigit() else 20
    except Exception:
        limit = 20
    limit = min(limit, 50)

    pool = db.get_pool()
    rows = await db.fetch_missed_calls(pool, limit)
    if not rows:
        await msg.answer("Пропущенных звонков нет.")
        return
    lines = [f"❌ <b>Пропущенные ({len(rows)}):</b>"]
    for r in rows:
        lines.append(_fmt_call_row(r))
    await send_long(msg, "\n".join(lines))


# ─────────────────────────── /calls ────────────────────────────

@router.message(Command("calls"))
async def cmd_calls(msg: Message, command: CommandObject) -> None:
    try:
        limit = int(command.args.strip()) if command.args and command.args.strip().isdigit() else 20
    except Exception:
        limit = 20
    limit = min(limit, 50)

    pool = db.get_pool()
    rows = await db.fetch_recent_calls(pool, limit)
    if not rows:
        await msg.answer("Звонков нет. Попробуйте /sync")
        return
    lines = [f"📞 <b>Последние звонки ({len(rows)}):</b>"]
    for r in rows:
        lines.append(_fmt_call_row(r))
    await send_long(msg, "\n".join(lines))


# ─────────────────────────── /record ────────────────────────────

@router.message(Command("record"))
async def cmd_record(msg: Message, command: CommandObject) -> None:
    args = (command.args or "").split()
    if not args:
        await msg.answer("Использование: /record <call_id> [mp3|wav]")
        return
    try:
        call_id = int(args[0])
    except ValueError:
        await msg.answer("call_id должен быть числом.")
        return

    fmt = "mp3"
    if len(args) >= 2 and args[1].lower() in ("mp3", "wav"):
        fmt = args[1].lower()

    pool = db.get_pool()
    row = await db.fetch_call(pool, call_id)

    if row is None:
        await msg.answer(f"Звонок #{call_id} не найден в БД. Попробуйте /sync")
        return

    rec_dur = row["rec_dur"]

    # Быстрая проверка: нет записи ни там ни там
    if rec_dur == 0 and not cfg.infobot_enabled:
        mob_note = " (отвечено с мобильного — запись не ведётся)" if row["answered_mobile"] else ""
        await msg.answer(f"Запись для звонка #{call_id} отсутствует{mob_note}.")
        return

    await msg.answer(f"Ищу запись #{call_id}…")
    try:
        data, source = await get_recording(cfg, pool, aa, call_id, rec_dur, fmt)
    except RecordingNotFoundError as e:
        await msg.answer(str(e))
        return
    except Exception as e:
        await msg.answer(f"Ошибка: {e}")
        return

    an = row["an"] or "?"
    dn = row["dn"] or row["dn_name"] or "?"
    dt = _fmt_dt(row["start_time"])
    caption = f"🎙 Запись #{call_id}\n{an} → {dn} | {dt}\nИсточник: {source}"

    file = BufferedInputFile(data, filename=f"call_{call_id}.{fmt}")
    await msg.answer_audio(file, caption=caption)


# ─────────────────────────── /stt ────────────────────────────

@router.message(Command("stt"))
async def cmd_stt(msg: Message, command: CommandObject) -> None:
    if not command.args or not command.args.strip().isdigit():
        await msg.answer("Использование: /stt <call_id>")
        return
    call_id = int(command.args.strip())
    await msg.answer(f"Получаю расшифровку #{call_id}…")
    try:
        result = await aa.get_stt(call_id)
    except Exception as e:
        await msg.answer(f"Ошибка: {e}")
        return

    if not result:
        await msg.answer("Расшифровка не найдена.")
        return

    text = result.get("text") or result.get("result") or ""
    if not text:
        if isinstance(result, list):
            text = "\n".join(
                f"<b>{r.get('speaker','?')}:</b> {r.get('text','')}" for r in result
            )
        else:
            text = str(result)

    await send_long(msg, f"💬 <b>Расшифровка #{call_id}:</b>\n{text}")


# ─────────────────────────── /sync ────────────────────────────

@router.message(Command("sync"))
async def cmd_sync(msg: Message) -> None:
    await msg.answer("Запускаю синхронизацию с aa.mts.ru…")
    pool = db.get_pool()
    try:
        await sync_module.sync_once(pool, aa, cfg)
        s = await db.fetch_stats_summary(pool, cfg.sync_days)
        await msg.answer(
            f"✅ Синхронизация завершена.\n"
            f"Звонков в БД (за {cfg.sync_days} дн.): {s['total'] or 0}"
        )
    except Exception as e:
        await msg.answer(f"Ошибка синхронизации: {e}")


# ─────────────────────────── main ────────────────────────────

async def main() -> None:
    global cfg, aa

    cfg = Config.from_env()
    aa = AAClient(cfg)

    pool = await db.init_pool(cfg)
    await infobot_client.init_infobot_pool(cfg)

    bot = Bot(token=cfg.bot_token)
    dp = Dispatcher()
    dp.include_router(router)

    # Первичная синхронизация при старте
    asyncio.create_task(sync_module.sync_loop(pool, aa, cfg))

    log.info(
        "Bot started | domain=%s trunk=%s infobot=%s",
        cfg.domain,
        cfg.trunk_id,
        "enabled" if cfg.infobot_enabled else "disabled",
    )

    try:
        await dp.start_polling(bot, allowed_updates=["message"])
    finally:
        await db.close_pool()
        await infobot_client.close_infobot_pool()


if __name__ == "__main__":
    asyncio.run(main())
