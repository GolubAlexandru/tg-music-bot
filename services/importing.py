"""Importul unui playlist / album (Spotify, Apple Music, Yandex, Deezer, YouTube, SoundCloud…)."""

import asyncio
import contextlib
import html
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.utils.keyboard import InlineKeyboardBuilder

import downloader as dl
import events
import importer
import runtime
import url_guard
from i18n import t
from keyboards import app_keyboard
from runtime import active_imports, db, user_lang
from services.delivery import obtain_song

log = logging.getLogger("music_bot")


async def import_link(bot: Bot, user_id: int, url: str, force_playlist: bool = False,
                      checked: bool = False) -> None:
    """Importă un playlist/album ca playlist nou, sau trimite piesa (dacă linkul e o piesă).

    checked=True: linkul a trecut deja prin url_guard (din handle_link). Altfel (ex. /api/playlists/import
    din aplicație) îl verificăm aici.
    """
    lang = user_lang(user_id)
    if not checked and not await url_guard.check_link(url, user_id):
        await bot.send_message(user_id, t(lang, "err_private_url"))
        return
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
        # Descrierea rămâne „Platformă · link” (aplicația o ascunde), dar sincronizarea citește coloana.
        db.update_playlist(playlist_id, name, f"{col.platform_name} · {url}"[:300])
        db.set_playlist_source(playlist_id, url, col.platform_name)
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
            await asyncio.gather(*(worker() for _ in range(min(runtime.IMPORT_WORKERS, total))))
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
