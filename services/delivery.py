"""Livrarea pieselor: din cache după file_id sau descărcate cu yt-dlp și urcate pe Telegram."""

import asyncio
import contextlib
import html
import logging
import shutil
import tempfile

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import FSInputFile, Message

import audio_cache
import colors
import downloader as dl
import importer
import runtime
from i18n import t
from runtime import db, download_slots, search_slots, url_lock, user_lang
from webapp import thumbnail_for

log = logging.getLogger("music_bot")


# ---------------------------------------------------------------- culoarea copertei (pentru aplicație)

async def compute_color(song_id: int) -> None:
    row = db.get(song_id)
    if not row:
        return
    try:
        color = await asyncio.to_thread(colors.dominant_color, thumbnail_for(row))
    except Exception:
        log.warning("Culoarea copertei a eșuat pentru %s", song_id, exc_info=True)
        color = None
    db.set_color(song_id, color or "")   # '' = n-o mai încercăm


def schedule_color(song_id: int) -> None:
    """Calculează culoarea în fundal, fără să întârzie trimiterea piesei."""
    runtime.spawn_bg(compute_color(song_id))


async def cache_audio(song_id: int, path: str) -> None:
    """Păstrează MP3-ul pentru aplicație (Bot API nu dă înapoi fișiere peste 20 MB)."""
    try:
        await asyncio.to_thread(audio_cache.store, song_id, path)
    except OSError:
        log.warning("Nu pot salva în cache piesa %s", song_id, exc_info=True)


# ---------------------------------------------------------------- descărcare

async def send_by_file_id(bot: Bot, chat_id: int, row, count_play: bool = True) -> bool:
    """Retrimite o melodie salvată, fără descărcare. False dacă file_id nu mai e valid.

    count_play=False: trimiterea în masă („Ascultă în fundal”) nu se numără ca ascultare.
    """
    try:
        await bot.send_audio(chat_id, row["file_id"])
        if count_play:
            db.add_play(row["id"], chat_id)
        return True
    except TelegramBadRequest as exc:
        log.warning("file_id invalid pentru %s: %s", row["url"], exc)
        return False


async def deliver(bot: Bot, chat_id: int, url: str, canonical_url: str | None = None) -> bool:
    """Trimite melodia de la `url`: din cache dacă există, altfel o descarcă. True = trimisă."""
    async with url_lock(url):
        return await _deliver(bot, chat_id, url, canonical_url)


async def _deliver(bot: Bot, chat_id: int, url: str, canonical_url: str | None) -> bool:
    lang = user_lang(chat_id)
    for key in filter(None, (url, canonical_url)):
        cached = db.find_by_url(key)
        if cached and await send_by_file_id(bot, chat_id, cached):
            return True

    workdir = tempfile.mkdtemp(prefix="tgmusic_")
    try:
        async with download_slots:
            track = await asyncio.to_thread(dl.download, url, workdir)

        sent = await bot.send_audio(
            chat_id,
            FSInputFile(track.path, filename=track.filename),
            title=track.title,
            performer=track.artist,
            duration=track.duration,
            request_timeout=runtime.UPLOAD_TIMEOUT,
        )
        song_id = db.save(url, track.webpage_url, track.title, track.artist, sent.audio.file_id,
                          added_by=chat_id, thumbnail=track.thumbnail, duration=track.duration)
        db.add_play(song_id, chat_id)
        await cache_audio(song_id, track.path)
        schedule_color(song_id)
        return True
    except dl.DownloadFailed as exc:
        await bot.send_message(chat_id, html.escape(exc.user_message(lang)))
    except TelegramAPIError as exc:
        log.exception("Eroare Telegram la trimiterea %s", url)
        await bot.send_message(chat_id, t(lang, "err_upload", error=html.escape(str(exc))))
    except Exception:
        log.exception("Eroare neașteptată pentru %s", url)
        await bot.send_message(chat_id, t(lang, "err_unexpected"))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    return False


async def handle_playlist(bot: Bot, chat_id: int, status: Message, info: dl.LinkInfo) -> None:
    lang = user_lang(chat_id)
    urls = info.entries or []
    total = len(urls)
    name = html.escape(info.playlist_title or "playlist")
    note = ""
    if info.total_entries and info.total_entries > total:
        note = "\n" + t(lang, "playlist_note", all=info.total_entries, n=total)

    sent = 0
    for i, url in enumerate(urls, start=1):
        with contextlib.suppress(TelegramAPIError):
            await status.edit_text(f"{t(lang, 'status')}\n📃 {name}: {i}/{total}{note}")
        if await deliver(bot, chat_id, url):
            sent += 1

    await bot.send_message(chat_id, t(lang, "playlist_done", sent=sent, total=total))


# ---------------------------------------------------------------- o piesă din import (Spotify, Apple, Yandex, Deezer…)

async def obtain_song(bot: Bot, user_id: int, track: importer.SourceTrack, silent: bool) -> int | None:
    """Găsește/descarcă piesa și o urcă pe Telegram. Întoarce id-ul ei din bază (sau None).

    silent=True: mesajul audio e trimis fără notificare și șters imediat (rămâne doar file_id-ul),
    ca un import de 100 de piese să nu umple chatul.
    """
    async with url_lock(track.source_url):
        cached = db.find_by_url(track.source_url)
        if cached:
            if not silent:
                await send_by_file_id(bot, user_id, cached)
            return cached["id"]

        yt_url = track.direct_url
        if not yt_url:
            async with search_slots:
                yt_url = await asyncio.to_thread(importer.find_on_youtube, track)
        if not yt_url:
            return None
        if yt_url == track.source_url:
            return await _obtain_download(bot, user_id, track, yt_url, silent)
        # Piese diferite (ex. Spotify + Yandex) pot ajunge la același video YouTube.
        async with url_lock(yt_url):
            return await _obtain_download(bot, user_id, track, yt_url, silent)


async def _obtain_download(bot: Bot, user_id: int, track: importer.SourceTrack, yt_url: str,
                           silent: bool) -> int | None:
    cached = db.find_by_url(yt_url)
    if cached:
        if not silent:
            await send_by_file_id(bot, user_id, cached)
        return cached["id"]

    workdir = tempfile.mkdtemp(prefix="tgmusic_")
    try:
        override = {} if track.direct_url else {"title": track.title, "artist": track.artist}
        async with download_slots:
            song = await asyncio.to_thread(dl.download, yt_url, workdir, **override)
        sent = await bot.send_audio(
            user_id,
            FSInputFile(song.path, filename=song.filename),
            title=song.title,
            performer=song.artist,
            duration=song.duration,
            disable_notification=silent,
            request_timeout=runtime.UPLOAD_TIMEOUT,
        )
        if silent:
            with contextlib.suppress(TelegramAPIError):
                await sent.delete()
        song_id = db.save(track.source_url, song.webpage_url, song.title, song.artist, sent.audio.file_id,
                          added_by=user_id, thumbnail=track.thumbnail or song.thumbnail,
                          duration=song.duration or track.duration)
        if not silent:
            db.add_play(song_id, user_id)
        await cache_audio(song_id, song.path)
        schedule_color(song_id)
        return song_id
    except dl.DownloadFailed as exc:
        log.info("Import: %s - %s: %s", track.artist, track.title, exc.key)
        return None
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
