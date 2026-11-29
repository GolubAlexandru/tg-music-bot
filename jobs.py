"""Sarcinile din fundal: backup, verificarea yt-dlp, rezumatul lunar, sincronizare, culoarea copertelor."""

import asyncio
import contextlib
import datetime as dt
import html
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

import access_control
import config
import maintenance
import stats
from i18n import month_name, t
from keyboards import app_keyboard, update_keyboard
from runtime import db, user_lang
from services.delivery import compute_color
from services.sync import sync_playlists

log = logging.getLogger("music_bot")

BACKUP_DIR = config.DATA_DIR / "backups"
MAINTENANCE_EVERY = 6 * 3600  # secunde; backup-ul se face oricum o singură dată pe zi
RECAP_LATEST_DAY = 7          # dacă botul a fost oprit pe 1, rezumatul pleacă la prima pornire până pe 7
COLOR_BACKFILL_PAUSE = 1.5    # secunde între piese, ca să nu încărcăm rețeaua la pornire


async def maintenance_loop(bot: Bot) -> None:
    """În fundal: backup zilnic al bazei + anunț pentru admini când apare un yt-dlp mai nou."""
    notified: str | None = None
    await asyncio.sleep(15)  # lăsăm întâi botul să pornească de tot
    while True:
        try:
            await asyncio.to_thread(maintenance.backup_db, config.DB_PATH, BACKUP_DIR)
        except Exception:
            log.exception("Backup-ul bazei de date a eșuat")
        try:
            current, latest = await asyncio.to_thread(maintenance.ytdlp_versions)
            if maintenance.is_newer(latest, current) and latest != notified:
                log.warning("yt-dlp %s e disponibil (instalat: %s)", latest, current)
                for admin in config.ADMIN_USER_IDS:
                    with contextlib.suppress(TelegramAPIError):  # adminul n-a pornit încă botul
                        lang = user_lang(admin)
                        await bot.send_message(admin, t(lang, "ytdlp_update", latest=latest, current=current),
                                               reply_markup=update_keyboard(lang))
                notified = latest
        except Exception:
            log.exception("Verificarea versiunii yt-dlp a eșuat")
        try:
            await send_monthly_recaps(bot)
        except Exception:
            log.exception("Rezumatul lunar a eșuat")
        try:
            await send_yearly_recaps(bot)
        except Exception:
            log.exception("Rezumatul anual a eșuat")
        try:
            await sync_playlists(bot)
        except Exception:
            log.exception("Sincronizarea playlisturilor a eșuat")
        await asyncio.sleep(MAINTENANCE_EVERY)


def previous_month(today: dt.date) -> tuple[dt.date, dt.date]:
    """(prima zi a lunii trecute, prima zi a lunii curente)."""
    first = today.replace(day=1)
    return (first - dt.timedelta(days=1)).replace(day=1), first


async def send_monthly_recaps(bot: Bot, today: dt.date | None = None) -> int:
    """Pe 1 ale lunii: fiecărui utilizator cu limbă setată, top 5 piese și top 3 artiști din luna trecută.

    Se trimite o singură dată pe lună (ținut minte în tabelul meta). Întoarce câte mesaje au plecat.
    """
    today = today or dt.date.today()
    key = f"recap:{today:%Y-%m}"
    if today.day > RECAP_LATEST_DAY or db.get_meta(key):
        return 0
    db.set_meta(key, "sent")                    # înainte de trimitere: niciodată de două ori
    month_start, _ = previous_month(today)
    start, end = stats.utc_bounds("month", month_start.year, month_start.month)   # luna locală, în UTC
    sent = 0
    for user in db.users_with_lang():
        uid, lang = user["user_id"], user["lang"]
        if not access_control.is_allowed(uid):
            continue
        plays = db.month_play_count(uid, start, end)
        if not plays:
            continue
        songs = db.month_top_songs(uid, start, end, 5)
        artists = db.month_top_artists(uid, start, end, 3)
        song_lines = "\n".join(f"{i}. {html.escape(r['artist'])} – {html.escape(r['title'])} · {r['n']}×"
                               for i, r in enumerate(songs, 1))
        artist_lines = "\n".join(f"{i}. {html.escape(r['artist'])} · {r['n']}×" for i, r in enumerate(artists, 1))
        text = t(lang, "recap", month=month_name(lang, month_start.month), year=month_start.year, plays=plays,
                 songs=song_lines, artists=artist_lines)
        with contextlib.suppress(TelegramAPIError):
            await bot.send_message(uid, text, reply_markup=app_keyboard(lang))
            sent += 1
        await asyncio.sleep(0.5)
    log.info("Rezumat lunar %s: %s mesaje", month_start.strftime("%Y-%m"), sent)
    return sent


async def send_yearly_recaps(bot: Bot, today: dt.date | None = None) -> int:
    """Între 1 și 7 ianuarie: rezumatul anului trecut (o singură dată pe an, meta `recap-year:<an>`)."""
    today = today or dt.date.today()
    year = today.year - 1
    key = f"recap-year:{year}"
    if today.month != 1 or today.day > RECAP_LATEST_DAY or db.get_meta(key):
        return 0
    db.set_meta(key, "sent")                    # înainte de trimitere: niciodată de două ori
    start, end = stats.utc_bounds("year", year)
    sent = 0
    for user in db.users_with_lang():
        uid, lang = user["user_id"], user["lang"]
        if not access_control.is_allowed(uid):
            continue
        summary = db.period_summary(uid, start, end)
        if not summary["plays"]:
            log.debug("Rezumat anual %s: %s n-a ascultat nimic", year, uid)
            continue
        songs = db.period_top_songs(uid, start, end, 5)
        artists = db.period_top_artists(uid, start, end, 5)
        months = stats.bucket("year", db.period_play_times(uid, start, end), year, None)
        best = max(months, key=lambda m: m["plays"])
        song_lines = "\n".join(f"{i}. {html.escape(r['artist'])} – {html.escape(r['title'])} · {r['n']}×"
                               for i, r in enumerate(songs, 1))
        artist_lines = "\n".join(f"{i}. {html.escape(r['artist'])} · {r['n']}×" for i, r in enumerate(artists, 1))
        text = t(lang, "recap_year", year=year, plays=summary["plays"], minutes=summary["minutes"],
                 songs_n=summary["songs"], artists_n=summary["artists"],
                 best_month=month_name(lang, int(best["key"][5:7])), songs=song_lines, artists=artist_lines)
        with contextlib.suppress(TelegramAPIError):
            await bot.send_message(uid, text, reply_markup=app_keyboard(lang))
            sent += 1
        await asyncio.sleep(0.5)
    log.info("Rezumat anual %s: %s mesaje", year, sent)
    return sent


async def color_backfill() -> None:
    """La pornire: culoarea pentru piesele mai vechi, câte una la COLOR_BACKFILL_PAUSE secunde."""
    await asyncio.sleep(20)
    done = 0
    while rows := await asyncio.to_thread(db.songs_without_color, 50):
        for row in rows:
            await compute_color(row["id"])
            done += 1
            await asyncio.sleep(COLOR_BACKFILL_PAUSE)
    if done:
        log.info("Culoarea copertei calculată pentru %s piese mai vechi", done)
