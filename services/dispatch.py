"""Fluxul complet pentru un link primit: import (platforme de streaming), piesă sau playlist yt-dlp."""

import asyncio
import contextlib
import html
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

import downloader as dl
import importer
import url_guard
from i18n import t
from links import single_track_url
from runtime import db, user_lang
from services.delivery import deliver, handle_playlist, send_by_file_id
from services.importing import import_link

log = logging.getLogger("music_bot")


async def handle_link(bot: Bot, chat_id: int, url: str) -> None:
    """Fluxul complet pentru un link: „⏳ Se descarcă…” → melodia/playlistul → șterge statusul."""
    if not await url_guard.check_link(url, chat_id):     # chat + /api/add din aplicație
        await bot.send_message(chat_id, t(user_lang(chat_id), "err_private_url"))
        return
    if importer.detect(url):  # Spotify, Apple Music, Yandex Music, Deezer (sau link scurt de la ele)
        await import_link(bot, chat_id, url, checked=True)
        return
    lang = user_lang(chat_id)
    status = await bot.send_message(chat_id, t(lang, "status"))
    try:
        # Același link trimis din nou → retrimitem direct, fără nicio descărcare.
        cached = db.find_by_url(url)
        if cached and await send_by_file_id(bot, chat_id, cached):
            return

        # Link evident de o singură piesă → descărcăm direct (un singur apel yt-dlp, fără resolve()).
        canonical = single_track_url(url)
        if canonical:
            await deliver(bot, chat_id, url, canonical)
            return

        try:
            info = await asyncio.to_thread(dl.resolve, url)
        except dl.DownloadFailed as exc:
            await bot.send_message(chat_id, html.escape(exc.user_message(lang)))
            return

        if info.is_playlist:
            await handle_playlist(bot, chat_id, status, info)
        else:
            await deliver(bot, chat_id, url, info.webpage_url)
    except Exception:
        log.exception("Eroare la procesarea %s", url)
        await bot.send_message(chat_id, t(lang, "err_unexpected"))
    finally:
        with contextlib.suppress(TelegramAPIError):
            await status.delete()
