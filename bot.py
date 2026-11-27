"""Bot personal de Telegram: trimite-i un link și primești melodia ca MP3."""

import asyncio
import contextlib
import datetime as dt
import html
import logging
import os
import re
import shutil
import sys
import tempfile
from logging.handlers import RotatingFileHandler
from urllib.parse import parse_qs, urlparse
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    FSInputFile,
    InlineKeyboardMarkup,
    InlineQuery,
    InlineQueryResultCachedAudio,
    KeyboardButton,
    MenuButtonDefault,
    MenuButtonWebApp,
    Message,
    ReplyKeyboardMarkup,
    TelegramObject,
    User,
    WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

import audio_cache
import colors
import config
import downloader as dl
import events
import importer
import instance_lock
import maintenance
import recognize
import tunnel
from database import Database, source_url
from i18n import COMMAND_KEYS, COMMAND_NAMES, DEFAULT_LANG, LANGS, all_variants, month_name, normalize_lang, t
from webapp import MusicWebApp, thumbnail_for

log = logging.getLogger("music_bot")

URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
UPLOAD_TIMEOUT = 300  # secunde, pentru fișiere mari

db = Database(config.DB_PATH)
download_slots = asyncio.Semaphore(2)  # maximum 2 descărcări simultan
search_slots = asyncio.Semaphore(4)    # maximum 4 căutări YouTube simultan (la import)
IMPORT_WORKERS = 6                     # piese procesate deodată la import: căutările și descărcările se suprapun
router = Router()
webapp_url: str | None = None  # linkul aplicației (Mini App), dacă a pornit

# Un lock per URL: același link cerut de două ori simultan se descarcă o singură dată,
# a doua cerere așteaptă și retrimite apoi după file_id.
active_imports: dict[int, tuple[int, asyncio.Event]] = {}  # playlist_id → (user_id, „oprește”)
_url_locks: dict[str, asyncio.Lock] = {}
_url_waiting: dict[str, int] = {}


@contextlib.asynccontextmanager
async def url_lock(url: str):
    lock = _url_locks.setdefault(url, asyncio.Lock())
    _url_waiting[url] = _url_waiting.get(url, 0) + 1
    try:
        async with lock:
            yield
    finally:
        _url_waiting[url] -= 1
        if not _url_waiting[url]:  # nimeni nu mai folosește linkul → eliberăm memoria
            del _url_waiting[url], _url_locks[url]


# ---------------------------------------------------------------- culoarea copertei (pentru aplicație)

_bg_tasks: set[asyncio.Task] = set()
COLOR_BACKFILL_PAUSE = 1.5  # secunde între piese, ca să nu încărcăm rețeaua la pornire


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
    task = asyncio.create_task(compute_color(song_id))
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)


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


async def cache_audio(song_id: int, path: str) -> None:
    """Păstrează MP3-ul pentru aplicație (Bot API nu dă înapoi fișiere peste 20 MB)."""
    try:
        await asyncio.to_thread(audio_cache.store, song_id, path)
    except OSError:
        log.warning("Nu pot salva în cache piesa %s", song_id, exc_info=True)


def user_lang(user_id: int) -> str:
    row = db.get_user(user_id)
    return row["lang"] if row and row["lang"] else DEFAULT_LANG


# ---------------------------------------------------------------- tastaturi

def main_menu(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_history")), KeyboardButton(text=t(lang, "btn_random"))],
            [KeyboardButton(text=t(lang, "btn_search")), KeyboardButton(text=t(lang, "btn_profile")),
             KeyboardButton(text=t(lang, "btn_help"))],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder=t(lang, "placeholder"),
    )


def lang_keyboard(current: str | None = None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for code, label in LANGS.items():
        kb.button(text=f"✓ {label}" if code == current else label, callback_data=f"lang:{code}")
    kb.adjust(3)
    return kb.as_markup()


def app_keyboard(lang: str) -> InlineKeyboardMarkup | None:
    if not webapp_url:
        return None
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "app_btn"), web_app=WebAppInfo(url=webapp_url))
    return kb.as_markup()


def song_label(row) -> str:
    label = f"{row['artist']} – {row['title']}"
    return label if len(label) <= 60 else label[:59] + "…"


def songs_keyboard(rows) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for row in rows:
        kb.button(text=song_label(row), callback_data=f"play:{row['id']}")
    kb.adjust(1)
    return kb.as_markup()


# ---------------------------------------------------------------- acces privat + limbă

class AccessMiddleware(BaseMiddleware):
    """Doar ID-urile din ALLOWED_USER_IDS trec; utilizatorii noi aleg întâi limba."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user: User | None = data.get("event_from_user")
        if user is None:
            return None

        if user.id not in config.ALLOWED_USER_IDS:
            text = t(normalize_lang(user.language_code), "your_id", id=user.id)
            if isinstance(event, Message):
                await event.answer(text)
            elif isinstance(event, CallbackQuery):
                await event.answer(re.sub(r"<[^>]+>", "", text), show_alert=True)
            return None

        row = db.touch_user(user.id, user.first_name, user.username)
        lang = row["lang"]
        if lang is None:
            choosing = isinstance(event, CallbackQuery) and (event.data or "").startswith("lang:")
            if not choosing:
                if isinstance(event, Message):
                    await event.answer(t(None, "choose_lang"), reply_markup=lang_keyboard())
                elif isinstance(event, CallbackQuery):
                    await event.answer()
                    await event.message.answer(t(None, "choose_lang"), reply_markup=lang_keyboard())
                return None

        data["lang"] = lang
        return await handler(event, data)


# ---------------------------------------------------------------- limbă / profil

async def set_menu_button(bot: Bot, chat_id: int, lang: str) -> None:
    if not webapp_url:
        return
    with contextlib.suppress(TelegramAPIError):
        await bot.set_chat_menu_button(
            chat_id=chat_id,
            menu_button=MenuButtonWebApp(text=t(lang, "menu_btn"), web_app=WebAppInfo(url=webapp_url)),
        )


async def send_help(bot: Bot, chat_id: int, lang: str) -> None:
    buttons = {k: t(lang, k) for k in ("btn_history", "btn_random", "btn_search", "btn_profile", "btn_help")}
    me = await bot.me()  # aiogram îl ține minte după primul apel
    await bot.send_message(chat_id, t(lang, "help", bot=me.username, **buttons), reply_markup=main_menu(lang))
    if kb := app_keyboard(lang):
        await bot.send_message(chat_id, t(lang, "app_prompt"), reply_markup=kb)


async def apply_language(bot: Bot, user_id: int, new_lang: str) -> None:
    """Salvează limba și actualizează meniul. Folosit din chat și din aplicație."""
    first_time = not (db.get_user(user_id) or {"lang": None})["lang"]
    db.set_lang(user_id, new_lang)
    await set_menu_button(bot, user_id, new_lang)
    if first_time:
        await bot.send_message(user_id, t(new_lang, "lang_set"))
        await send_help(bot, user_id, new_lang)
    else:
        await bot.send_message(user_id, t(new_lang, "lang_set"), reply_markup=main_menu(new_lang))


def format_date(sql_ts: str | None) -> str:
    if not sql_ts:
        return "—"
    y, m, d = sql_ts[:10].split("-")
    return f"{d}.{m}.{y}"


async def send_profile(message: Message, user: User, lang: str) -> None:
    row = db.get_user(user.id)
    stats = db.stats(user.id)
    name = html.escape(user.full_name)
    if user.username:
        name += f" (@{html.escape(user.username)})"
    text = t(lang, "profile", name=name, id=user.id, lang=LANGS[lang],
             added=stats["added"], total=stats["total"], since=format_date(row["created_at"] if row else None))

    kb = InlineKeyboardBuilder()
    for code, label in LANGS.items():
        kb.button(text=f"✓ {label}" if code == lang else label, callback_data=f"lang:{code}")
    sizes = [3]
    if webapp_url:
        kb.button(text=t(lang, "app_btn"), web_app=WebAppInfo(url=webapp_url))
        sizes.append(1)
    kb.adjust(*sizes)
    await message.answer(text, reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("lang:"))
async def cb_lang(callback: CallbackQuery, lang: str | None) -> None:
    new_lang = callback.data.split(":", 1)[1]
    if new_lang not in LANGS:
        await callback.answer()
        return
    if new_lang == lang:
        await callback.answer(t(lang, "lang_set"))
        return
    await callback.answer()
    with contextlib.suppress(TelegramAPIError):
        await callback.message.delete()
    await apply_language(callback.bot, callback.from_user.id, new_lang)


@router.message(Command("limba", "language", "lang"))
async def cmd_language(message: Message, lang: str) -> None:
    await message.answer(t(lang, "choose_lang"), reply_markup=lang_keyboard(lang))


@router.message(Command("profil", "profile"))
@router.message(F.text.in_(all_variants("btn_profile")))
async def cmd_profile(message: Message, lang: str) -> None:
    await send_profile(message, message.from_user, lang)


# ---------------------------------------------------------------- descărcare

async def send_by_file_id(bot: Bot, chat_id: int, row) -> bool:
    """Retrimite o melodie salvată, fără descărcare. False dacă file_id nu mai e valid."""
    try:
        await bot.send_audio(chat_id, row["file_id"])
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
            request_timeout=UPLOAD_TIMEOUT,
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


# ---------------------------------------------------------------- import (Spotify, Apple, Yandex, Deezer…)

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
            request_timeout=UPLOAD_TIMEOUT,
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


async def import_link(bot: Bot, user_id: int, url: str, force_playlist: bool = False) -> None:
    """Importă un playlist/album ca playlist nou, sau trimite piesa (dacă linkul e o piesă)."""
    lang = user_lang(user_id)
    status = await bot.send_message(user_id, t(lang, "import_reading"))
    try:
        try:
            col = await asyncio.to_thread(importer.fetch, url)
        except dl.DownloadFailed as exc:
            await bot.send_message(user_id, html.escape(exc.user_message(lang)))
            return

        # O singură piesă → o trimitem în chat (dacă nu cerem explicit un playlist).
        if col.kind == "track" and not force_playlist:
            with contextlib.suppress(TelegramAPIError):
                await status.edit_text(t(lang, "status"))
            track = col.tracks[0]
            try:
                if await obtain_song(bot, user_id, track, silent=False) is None:
                    name = f"{track.artist} - {track.title}" if track.artist else track.title
                    await bot.send_message(user_id, t(lang, "import_not_found", name=html.escape(name)))
            except TelegramAPIError as exc:
                await bot.send_message(user_id, t(lang, "err_upload", error=html.escape(str(exc))))
            return

        name = col.name[:100]
        playlist_id = db.create_playlist(user_id, name)
        db.update_playlist(playlist_id, name, f"{col.platform_name} · {url}"[:300])
        total = len(col.tracks)
        note = t(lang, "import_limit", all=col.total, n=total) if col.total > total else ""
        ok, missing = 0, []
        last_edit = 0.0
        stop = asyncio.Event()
        active_imports[playlist_id] = (user_id, stop)
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "import_stop_btn"), callback_data=f"impstop:{playlist_id}")
        stop_kb = kb.as_markup()

        last_push = 0.0

        async def progress(done: int, force: bool = False) -> None:
            nonlocal last_edit, last_push
            now = asyncio.get_running_loop().time()
            if force or now - last_push >= 1:          # în aplicație: max o dată pe secundă
                last_push = now
                events.bus.publish(user_id, "import_progress", {
                    "playlist_id": playlist_id, "name": name, "done": done, "total": total,
                    "ok": ok, "fail": done - ok})
            if stop.is_set() or (not force and now - last_edit < 3):  # în chat: max o editare la 3 s
                return
            last_edit = now
            with contextlib.suppress(TelegramAPIError):
                await status.edit_text(t(lang, "import_progress", name=html.escape(name),
                                         platform=col.platform_name, done=done, total=total,
                                         ok=ok, fail=done - ok, note=note),
                                       reply_markup=stop_kb)

        # Mai multe piese deodată (căutările: max 4, descărcările: max 2, prin semafoare), dar în
        # playlist intră strict în ordinea din sursă: piesa i se adaugă doar după piesele 0..i-1.
        results: dict[int, int | None] = {}
        next_pos = 0
        done = 0
        positions = iter(range(total))   # comun tuturor: fiecare poziție e luată o singură dată

        def add_ready() -> None:
            nonlocal next_pos
            while next_pos in results:
                if results[next_pos]:
                    db.add_to_playlist(playlist_id, results[next_pos])
                next_pos += 1

        async def worker() -> None:
            nonlocal done, ok
            for i in positions:
                if stop.is_set():          # „Oprește”: nu mai pornim piese noi
                    return
                track = col.tracks[i]
                try:
                    song_id = await obtain_song(bot, user_id, track, silent=True)
                except Exception:
                    log.exception("Import: eroare la %s - %s", track.artist, track.title)
                    song_id = None
                results[i] = song_id
                done += 1
                if song_id:
                    ok += 1
                add_ready()
                await progress(done)

        try:
            await progress(0, force=True)
            await asyncio.gather(*(worker() for _ in range(min(IMPORT_WORKERS, total))))
        finally:
            active_imports.pop(playlist_id, None)
            # Oprit (sau eroare): adăugăm și piesele terminate de după o poziție neterminată, tot în ordine.
            for i in sorted(results):
                if i >= next_pos and results[i]:
                    db.add_to_playlist(playlist_id, results[i])
            db.add_sources(playlist_id, [col.tracks[i].source_url for i in results])
            events.bus.publish(user_id, "import_done", {
                "playlist_id": playlist_id, "name": name, "ok": ok, "total": total, "stopped": stop.is_set()})
        for i in sorted(results):
            if not results[i]:
                tr = col.tracks[i]
                missing.append(f"• {tr.artist} - {tr.title}" if tr.artist else f"• {tr.title}")

        if stop.is_set():
            text = t(lang, "import_stopped", name=html.escape(name), ok=ok, done=done, total=total)
        else:
            text = t(lang, "import_done", name=html.escape(name), platform=col.platform_name, ok=ok, total=total)
        if missing:
            shown = missing[:15] + (["…"] if len(missing) > 15 else [])
            text += t(lang, "import_missing", list=html.escape("\n".join(shown)))
        await bot.send_message(user_id, text, reply_markup=app_keyboard(lang))
    except Exception:
        log.exception("Eroare la importul %s", url)
        await bot.send_message(user_id, t(lang, "err_unexpected"))
    finally:
        with contextlib.suppress(TelegramAPIError):
            await status.delete()


@router.callback_query(F.data.startswith("impstop:"))
async def cb_import_stop(callback: CallbackQuery, lang: str) -> None:
    """Butonul „Oprește” de pe mesajul de progres al importului."""
    try:
        entry = active_imports.get(int(callback.data.split(":", 1)[1]))
    except ValueError:
        entry = None
    if not entry or entry[0] != callback.from_user.id:
        await callback.answer(t(lang, "import_not_running"), show_alert=True)
        return
    entry[1].set()
    await callback.answer(t(lang, "import_stopping"))
    with contextlib.suppress(TelegramAPIError):
        await callback.message.edit_text(callback.message.html_text + "\n\n" + t(lang, "import_stopping"))


_YT_SINGLE = re.compile(r"^https?://(?:www\.|m\.|music\.)?youtube\.com/(?:watch\?(?:[^#]*&)?v=|shorts/)([\w-]{11})(?![\w-])", re.I)
_YTB_SINGLE = re.compile(r"^https?://(?:www\.)?youtu\.be/([\w-]{11})(?![\w-])", re.I)
_SC_SINGLE = re.compile(r"^https?://(?:www\.|m\.)?soundcloud\.com/([\w-]+)/([\w-]+)/?(?:[?#].*)?$", re.I)
# Primul segment care nu e un artist / al doilea care nu e o piesă (pagini de profil, liste etc.)
_SC_NOT_ARTIST = {"discover", "stream", "you", "search", "charts", "upload", "pages", "mobile", "settings", "messages"}
_SC_NOT_TRACK = {"sets", "likes", "tracks", "albums", "reposts", "followers", "following", "comments",
                 "popular-tracks", "toptracks", "spotlight", "playlists"}


def single_track_url(url: str) -> str | None:
    """Linkul canonic dacă `url` e sigur o singură piesă (YouTube / YouTube Music / SoundCloud), altfel None.

    Atunci sărim peste dl.resolve(): un singur apel yt-dlp în loc de două.
    """
    query = parse_qs(urlparse(url).query)
    if "list" in query:                      # video + playlist → lăsăm fluxul obișnuit
        return None
    if m := (_YT_SINGLE.match(url) or _YTB_SINGLE.match(url)):
        return f"https://www.youtube.com/watch?v={m.group(1)}"
    m = _SC_SINGLE.match(url)
    if m and m.group(1).lower() not in _SC_NOT_ARTIST and m.group(2).lower() not in _SC_NOT_TRACK:
        return f"https://soundcloud.com/{m.group(1)}/{m.group(2)}"
    return None


async def handle_link(bot: Bot, chat_id: int, url: str) -> None:
    """Fluxul complet pentru un link: „⏳ Se descarcă…” → melodia/playlistul → șterge statusul."""
    if importer.detect(url):  # Spotify, Apple Music, Yandex Music, Deezer (sau link scurt de la ele)
        await import_link(bot, chat_id, url)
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


# ---------------------------------------------------------------- comenzi

@router.message(CommandStart(deep_link=True, magic=F.args.regexp(r"^pl_\d+$")))
async def cmd_start_playlist(message: Message, command: CommandObject, lang: str) -> None:
    """Link de playlist distribuit (t.me/bot?start=pl_<id>) → buton care deschide aplicația pe el."""
    row = db.get_playlist(int(command.args[3:]))
    if not row or (row["owner_id"] != message.from_user.id and not row["is_public"]):
        await message.answer(t(lang, "shared_pl_missing"))
        return
    if not webapp_url:
        await message.answer(t(lang, "app_off"))
        return
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "shared_pl_open"), web_app=WebAppInfo(url=f"{webapp_url}?pl={row['id']}"))
    await message.answer(t(lang, "shared_pl", name=html.escape(row["name"]), owner=html.escape(row["owner_name"] or "—"),
                           count=row["count"]), reply_markup=kb.as_markup())


@router.message(CommandStart())
@router.message(Command("meniu", "menu", "help"))
@router.message(F.text.in_(all_variants("btn_help")))
async def cmd_start(message: Message, lang: str) -> None:
    await send_help(message.bot, message.chat.id, lang)


@router.message(Command("app"))
async def cmd_app(message: Message, lang: str) -> None:
    if kb := app_keyboard(lang):
        await message.answer(t(lang, "app_open"), reply_markup=kb)
    else:
        await message.answer(t(lang, "app_off"))


@router.message(F.text.in_(all_variants("btn_search")))
async def btn_search(message: Message, lang: str) -> None:
    await message.answer(t(lang, "search_prompt"), reply_markup=main_menu(lang))


@router.message(Command("istoric", "history"))
@router.message(F.text.in_(all_variants("btn_history")))
async def cmd_history(message: Message, lang: str) -> None:
    rows = db.recent(20)
    if not rows:
        await message.answer(t(lang, "library_empty"))
        return
    await message.answer(t(lang, "history_title"), reply_markup=songs_keyboard(rows))


def _fmt_duration(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


async def do_search(message: Message, query: str, lang: str) -> None:
    """Ca în Spotify: întâi ce ai în bibliotecă (🎵), apoi toate melodiile de pe YouTube (🌐)."""
    rows = await asyncio.to_thread(db.search, query, 5)
    with contextlib.suppress(TelegramAPIError):
        await message.bot.send_chat_action(message.chat.id, "typing")
    try:
        online = await asyncio.to_thread(importer.search_youtube, query, 10)
    except Exception:
        log.exception("Căutare online: %s", query)
        online = []
    known = {r["webpage_url"] for r in rows} | {r["url"] for r in rows}
    online = [o for o in online if o["url"] not in known][:8]

    q = html.escape(query)
    if not rows and not online:
        await message.answer(t(lang, "search_none", q=q))
        return
    kb = InlineKeyboardBuilder()
    for row in rows:
        kb.button(text="🎵 " + song_label(row), callback_data=f"play:{row['id']}")
    for o in online:
        label = f"{o['artist']} – {o['title']}" if o["artist"] else o["title"]
        label = label if len(label) <= 52 else label[:51] + "…"
        kb.button(text=f"🌐 {label} · {_fmt_duration(o['duration'])}", callback_data=f"yt:{o['yt_id']}")
    kb.adjust(1)
    await message.answer(t(lang, "search_results", q=q) + "\n" + t(lang, "search_legend"),
                         reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("yt:"))
async def cb_youtube(callback: CallbackQuery, lang: str) -> None:
    """Rezultat de pe YouTube apăsat în chat → îl descarcă și îl trimite (și îl salvează)."""
    yt_id = callback.data.split(":", 1)[1]
    await callback.answer(t(lang, "status"))
    if re.fullmatch(r"[\w-]{11}", yt_id):
        await handle_link(callback.bot, callback.message.chat.id, f"https://www.youtube.com/watch?v={yt_id}")


@router.message(Command("cauta", "search"))
async def cmd_search(message: Message, command: CommandObject, lang: str) -> None:
    query = (command.args or "").strip()
    if not query:
        await btn_search(message, lang)
        return
    await do_search(message, query, lang)


@router.message(Command("random"))
@router.message(F.text.in_(all_variants("btn_random")))
async def cmd_random(message: Message, lang: str) -> None:
    row = db.random()
    if not row:
        await message.answer(t(lang, "library_empty"))
        return
    if not await send_by_file_id(message.bot, message.chat.id, row):
        await message.answer(t(lang, "resend_fail"))


@router.callback_query(F.data.startswith("play:"))
async def cb_play(callback: CallbackQuery, lang: str) -> None:
    try:
        row = db.get(int(callback.data.split(":", 1)[1]))
    except ValueError:
        row = None
    if not row:
        await callback.answer(t(lang, "song_missing"), show_alert=True)
        return
    await callback.answer()
    if not await send_by_file_id(callback.bot, callback.message.chat.id, row):
        await callback.message.answer(t(lang, "resend_fail"))


@router.message(F.text)
async def on_text(message: Message, lang: str) -> None:
    match = URL_RE.search(message.text)
    if not match:
        if message.text.startswith("/"):
            await message.answer(t(lang, "unknown_cmd"), reply_markup=main_menu(lang))
        else:
            await do_search(message, message.text, lang)
        return
    await handle_link(message.bot, message.chat.id, match.group(0).rstrip(".,;)>]"))


# ---------------------------------------------------------------- fișiere audio trimise direct

AUDIO_EXTENSIONS = (".mp3", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wav")
TG_DOWNLOAD_LIMIT = audio_cache.TG_DOWNLOAD_LIMIT


def is_audio_document(doc) -> bool:
    name = (doc.file_name or "").lower()
    return (doc.mime_type or "").startswith("audio/") or name.endswith(AUDIO_EXTENSIONS)


def audio_meta(title: str | None, performer: str | None, file_name: str | None) -> tuple[str, str]:
    """(titlu, artist) din etichetele fișierului sau, dacă lipsesc, din numele lui („Artist - Titlu.mp3”)."""
    stem = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", file_name or "").replace("_", " ").strip()
    stem = re.sub(r"^\d{1,3}\s*[.\-–)]\s*", "", stem)            # „01 - ”, „02. ” la început
    guess_artist, guess_title = "", stem
    for sep in (" - ", " – ", " — "):
        if sep in stem:
            guess_artist, guess_title = (x.strip() for x in stem.split(sep, 1))
            break
    title = (title or "").strip() or guess_title or "Necunoscut"
    artist = (performer or "").strip() or guess_artist or "Necunoscut"
    return title[:200], artist[:200]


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
            path = f"{workdir}/{dl._safe_filename(f'{artist} - {title}')}{_ext(media.file_name)}"
            await message.bot.download(media, destination=path, timeout=120)
            sent = await message.bot.send_audio(message.chat.id, FSInputFile(path), title=title, performer=artist,
                                                disable_notification=True, request_timeout=UPLOAD_TIMEOUT)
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


def _ext(file_name: str | None) -> str:
    m = re.search(r"\.[A-Za-z0-9]{2,4}$", file_name or "")
    return m.group(0).lower() if m else ".mp3"


# ---------------------------------------------------------------- recunoaștere (Shazam) din vocal / video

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
            label = label if len(label) <= 48 else label[:47] + "…"
            kb.button(text=f"⬇ {label} · {_fmt_duration(o['duration'])}", callback_data=f"yt:{o['yt_id']}")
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


# ---------------------------------------------------------------- mod inline (@bot text)

INLINE_PAGE = 50  # limita Telegram pentru un răspuns inline


@router.inline_query()
async def on_inline(query: InlineQuery) -> None:
    """@bot <text> în orice chat → melodiile din bibliotecă, trimise direct după file_id."""
    if query.from_user.id not in config.ALLOWED_USER_IDS:
        await query.answer([], is_personal=True, cache_time=300)
        return
    try:
        offset = max(0, int(query.offset or 0))
    except ValueError:
        offset = 0
    text = query.query.strip()
    if text:
        rows = await asyncio.to_thread(db.search, text, INLINE_PAGE + 1, offset)
    else:
        rows = await asyncio.to_thread(db.recent, INLINE_PAGE + 1, offset)
    results = [InlineQueryResultCachedAudio(id=str(r["id"]), audio_file_id=r["file_id"])
               for r in rows[:INLINE_PAGE]]
    next_offset = str(offset + INLINE_PAGE) if len(rows) > INLINE_PAGE else ""
    await query.answer(results, is_personal=True, cache_time=10, next_offset=next_offset)


@router.message()
async def on_other(message: Message, lang: str) -> None:
    await message.answer(t(lang, "send_link"))


# ---------------------------------------------------------------- pornire

async def start_webapp(bot: Bot):
    """Pornește serverul aplicației și (dacă e nevoie) tunelul. Întoarce (runner, proces_tunel)."""
    global webapp_url
    web_app = MusicWebApp(
        bot, db,
        send=lambda chat_id, row: send_by_file_id(bot, chat_id, row),
        download=lambda chat_id, url: handle_link(bot, chat_id, url),
        set_lang=lambda user_id, lang: apply_language(bot, user_id, lang),
        # Din aplicație, orice playlist (inclusiv YouTube / SoundCloud) devine playlist în aplicație.
        import_playlist=lambda user_id, url: import_link(bot, user_id, url),
        fetch_song=lambda user_id, url: obtain_song(
            bot, user_id, importer.SourceTrack(title="", artist="", source_url=url, direct_url=url), silent=True),
    )
    try:
        runner = await web_app.start(config.WEBAPP_PORT)
    except OSError as exc:
        log.error("Nu pot porni serverul aplicației pe portul %s: %s", config.WEBAPP_PORT, exc)
        return None, None

    tunnel_proc = None
    url = config.WEBAPP_URL
    if not url and config.CLOUDFLARED_PATH:
        try:
            tunnel_proc, url = await tunnel.start_quick_tunnel(config.CLOUDFLARED_PATH, config.WEBAPP_PORT)
        except Exception as exc:
            log.error("Tunelul Cloudflare n-a pornit: %s", exc)
    if not url:
        log.warning("Aplicația din Telegram e dezactivată (nu am link HTTPS public).")
        with contextlib.suppress(TelegramAPIError):
            await bot.set_chat_menu_button(menu_button=MenuButtonDefault())
        return runner, tunnel_proc

    webapp_url = url.rstrip("/") + "/"
    await bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(text=t(DEFAULT_LANG, "menu_btn"), web_app=WebAppInfo(url=webapp_url))
    )
    for user in db.users_with_lang():
        await set_menu_button(bot, user["user_id"], user["lang"])
    log.info("Aplicația e disponibilă la %s", webapp_url)
    return runner, tunnel_proc


async def set_commands(bot: Bot) -> None:
    def commands(lang: str) -> list[BotCommand]:
        return [BotCommand(command=name, description=t(lang, key))
                for name, key in zip(COMMAND_NAMES[lang], COMMAND_KEYS)]

    await bot.set_my_commands(commands(DEFAULT_LANG))
    for lang in LANGS:
        await bot.set_my_commands(commands(lang), language_code=lang)


BACKUP_DIR = config.BASE_DIR / "backups"
MAINTENANCE_EVERY = 6 * 3600  # secunde; backup-ul se face oricum o singură dată pe zi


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
                        await bot.send_message(admin, t(user_lang(admin), "ytdlp_update",
                                                        latest=latest, current=current))
                notified = latest
        except Exception:
            log.exception("Verificarea versiunii yt-dlp a eșuat")
        try:
            await send_monthly_recaps(bot)
        except Exception:
            log.exception("Rezumatul lunar a eșuat")
        try:
            await sync_playlists(bot)
        except Exception:
            log.exception("Sincronizarea playlisturilor a eșuat")
        await asyncio.sleep(MAINTENANCE_EVERY)


RECAP_LATEST_DAY = 7     # dacă botul a fost oprit pe 1, rezumatul pleacă la prima pornire până pe 7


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
    month_start, month_end = previous_month(today)
    start, end = month_start.isoformat(), month_end.isoformat()
    sent = 0
    for user in db.users_with_lang():
        uid, lang = user["user_id"], user["lang"]
        if uid not in config.ALLOWED_USER_IDS:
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
        if row["owner_id"] not in config.ALLOWED_USER_IDS:
            db.mark_synced(row["id"])
            continue
        added = await sync_playlist(bot, row)
        log.info("Sincronizat „%s”: %s piese noi", row["name"], added)
        await asyncio.sleep(SYNC_PAUSE)


def setup_logging() -> None:
    """Jurnal în consolă și în logs/bot.log (util când botul pornește din Task Scheduler)."""
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    (config.BASE_DIR / "logs").mkdir(exist_ok=True)
    file_handler = RotatingFileHandler(config.BASE_DIR / "logs" / "bot.log", maxBytes=2 * 1024 * 1024,
                                       backupCount=3, encoding="utf-8")
    console = logging.StreamHandler()
    for handler in (file_handler, console):
        handler.setFormatter(fmt)
    logging.basicConfig(level=config.LOG_LEVEL, handlers=[file_handler, console])


ALREADY_RUNNING_EXIT = 3   # start_bot.bat nu repornește botul la codul ăsta
LOCK_PATH = config.BASE_DIR / "bot.lock"


async def main() -> None:
    setup_logging()
    lock = instance_lock.InstanceLock(LOCK_PATH)
    if not lock.acquire():
        log.error("Botul rulează deja (PID %s); a doua copie nu pornește.",
                  instance_lock.read_owner_pid(LOCK_PATH) or "?")
        sys.exit(ALREADY_RUNNING_EXIT)
    log.info("Blocare obținută: %s (PID %s)", LOCK_PATH.name, os.getpid())
    if not config.FFMPEG_PATH:
        sys.exit("[EROARE] Nu găsesc ffmpeg. Instalează-l sau setează FFMPEG_PATH în .env.")

    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.message.outer_middleware(AccessMiddleware())
    dp.callback_query.outer_middleware(AccessMiddleware())
    dp.include_router(router)

    await set_commands(bot)
    runner, tunnel_proc = await start_webapp(bot)
    log.info("Botul pornește. Utilizatori permiși: %s", sorted(config.ALLOWED_USER_IDS))
    maint = asyncio.create_task(maintenance_loop(bot))  # nu blochează pornirea
    backfill = asyncio.create_task(color_backfill())
    try:
        await dp.start_polling(bot)
    finally:
        maint.cancel()
        backfill.cancel()
        if tunnel_proc and tunnel_proc.returncode is None:
            tunnel_proc.kill()
        if runner:
            await runner.cleanup()
        lock.release()


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
