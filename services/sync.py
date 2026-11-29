"""Sincronizarea zilnică a playlisturilor importate: piesele noi din sursă se adaugă la final."""

import asyncio
import contextlib
import html
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

import access_control
import importer
from database import source_url
from i18n import t
from keyboards import app_keyboard
from runtime import db, user_lang
from services.delivery import obtain_song

log = logging.getLogger("music_bot")

SYNC_MAX_NEW = 200       # câte piese noi se adaugă maximum la o sincronizare
SYNC_PAUSE = 20          # secunde între playlisturi, ca să nu încărcăm Spotify / YouTube


async def sync_playlist(bot: Bot, row) -> int:
    """Recitește sursa unui playlist importat și adaugă la final piesele noi. Întoarce câte s-au adăugat."""
    url = source_url(row)
    owner = row["owner_id"]
    try:
        col = await asyncio.to_thread(importer.fetch, url)
    except Exception as exc:
        log.info("Sincronizare „%s”: nu pot citi %s (%s)", row["name"], url, exc)
        db.mark_synced(row["id"])
        return 0
    known = await asyncio.to_thread(db.known_sources, row["id"])
    new = [tr for tr in col.tracks if tr.source_url not in known and (tr.direct_url or "") not in known]
    todo, later_ones = new[:SYNC_MAX_NEW], new[SYNC_MAX_NEW:]
    added = 0
    for track in todo:                                    # în ordinea din sursă, la finalul playlistului
        try:
            song_id = await obtain_song(bot, owner, track, silent=True)
        except Exception:
            log.exception("Sincronizare: eroare la %s - %s", track.artist, track.title)
            song_id = None
        if song_id and db.add_to_playlist(row["id"], song_id):
            added += 1
    # văzute = cele deja știute + cele încercate acum (și cele negăsite, ca să nu le căutăm zilnic)
    skipped = {tr.source_url for tr in later_ones}
    db.add_sources(row["id"], [tr.source_url for tr in col.tracks if tr.source_url not in skipped])
    db.mark_synced(row["id"])
    if added:
        lang = user_lang(owner)
        with contextlib.suppress(TelegramAPIError):
            await bot.send_message(owner, t(lang, "sync_added", name=html.escape(row["name"]), n=added),
                                   reply_markup=app_keyboard(lang))
    return added


async def sync_playlists(bot: Bot) -> None:
    """O dată pe zi: playlisturile importate (cu sincronizarea pornită) sunt recitite din sursă."""
    for row in await asyncio.to_thread(db.playlists_to_sync):
        if not access_control.is_allowed(row["owner_id"]):
            db.mark_synced(row["id"])
            continue
        added = await sync_playlist(bot, row)
        log.info("Sincronizat „%s”: %s piese noi", row["name"], added)
        await asyncio.sleep(SYNC_PAUSE)
