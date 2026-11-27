"""Fișiere audio trimise direct (salvate după file_id) și recunoaștere Shazam din vocal / video."""

import asyncio
import contextlib
import html
import logging
import os
import shutil
import tempfile

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import FSInputFile, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

import audio_cache
import downloader as dl
import importer
import recognize
import runtime
from formatting import audio_meta, file_ext, fmt_duration, is_audio_document, short_label, song_label
from i18n import t
from keyboards import app_keyboard
from runtime import db
from services.delivery import cache_audio

log = logging.getLogger("music_bot")

router = Router(name="media")

TG_DOWNLOAD_LIMIT = audio_cache.TG_DOWNLOAD_LIMIT


@router.message(F.audio | F.document.func(is_audio_document))
async def on_audio_file(message: Message, lang: str) -> None:
    """MP3 / fișier audio trimis sau dat forward → îl salvăm în bibliotecă după file_id."""
    media = message.audio or message.document
    url = f"tg:{media.file_unique_id}"
    existing = db.find_by_url(url) or (db.find_by_file_id(media.file_id) if message.audio else None)
    if existing:
        await message.reply(t(lang, "file_exists", name=html.escape(f"{existing['artist']} – {existing['title']}")))
        return

    audio = message.audio
    title, artist = audio_meta(audio.title if audio else None, audio.performer if audio else None,
                               media.file_name)
    duration = audio.duration if audio else None
    file_id = media.file_id

    if not audio:
        # Un document nu poate fi trimis ca audio după file_id: îl luăm de pe Telegram și îl
        # urcăm din nou ca audio (Bot API dă înapoi doar fișiere de până la 20 MB).
        if (media.file_size or 0) > TG_DOWNLOAD_LIMIT:
            await message.reply(t(lang, "file_too_big"))
            return
        workdir = tempfile.mkdtemp(prefix="tgmusic_")
        try:
            path = f"{workdir}/{dl._safe_filename(f'{artist} - {title}')}{file_ext(media.file_name)}"
            await message.bot.download(media, destination=path, timeout=120)
            sent = await message.bot.send_audio(message.chat.id, FSInputFile(path), title=title, performer=artist,
                                                disable_notification=True, request_timeout=runtime.UPLOAD_TIMEOUT)
            with contextlib.suppress(TelegramAPIError):
                await sent.delete()
            if not sent.audio:
                await message.reply(t(lang, "file_not_audio"))
                return
            file_id, duration = sent.audio.file_id, sent.audio.duration
            song_id = db.save(url, None, title, artist, file_id, added_by=message.from_user.id, duration=duration)
            await cache_audio(song_id, path)
        except TelegramAPIError as exc:
            log.warning("Nu pot salva documentul audio %s: %s", media.file_name, exc)
            await message.reply(t(lang, "err_upload", error=html.escape(str(exc))))
            return
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
    else:
        db.save(url, None, title, artist, file_id, added_by=message.from_user.id, duration=duration)

    await message.reply(t(lang, "file_saved", name=html.escape(f"{artist} – {title}")),
                        reply_markup=app_keyboard(lang))


@router.message(F.voice | F.video_note | F.video)
async def on_recognize(message: Message, lang: str) -> None:
    """Mesaj vocal / video-notă / clip → recunoaștem piesa → butoane „Descarcă” pentru primele 3 potriviri."""
    media = message.voice or message.video_note or message.video
    if (media.file_size or 0) > TG_DOWNLOAD_LIMIT:
        await message.reply(t(lang, "shazam_too_big"))
        return
    status = await message.reply(t(lang, "shazam_listening"))
    workdir = tempfile.mkdtemp(prefix="tgmusic_")
    try:
        ext = ".ogg" if message.voice else ".mp4"
        path = os.path.join(workdir, "input" + ext)
        await message.bot.download(media, destination=path, timeout=120)
        try:
            found = await recognize.recognize(path)
        except Exception:
            log.exception("Shazam a eșuat")
            await status.edit_text(t(lang, "shazam_failed"))
            return
        if not found:
            await status.edit_text(t(lang, "shazam_none"))
            return
        query = f"{found.artist} {found.title}".strip()
        library = await asyncio.to_thread(db.search, query, 1)
        try:
            online = await asyncio.to_thread(importer.search_youtube, query, 6)
        except Exception:
            log.exception("Căutare online după Shazam: %s", query)
            online = []
        known = {u for r in library for u in (r["url"], r["webpage_url"]) if u}
        online = [o for o in online if o["url"] not in known][:3]
        kb = InlineKeyboardBuilder()
        for row in library:
            kb.button(text="🎵 " + song_label(row), callback_data=f"play:{row['id']}")
        for o in online:
            label = f"{o['artist']} – {o['title']}" if o["artist"] else o["title"]
            kb.button(text=f"⬇ {short_label(label, 48)} · {fmt_duration(o['duration'])}", callback_data=f"yt:{o['yt_id']}")
        kb.adjust(1)
        key = "shazam_found" if library or online else "shazam_found_nothing"
        await status.edit_text(t(lang, key, title=html.escape(found.title), artist=html.escape(found.artist)),
                               reply_markup=kb.as_markup() if library or online else None)
    except TelegramAPIError as exc:
        log.warning("Recunoaștere: %s", exc)
        with contextlib.suppress(TelegramAPIError):
            await status.edit_text(t(lang, "shazam_failed"))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
