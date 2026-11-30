"""„Ascultă în fundal”: coada din aplicație trimisă în chat ca mesaje audio.

Mini App se oprește când e închisă sau când Telegram trece în fundal (limită a Telegram). Playerul
nativ Telegram, în schimb, cântă în fundal și trece singur la următorul mesaj audio din chat — deci
trimitem toată coada, în ordine, ~1 piesă pe secundă (limita Telegram pentru un chat privat).

Un singur job per utilizator: o cerere nouă o oprește pe cea veche. Mesajul de început are butonul
„Oprește trimiterea” (callback `bgq:stop`). Piesele trimise așa NU se numără ca ascultări.
"""

import asyncio
import contextlib
import logging
import re
import time
from collections.abc import Awaitable, Callable

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter

import runtime
from i18n import t
from keyboards import bg_stop_keyboard
from runtime import db, user_lang

log = logging.getLogger("music_bot.bgqueue")

MAX_ITEMS = 500
SEND_INTERVAL = 1.05          # secunde între mesaje (Telegram: ~1 mesaj/s într-un chat privat)
YT_ID = re.compile(r"^[\w-]{11}$")

FetchFn = Callable[[int, str], Awaitable[int | None]]   # (user_id, url) -> song_id

_jobs: dict[int, tuple[asyncio.Task, asyncio.Event]] = {}


class BadQueue(ValueError):
    """Coada trimisă de aplicație e goală sau are elemente invalide."""


def normalize(items) -> tuple[list[dict], bool]:
    """Validează elementele: {"id": int} sau {"yt_id": "<11 caractere>"}. Întoarce (lista ≤ MAX_ITEMS, tăiată?)."""
    if not isinstance(items, list) or not items:
        raise BadQueue("coadă goală")
    clean: list[dict] = []
    for it in items:
        if not isinstance(it, dict):
            raise BadQueue("element invalid")
        if isinstance(it.get("id"), int) and not isinstance(it.get("id"), bool) and it["id"] > 0:
            clean.append({"id": it["id"]})
        elif isinstance(it.get("yt_id"), str) and YT_ID.match(it["yt_id"]):
            clean.append({"yt_id": it["yt_id"]})
        else:
            raise BadQueue("element invalid")
    return clean[:MAX_ITEMS], len(clean) > MAX_ITEMS


def is_running(user_id: int) -> bool:
    job = _jobs.get(user_id)
    return job is not None and not job[0].done()


def stop(user_id: int) -> bool:
    """Oprește trimiterea în curs a utilizatorului. True dacă era una."""
    job = _jobs.get(user_id)
    if job is None or job[0].done():
        return False
    job[1].set()
    log.info("Trimiterea în fundal oprită de %s", user_id)
    return True


def start(bot: Bot, user_id: int, items: list[dict], fetch: FetchFn, capped: bool = False) -> asyncio.Task:
    """Pornește trimiterea (oprind-o pe cea veche a aceluiași utilizator)."""
    if stop(user_id):
        log.info("Trimitere nouă pentru %s: cea veche a fost înlocuită", user_id)
    stop_event = asyncio.Event()
    task = runtime.spawn_bg(_run(bot, user_id, items, fetch, stop_event, capped))
    _jobs[user_id] = (task, stop_event)
    return task


async def _send_one(bot: Bot, user_id: int, row) -> bool:
    from services.delivery import send_by_file_id   # aici, nu sus: delivery → webapp → bg_queue (import circular)
    for attempt in (1, 2):
        try:
            return await send_by_file_id(bot, user_id, row, count_play=False)
        except TelegramRetryAfter as exc:
            log.warning("Telegram cere pauză %ss (încercarea %s)", exc.retry_after, attempt)
            await asyncio.sleep(exc.retry_after + 0.5)
    return False


async def _run(bot: Bot, user_id: int, items: list[dict], fetch: FetchFn, stop_event: asyncio.Event,
               capped: bool) -> dict:
    lang = user_lang(user_id)
    started = time.monotonic()
    sent = skipped = 0
    header = None
    log.info("Trimitere în fundal pentru %s: %s piese%s", user_id, len(items), " (tăiată)" if capped else "")
    with contextlib.suppress(TelegramAPIError):
        header = await bot.send_message(user_id, t(lang, "bgq_start", n=len(items))
                                        + (("\n" + t(lang, "bgq_capped", max=MAX_ITEMS)) if capped else ""),
                                        reply_markup=bg_stop_keyboard(lang))
    try:
        for item in items:
            if stop_event.is_set():
                break
            song_id = item.get("id")
            if song_id is None:
                try:
                    song_id = await fetch(user_id, f"https://www.youtube.com/watch?v={item['yt_id']}")
                except Exception:
                    log.warning("Descărcarea %s a eșuat", item["yt_id"], exc_info=True)
                    song_id = None
            row = db.get(song_id) if song_id else None
            if row is None or not row["file_id"] or not await _send_one(bot, user_id, row):
                skipped += 1
                log.warning("Piesă sărită în trimiterea pentru %s: %s", user_id, item)
                continue
            sent += 1
            log.debug("Trimisă %s/%s pentru %s: %s", sent, len(items), user_id, row["id"])
            await asyncio.sleep(SEND_INTERVAL)
    finally:
        stopped = stop_event.is_set()
        if header is not None:
            with contextlib.suppress(TelegramAPIError):
                await bot.edit_message_reply_markup(chat_id=user_id, message_id=header.message_id, reply_markup=None)
        key = "bgq_stopped" if stopped else "bgq_done"
        with contextlib.suppress(TelegramAPIError):
            await bot.send_message(user_id, t(lang, key, sent=sent, skipped=skipped))
        log.info("Trimitere în fundal pentru %s %s: %s trimise, %s sărite, %.0f s", user_id,
                 "oprită" if stopped else "terminată", sent, skipped, time.monotonic() - started)
        job = _jobs.get(user_id)
        if job is not None and job[1] is stop_event:
            del _jobs[user_id]
    return {"sent": sent, "skipped": skipped, "stopped": stopped}
