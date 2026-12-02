"""Serverul pentru aplicația din Telegram (Mini App): pagina + un API mic.

Fiecare cerere către /api e verificată cu semnătura Telegram (initData) sau, în browser (Safari),
cu tokenul personal din web_sessions; doar utilizatorii permiși (access_control: .env + aprobați din
Telegram) pot vedea sau reda melodii.
"""

import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
import re
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Awaitable, Callable

from aiohttp import web
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.utils.web_app import safe_parse_webapp_init_data

import access_control
import audio_cache
import config
import events
import importer
import invites
import lyrics
import player_sync
from services import bg_queue
import stats as stats_mod
import themes
import web_sessions
from database import Database, source_url
from i18n import DEFAULT_LANG, LANGS, t

log = logging.getLogger("music_bot.webapp")

STATIC_DIR = config.BASE_DIR / "webapp"
ICONS = {f"/{name}": STATIC_DIR / "icons" / name for name in ("icon-192.png", "icon-512.png", "apple-touch-icon.png")}
AUDIO_LINK_TTL = 12 * 3600
INIT_DATA_TTL = 24 * 3600
PAGE_DEFAULT, PAGE_MAX = 100, 500     # paginarea bibliotecii în aplicație
LYRICS_RETRY_DAYS = 7                 # versurile negăsite se caută din nou după o săptămână
RADIO_SIZE = 20                       # câte piese pune „Radio” în coadă
SSE_PING = 20                        # secunde între „ping”-urile SSE (tunelul închide conexiunile inactive)

_LINK_SECRET = hashlib.sha256(b"audio-links:" + config.BOT_TOKEN.encode()).digest()

# Anteturi de securitate pe orice răspuns (pagină, API, audio, SSE). Scripturile/stilurile inline sunt
# în index.html, deci 'unsafe-inline' rămâne; restul e închis: API doar pe aceeași origine, coperte doar https,
# iar pagina poate fi încadrată doar de clientul web Telegram.
CSP = "; ".join((
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline' https://telegram.org",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob: https:",
    "media-src 'self' blob:",
    "connect-src 'self'",
    "font-src 'self' data:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'self' https://web.telegram.org https://*.telegram.org",
))
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


async def _security_headers(request: web.Request, response: web.StreamResponse) -> None:
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)


SendFn = Callable[[int, object], Awaitable[bool]]       # (chat_id, row) -> trimis?
DownloadFn = Callable[[int, str], Awaitable[None]]      # (chat_id, url)
LangFn = Callable[[int, str], Awaitable[None]]          # (user_id, lang)
ImportFn = Callable[[int, str], Awaitable[None]]        # (user_id, url)
FetchFn = Callable[[int, str], Awaitable[int | None]]   # (user_id, url) -> id melodie


def _sign(song_id: int, user_id: int, exp: int) -> str:
    msg = f"{song_id}:{user_id}:{exp}".encode()
    return hmac.new(_LINK_SECRET, msg, hashlib.sha256).hexdigest()[:32]


def audio_url(song_id: int, user_id: int) -> str:
    exp = int(time.time()) + AUDIO_LINK_TTL
    return f"api/audio/{song_id}?u={user_id}&exp={exp}&sig={_sign(song_id, user_id, exp)}"


_YT_ID_RE = re.compile(r"(?:[?&]v=|youtu\.be/|/shorts/|/embed/|/live/)([\w-]{11})")


def thumbnail_for(row) -> str | None:
    """Coperta melodiei: cea salvată sau, pentru YouTube, miniatura video-ului."""
    if row["thumbnail"]:
        return row["thumbnail"]
    for url in (row["webpage_url"], row["url"]):
        if url and (m := _YT_ID_RE.search(url)):
            return f"https://i.ytimg.com/vi/{m.group(1)}/mqdefault.jpg"
    return None


def can_delete(row, user_id: int) -> bool:
    """Ștergerea din biblioteca comună: doar cine a adăugat piesa, sau un admin."""
    return user_id in config.ADMIN_USER_IDS or (row["added_by"] is not None and row["added_by"] == user_id)


def _int_param(request: web.Request, name: str, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(request.query.get(name, default))))
    except ValueError:
        return default


class MusicWebApp:
    def __init__(self, bot: Bot, db: Database, send: SendFn, download: DownloadFn, set_lang: LangFn,
                 import_playlist: ImportFn, fetch_song: FetchFn):
        self.bot, self.db, self.send, self.download, self.set_lang = bot, db, send, download, set_lang
        self.import_playlist = import_playlist
        self.fetch_song = fetch_song
        # Un lock per piesă cât timp cineva o descarcă în cache; se șterge când nu mai e folosit.
        self._locks: dict[int, asyncio.Lock] = {}
        self._lock_users: dict[int, int] = {}
        self._tasks: set[asyncio.Task] = set()
        self._page: tuple | None = None   # (mtime+mărime, ETag, conținut) pentru index.html

    # ---------------------------------------------------------- utilitare

    def _song(self, row, user_id: int, liked: set[int] | None = None) -> dict:
        if liked is None:
            liked = self.db.liked_ids(user_id)
        return {
            "id": row["id"],
            "title": row["title"],
            "artist": row["artist"],
            "added": row["created_at"],
            "thumb": thumbnail_for(row),
            "src": audio_url(row["id"], user_id),
            "can_delete": can_delete(row, user_id),
            "liked": row["id"] in liked,
            "plays": row["play_count"],
            "color": row["color"] or None,
        }

    def _songs(self, rows, user_id: int) -> list[dict]:
        liked = self.db.liked_ids(user_id)   # o singură interogare pentru toată lista
        return [self._song(r, user_id, liked) for r in rows]

    def _lang(self, user_id: int) -> str:
        row = self.db.get_user(user_id)
        return (row["lang"] if row else None) or DEFAULT_LANG

    def _playlist(self, row, user_id: int | None = None, covers=None) -> dict:
        if covers is None:
            covers = self.db.playlist_songs(row["id"], limit=4)
        return {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"],
            "count": row["count"],
            "updated": row["updated_at"],
            "is_public": bool(row["is_public"]),
            "owner_name": row["owner_name"] or "",
            "mine": row["owner_id"] == user_id,
            "covers": [{"thumb": thumbnail_for(s), "seed": s["artist"] + s["title"],
                        "label": s["artist"] or s["title"]} for s in covers],
            # playlist importat: de unde („Spotify”, „Yandex Music”…) și dacă se sincronizează zilnic
            "source": (row["source_platform"] or "") if source_url(row) else None,
            "sync": bool(row["sync_enabled"]) if source_url(row) else False,
        }

    async def _body(self, request: web.Request) -> dict:
        try:
            body = await request.json()
            return body if isinstance(body, dict) else {}
        except ValueError:
            return {}

    def _own_playlist(self, request: web.Request, body: dict):
        """Playlistul din cerere, doar dacă aparține utilizatorului."""
        try:
            row = self.db.get_playlist(int(body.get("id") or request.match_info.get("id")))
        except (TypeError, ValueError):
            return None
        return row if row and row["owner_id"] == request["user_id"] else None

    @web.middleware
    async def auth(self, request: web.Request, handler):
        if not request.path.startswith("/api/") or request.path.startswith("/api/audio/"):
            return await handler(request)
        init_data = request.headers.get("X-Init-Data", "")
        if not init_data and request.path == "/api/events":
            # EventSource nu poate trimite antete → initData vine în URL, verificat la fel
            init_data = request.query.get("init", "")
        if not init_data:
            return await self._web_auth(request, handler)
        try:
            data = safe_parse_webapp_init_data(config.BOT_TOKEN, init_data)
        except ValueError:
            return web.json_response({"error": "open_in_tg"}, status=401)
        if time.time() - data.auth_date.timestamp() > INIT_DATA_TTL:
            return web.json_response({"error": "expired"}, status=401)
        if not data.user or not access_control.is_allowed(data.user.id):
            uid = data.user.id if data.user else "?"
            return web.json_response({"error": "forbidden", "id": uid}, status=403)
        request["user_id"] = data.user.id
        request["tg_user"] = data.user
        request["web_session"] = None
        return await handler(request)

    async def _web_auth(self, request: web.Request, handler):
        """Playerul din browser: tokenul personal (antet X-Web-Token; pentru SSE în URL, ?wt=)."""
        token = request.headers.get("X-Web-Token", "")
        if not token and request.path == "/api/events":
            token = request.query.get("wt", "")
        if not token:
            return web.json_response({"error": "open_in_tg"}, status=401)
        found = await asyncio.to_thread(web_sessions.resolve, token)
        if found is None:
            return web.json_response({"error": "web_expired"}, status=401)
        uid, session_id = found
        if request.path == "/api/web_link":
            # un link nou se cere doar din Telegram (dovada că omul are încă Telegram-ul lui)
            return web.json_response({"error": "open_in_tg"}, status=403)
        row = self.db.get_user(uid)
        request["user_id"] = uid
        request["tg_user"] = SimpleNamespace(id=uid, first_name=row["first_name"] if row else None,
                                             username=row["username"] if row else None)
        request["web_session"] = session_id
        return await handler(request)

    async def _json_id(self, request: web.Request):
        try:
            body = await request.json()
            return self.db.get(int(body["id"]))
        except (ValueError, KeyError, TypeError):
            return None

    async def _ensure_cached(self, row):
        song_id = row["id"]
        lock = self._locks.setdefault(song_id, asyncio.Lock())
        self._lock_users[song_id] = self._lock_users.get(song_id, 0) + 1
        try:
            async with lock:
                return await self._cache_file(row)
        finally:
            self._lock_users[song_id] -= 1
            if not self._lock_users[song_id]:
                del self._lock_users[song_id], self._locks[song_id]

    async def _cache_file(self, row):
        path = audio_cache.path_for(row["id"])          # .mp3 sau .m4a, dacă există deja
        if path.exists():
            path.touch()
            return path
        file = await self.bot.get_file(row["file_id"])   # max 20 MB prin Bot API
        # extensia reală a fișierului de pe Telegram (piesele noi pot fi .m4a)
        path = audio_cache.path_for(row["id"], Path(file.file_path or "").suffix)
        tmp = path.with_suffix(".dl")
        await self.bot.download_file(file.file_path, tmp, timeout=120)
        tmp.replace(path)
        await asyncio.to_thread(audio_cache.trim)
        return path

    # ---------------------------------------------------------- rute

    async def index(self, request: web.Request) -> web.StreamResponse:
        """Pagina, cu ETag: Telegram o revalidează și primește 304 dacă nu s-a schimbat."""
        path = STATIC_DIR / "index.html"
        st = path.stat()
        key = (st.st_mtime_ns, st.st_size)
        if not self._page or self._page[0] != key:
            body = await asyncio.to_thread(path.read_bytes)
            version = hashlib.sha256(body).hexdigest()[:32]
            # pagina își știe versiunea → se reîncarcă singură când apare una nouă (index.html, checkForUpdate)
            body = body.replace(b"__PAGE_VERSION__", version.encode())
            self._page = (key, f'"{version}"', body)
        _, etag, body = self._page
        # X-Page-Version: Cloudflare (în fața Caddy) șterge ETag-ul când comprimă → checkForUpdate citește antetul ăsta
        headers = {"ETag": etag, "X-Page-Version": etag.strip('"'), "Cache-Control": "no-cache"}
        wanted = [t.strip().removeprefix("W/") for t in request.headers.get("If-None-Match", "").split(",")]
        if etag in wanted or "*" in wanted:
            return web.Response(status=304, headers=headers)
        return web.Response(body=body, content_type="text/html", charset="utf-8", headers=headers)

    async def manifest(self, request: web.Request) -> web.Response:
        """Pentru „Adaugă pe ecranul principal” (Safari / Chrome): se deschide pe tot ecranul, ca o aplicație.

        Fără start_url: telefonul păstrează adresa curentă, cu linkul personal (#t=…) în ea.
        """
        return web.json_response({
            "name": "Music", "short_name": "Music", "display": "standalone", "scope": "./",
            "background_color": "#0f1218", "theme_color": "#0f1218",
            "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
                      {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}],
        }, content_type="application/manifest+json", headers={"Cache-Control": "public, max-age=86400"})

    async def icon(self, request: web.Request) -> web.StreamResponse:
        path = ICONS[request.path]
        return web.FileResponse(path, headers={"Cache-Control": "public, max-age=604800", "Content-Type": "image/png"})

    async def events(self, request: web.Request) -> web.StreamResponse:
        """Actualizări live (Server-Sent Events): piese noi/șterse, playlisturi, progresul importului."""
        uid = request["user_id"]
        resp = web.StreamResponse(headers={
            "Content-Type": "text/event-stream", "Cache-Control": "no-cache", "X-Accel-Buffering": "no",
        })
        await resp.prepare(request)
        q = events.bus.subscribe(uid)
        iid = request.query.get("iid")
        iid = iid if player_sync.valid_iid(iid) else None
        # (DEBUG) mai multe conexiuni = aplicația e deschisă de mai multe ori (ex. una minimizată)
        log.debug("Aplicație conectată: user %s, %s, conexiuni deschise: %s", uid,
                  "browser" if request.get("web_session") else "Telegram", events.bus.count(uid))
        try:
            await resp.write(b"retry: 3000\n: conectat\n\n")
            for state in player_sync.others(uid, iid):    # ce cântă în celelalte ferestre
                await resp.write(f"event: player\ndata: {json.dumps(state)}\n\n".encode())
            while True:
                try:
                    item = await asyncio.wait_for(q.get(), timeout=SSE_PING)
                except asyncio.TimeoutError:
                    await resp.write(b": ping\n\n")   # ține conexiunea deschisă prin tunel
                    continue
                if item is None:                      # serverul se oprește
                    break
                name, data = item
                await resp.write(f"event: {name}\ndata: {json.dumps(data)}\n\n".encode())
        except ConnectionResetError:
            pass                                      # aplicația s-a închis
        finally:
            events.bus.unsubscribe(uid, q)
            if iid:
                player_sync.gone(uid, iid)
            log.debug("Aplicație deconectată: user %s, conexiuni rămase: %s", uid, events.bus.count(uid))
        return resp

    async def me(self, request: web.Request) -> web.Response:
        tg_user = request["tg_user"]
        row = self.db.touch_user(tg_user.id, tg_user.first_name, tg_user.username)
        bot_user = await self.bot.me()
        return web.json_response({
            "id": tg_user.id,
            "name": tg_user.first_name,
            "username": tg_user.username,
            "lang": row["lang"],
            "theme": row["theme"] or themes.DEFAULT,
            "since": row["created_at"],
            "bot_username": bot_user.username,
            # Linkul t.me/bot?startapp= deschide „Main Mini App” setată în @BotFather, deci merge doar
            # cu un link fix (WEBAPP_URL). Cu tunelul rapid (link nou la fiecare pornire) folosim
            # t.me/bot?start=pl_<id>: botul răspunde cu un buton care deschide aplicația pe playlist.
            "share_mode": "startapp" if config.WEBAPP_URL else "start",
            "web": request.get("web_session") is not None,
            # fără WEBAPP_URL (tunel rapid) adresa se schimbă la repornire → linkul din Safari trebuie redeschis
            "fixed_url": bool(config.WEBAPP_URL),
            **self.db.stats(tg_user.id),
        })

    async def lang(self, request: web.Request) -> web.Response:
        try:
            lang = (await request.json())["lang"]
        except (ValueError, KeyError, TypeError):
            lang = None
        if lang not in LANGS:
            return web.json_response({"error": "bad_lang"}, status=400)
        await self.set_lang(request["user_id"], lang)
        return web.json_response({"ok": True, "lang": lang})

    async def theme(self, request: web.Request) -> web.Response:
        """Tema aleasă se ține în bază: aceeași pe orice telefon."""
        try:
            theme = (await request.json())["theme"]
        except (ValueError, KeyError, TypeError):
            theme = None
        uid = request["user_id"]
        if not themes.is_valid(theme):
            log.warning("Temă respinsă pentru %s: %r", uid, theme)
            return web.json_response({"error": "bad_theme"}, status=400)
        await asyncio.to_thread(self.db.set_theme, uid, theme)
        log.info("Tema lui %s: %s", uid, theme)
        return web.json_response({"ok": True, "theme": theme})

    # ---------------------------------------------------------------- invitații

    def _invite_json(self, row, bot_username: str) -> dict:
        return {
            "code": row["code"],
            "link": invites.link(bot_username, row["code"]),
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
            "status": invites.status(row) if "expired" in row.keys() else "active",
            "used_name": (row["used_name"] or (("@" + row["used_username"]) if row["used_username"] else None))
            if "used_name" in row.keys() else None,
            "used_access": row["used_access"] if "used_access" in row.keys() else None,
        }

    async def invites_create(self, request: web.Request) -> web.Response:
        uid = request["user_id"]
        try:
            row = await asyncio.to_thread(invites.create, uid)
        except invites.LimitReached:
            return web.json_response({"error": "invite_limit", "n": invites.MAX_ACTIVE}, status=429)
        bot_user = await self.bot.me()
        return web.json_response({**self._invite_json(row, bot_user.username), "days": invites.INVITE_DAYS})

    async def invites_list(self, request: web.Request) -> web.Response:
        uid = request["user_id"]
        rows = await asyncio.to_thread(self.db.invites_of, uid)
        bot_user = await self.bot.me()
        return web.json_response({
            "invites": [self._invite_json(r, bot_user.username) for r in rows],
            "limit": None if access_control.is_admin(uid) else invites.MAX_ACTIVE,
            "active": await asyncio.to_thread(self.db.active_invite_count, uid),
            "days": invites.INVITE_DAYS,
        })

    async def invites_revoke(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        code = body.get("code")
        if not isinstance(code, str) or not await asyncio.to_thread(invites.revoke, code, request["user_id"]):
            return web.json_response({"error": "not_found"}, status=404)
        return web.json_response({"ok": True})

    # ---------------------------------------------------------- sincronizarea ferestrelor (player_sync)

    async def player_state(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        if not player_sync.valid_iid(body.get("iid")):
            return web.json_response({"error": "bad_request"}, status=400)
        player_sync.update(request["user_id"], body["iid"], body)
        return web.json_response({"ok": True})

    async def player_poll(self, request: web.Request) -> web.Response:
        """Ce cântă celelalte ferestre + comenzile pentru fereastra asta (merge și unde SSE nu ajunge)."""
        iid = request.query.get("iid")
        if not player_sync.valid_iid(iid):
            return web.json_response({"error": "bad_request"}, status=400)
        uid = request["user_id"]
        return web.json_response({"others": player_sync.others(uid, iid), "cmds": player_sync.take_cmds(uid, iid)})

    async def player_cmd(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        if not player_sync.valid_iid(body.get("to")) or body.get("cmd") not in player_sync.COMMANDS:
            return web.json_response({"error": "bad_request"}, status=400)
        player_sync.command(request["user_id"], body["to"], body["cmd"], body.get("pos"))
        return web.json_response({"ok": True})

    # ---------------------------------------------------------- player în browser

    async def web_link(self, request: web.Request) -> web.Response:
        tg_user = request["tg_user"]          # numele rămân în bază: în browser nu avem datele Telegram
        self.db.touch_user(tg_user.id, tg_user.first_name, tg_user.username)
        token, row = await asyncio.to_thread(web_sessions.create, request["user_id"], request.headers.get("User-Agent"))
        return web.json_response({"token": token, "days": web_sessions.SESSION_DAYS, "id": row["id"]})

    async def web_sessions_list(self, request: web.Request) -> web.Response:
        rows = await asyncio.to_thread(web_sessions.sessions, request["user_id"])
        current = request.get("web_session")
        return web.json_response({"limit": web_sessions.MAX_ACTIVE, "sessions": [
            {"id": r["id"], "device": r["device"], "created_at": r["created_at"], "last_used_at": r["last_used_at"],
             "current": r["id"] == current} for r in rows]})

    async def web_sessions_revoke(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        sid = body.get("id")
        if not isinstance(sid, int) or isinstance(sid, bool):
            return web.json_response({"error": "bad_request"}, status=400)
        if not await asyncio.to_thread(web_sessions.revoke, sid, request["user_id"]):
            return web.json_response({"error": "not_found"}, status=404)
        return web.json_response({"ok": True})

    async def songs(self, request: web.Request) -> web.Response:
        """Biblioteca, pe pagini: ?limit=&offset= (și ?q= pentru căutare, ?filter=favorites)."""
        q = request.query.get("q", "").strip()
        limit = _int_param(request, "limit", PAGE_DEFAULT, 1, PAGE_MAX)
        offset = _int_param(request, "offset", 0, 0, 10**9)
        uid = request["user_id"]
        favorites = request.query.get("filter") == "favorites"
        # cerem un rând în plus ca să știm dacă mai urmează o pagină
        if favorites:
            rows = await asyncio.to_thread(self.db.favorites, uid, limit + 1, offset, q)
        elif q:
            rows = await asyncio.to_thread(self.db.search, q, limit + 1, offset)
        else:
            rows = await asyncio.to_thread(self.db.recent, limit + 1, offset)
        has_more = len(rows) > limit
        if favorites:
            total = None if q else await asyncio.to_thread(self.db.likes_count, uid)
        else:
            total = None if q else await asyncio.to_thread(self.db.count)
        return web.json_response({"songs": self._songs(rows[:limit], uid), "has_more": has_more, "total": total})

    async def songs_batch(self, request: web.Request) -> web.Response:
        """Melodiile după o listă de id-uri (aplicația reface coada salvată la redeschidere)."""
        ids = (await self._body(request)).get("ids")
        if not isinstance(ids, list):
            return web.json_response({"error": "not_found"}, status=404)
        ids = [i for i in ids if isinstance(i, int)][:1000]
        rows = await asyncio.to_thread(self.db.get_many, ids)
        return web.json_response({"songs": self._songs(rows, request["user_id"])})

    async def top(self, request: web.Request) -> web.Response:
        """Cele mai ascultate melodii din bibliotecă."""
        limit = _int_param(request, "limit", 10, 1, 50)
        rows = await asyncio.to_thread(self.db.top_played, limit)
        return web.json_response({"songs": self._songs(rows, request["user_id"])})

    async def stats(self, request: web.Request) -> web.Response:
        """Statistica utilizatorului pe o lună sau un an (ora locală), cu navigare ‹ ›."""
        uid = request["user_id"]
        first = await asyncio.to_thread(self.db.first_play_at, uid)
        first_day = stats_mod.to_local(first).date() if first else stats_mod.today()
        q = request.query
        try:
            p = stats_mod.resolve(q.get("period"), q.get("year"), q.get("month"), first_day)
        except stats_mod.BadPeriod as exc:
            log.warning("/api/stats respins pentru %s: %s", uid, exc)
            return web.json_response({"error": "bad_period"}, status=400)
        start, end = stats_mod.utc_bounds(p["period"], p["year"], p["month"])
        summary = await asyncio.to_thread(self.db.period_summary, uid, start, end)
        songs = await asyncio.to_thread(self.db.period_top_songs, uid, start, end, 5)
        artists = await asyncio.to_thread(self.db.period_top_artists, uid, start, end, 5)
        times = await asyncio.to_thread(self.db.period_play_times, uid, start, end)
        top = []
        for row, song in zip(songs, self._songs(songs, uid)):
            song["period_plays"] = row["n"]
            top.append(song)
        log.debug("/api/stats %s %s-%s: %s ascultări", uid, p["year"], p["month"], summary["plays"])
        return web.json_response({
            **p,
            "summary": summary,
            "top_songs": top,
            "top_artists": [{"artist": r["artist"], "plays": r["n"]} for r in artists],
            "activity": stats_mod.bucket(p["period"], times, p["year"], p["month"]),
        })

    async def like(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        row = self.db.get(body["id"]) if isinstance(body.get("id"), int) else None
        if not row:
            return web.json_response({"error": "not_found"}, status=404)
        liked = bool(body.get("liked", True))
        self.db.set_like(request["user_id"], row["id"], liked)
        return web.json_response({"ok": True, "liked": liked})

    async def played(self, request: web.Request) -> web.Response:
        """Aplicația anunță că o piesă a fost ascultată (după ~30 s sau până la capăt)."""
        body = await self._body(request)
        row = self.db.get(body["id"]) if isinstance(body.get("id"), int) else None
        if not row:
            return web.json_response({"error": "not_found"}, status=404)
        self.db.add_play(row["id"], request["user_id"])
        log.debug("Ascultare în aplicație: user %s, piesa %s", request["user_id"], row["id"])
        if isinstance(body.get("duration"), (int, float)) and 0 < body["duration"] < 24 * 3600:
            self.db.set_duration(row["id"], int(body["duration"]))
        return web.json_response({"ok": True})

    async def get_lyrics(self, request: web.Request) -> web.Response:
        """Versurile piesei (LRCLIB), cu cache în bază. ?duration= ajută la potrivire."""
        try:
            row = self.db.get(int(request.match_info["id"]))
        except ValueError:
            row = None
        if not row:
            return web.json_response({"error": "not_found"}, status=404)
        cached = self.db.get_lyrics(row["id"])
        if cached and (cached["found"] or cached["age_days"] < LYRICS_RETRY_DAYS):
            lyr = lyrics.Lyrics(cached["synced"], cached["plain"], bool(cached["instrumental"]))
        else:
            duration = row["duration"]
            if not duration:
                with contextlib.suppress(KeyError, ValueError):
                    duration = int(float(request.query["duration"])) or None
                if duration:
                    self.db.set_duration(row["id"], duration)
            try:
                lyr = await asyncio.to_thread(lyrics.fetch, row["artist"], row["title"], duration)
            except Exception:
                return web.json_response({"error": "lyrics_failed"}, status=502)
            self.db.save_lyrics(row["id"], lyr.synced, lyr.plain, lyr.instrumental, lyr.found)
        return web.json_response({"synced": lyr.synced, "plain": lyr.plain, "instrumental": lyr.instrumental})

    async def search_online(self, request: web.Request) -> web.Response:
        """Căutare liberă pe YouTube (ca în Spotify); marcăm ce e deja în bibliotecă."""
        q = request.query.get("q", "").strip()
        if len(q) < 2:
            return web.json_response({"results": []})
        results = await asyncio.to_thread(importer.search_youtube, q, 12)
        out = []
        uid = request["user_id"]
        liked = self.db.liked_ids(uid)
        for r in results:
            row = self.db.find_by_url(r["url"])
            out.append({**r, "song": self._song(row, uid, liked) if row else None})
        return web.json_response({"results": out})

    async def radio(self, request: web.Request) -> web.Response:
        """„Radio” de la o piesă: ~20 de piese asemănătoare (mixul YouTube Music), întâi cele din bibliotecă.

        Cele online nu se descarcă acum — aplicația le cere prin /api/fetch abia când ajung la rând.
        """
        body = await self._body(request)
        row = self.db.get(body["id"]) if isinstance(body.get("id"), int) else None
        if not row:
            return web.json_response({"error": "not_found"}, status=404)
        yt_id = next((m.group(1) for u in (row["webpage_url"], row["url"]) if u and (m := _YT_ID_RE.search(u))), None)
        try:
            if not yt_id:   # piesă venită din Spotify fără link YouTube salvat, fișier trimis etc.
                found = await asyncio.to_thread(importer.search_youtube, f"{row['artist']} {row['title']}", 1)
                yt_id = found[0]["yt_id"] if found else None
            items = await asyncio.to_thread(importer.radio, yt_id, RADIO_SIZE + 5) if yt_id else []
        except Exception:
            log.exception("Radio pentru %s", row["id"])
            items = []
        uid = request["user_id"]
        liked = self.db.liked_ids(uid)
        library, online = [], []
        for it in items:
            song = self.db.find_by_url(it["url"])
            if song and song["id"] != row["id"]:
                library.append(self._song(song, uid, liked))
            elif not song:
                online.append(it)
        online = online[:max(0, RADIO_SIZE - len(library))]
        return web.json_response({"library": library, "online": online})

    async def fetch(self, request: web.Request) -> web.Response:
        """Descarcă un rezultat YouTube în bibliotecă și îl întoarce gata de redat."""
        yt_id = str((await self._body(request)).get("yt_id") or "")
        if not re.fullmatch(r"[\w-]{11}", yt_id):
            return web.json_response({"error": "bad_link"}, status=400)
        url = f"https://www.youtube.com/watch?v={yt_id}"
        try:
            song_id = await self.fetch_song(request["user_id"], url)
        except Exception:
            log.exception("Fetch %s", url)
            song_id = None
        row = self.db.get(song_id) if song_id else None
        if not row:
            return web.json_response({"error": "fetch_failed"}, status=502)
        return web.json_response({"song": self._song(row, request["user_id"])})

    async def random(self, request: web.Request) -> web.Response:
        row = self.db.random()
        return web.json_response({"song": self._song(row, request["user_id"]) if row else None})

    async def send_queue(self, request: web.Request) -> web.Response:
        """„Ascultă în fundal”: toată coada (de la piesa curentă) trimisă în chat, pentru playerul Telegram."""
        body = await self._body(request)
        uid = request["user_id"]
        try:
            items, capped = bg_queue.normalize(body.get("items"))
        except bg_queue.BadQueue as exc:
            log.warning("/api/send_queue respins pentru %s: %s", uid, exc)
            return web.json_response({"error": "bad_queue"}, status=400)
        bg_queue.start(self.bot, uid, items, self.fetch_song, capped)
        return web.json_response({"ok": True, "total": len(items), "capped": capped})

    async def send_to_chat(self, request: web.Request) -> web.Response:
        row = await self._json_id(request)
        if not row:
            return web.json_response({"error": "not_found"}, status=404)
        body = await self._body(request)
        reason = body.get("reason") if body.get("reason") in ("button", "error", "auto") else "?"
        # [FIX] diagnostic: de ce ajunge o piesă în chat (butonul „În chat” sau eroare de redare în aplicație)
        log.info("[FIX] Trimis în chat: user %s, piesa %s, motiv %s, eroare media %s, platformă %s",
                 request["user_id"], row["id"], reason, body.get("code"), str(body.get("platform") or "?")[:20])
        ok = await self.send(request["user_id"], row)
        return web.json_response({"ok": ok})

    async def delete(self, request: web.Request) -> web.Response:
        row = await self._json_id(request)
        if not row:
            return web.json_response({"error": "not_found"}, status=404)
        uid = request["user_id"]
        if not can_delete(row, uid):
            return web.json_response(
                {"error": "delete_forbidden", "message": t(self._lang(uid), "delete_forbidden")}, status=403)
        self.db.delete(row["id"])
        audio_cache.remove(row["id"])
        return web.json_response({"ok": True})

    async def add(self, request: web.Request) -> web.Response:
        try:
            url = str((await request.json())["url"]).strip()
        except (ValueError, KeyError, TypeError):
            url = ""
        if not url.lower().startswith(("http://", "https://")):
            return web.json_response({"error": "bad_link"}, status=400)
        task = asyncio.create_task(self.download(request["user_id"], url))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return web.json_response({"ok": True})

    async def audio(self, request: web.Request) -> web.StreamResponse:
        try:
            song_id = int(request.match_info["id"])
            uid, exp = int(request.query["u"]), int(request.query["exp"])
            sig = request.query["sig"]
        except (KeyError, ValueError):
            raise web.HTTPForbidden()
        if (exp < time.time() or not access_control.is_allowed(uid)
                or not hmac.compare_digest(sig, _sign(song_id, uid, exp))):
            raise web.HTTPForbidden()
        row = self.db.get(song_id)
        if not row:
            raise web.HTTPNotFound()
        try:
            path = await self._ensure_cached(row)
        except TelegramBadRequest as exc:
            log.info("Nu pot reda %s în aplicație: %s", song_id, exc)
            raise web.HTTPRequestEntityTooLarge(max_size=20 * 1024 * 1024, actual_size=0)
        return web.FileResponse(path, headers={"Cache-Control": "private, max-age=3600",
                                               "Content-Type": audio_cache.content_type(path)})

    # ---------------------------------------------------------- playlisturi

    async def pl_import(self, request: web.Request) -> web.Response:
        url = str((await self._body(request)).get("url") or "").strip()
        if not re.match(r"(?i)^(https?://|spotify:)", url):
            return web.json_response({"error": "bad_link"}, status=400)
        task = asyncio.create_task(self.import_playlist(request["user_id"], url))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return web.json_response({"ok": True})

    async def pl_list(self, request: web.Request) -> web.Response:
        uid = request["user_id"]
        if request.query.get("scope") == "public":
            rows = self.db.public_playlists(uid)
        else:
            rows = self.db.playlists(uid)
        covers = self.db.playlist_covers([r["id"] for r in rows])   # o interogare, nu una per playlist
        return web.json_response({"playlists": [self._playlist(r, uid, covers[r["id"]]) for r in rows]})

    def _visible_playlist(self, request: web.Request, playlist_id):
        """Playlistul, dacă e al utilizatorului sau e public."""
        try:
            row = self.db.get_playlist(int(playlist_id))
        except (TypeError, ValueError):
            return None
        if row and (row["owner_id"] == request["user_id"] or row["is_public"]):
            return row
        return None

    async def pl_get(self, request: web.Request) -> web.Response:
        row = self._visible_playlist(request, request.match_info.get("id"))
        if not row:
            return web.json_response({"error": "not_found"}, status=404)
        uid = request["user_id"]
        songs = self._songs(self.db.playlist_songs(row["id"]), uid)
        return web.json_response({"playlist": self._playlist(row, uid), "songs": songs})

    async def pl_copy(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        row = self._visible_playlist(request, body.get("id"))
        if not row:
            return web.json_response({"error": "not_found"}, status=404)
        uid = request["user_id"]
        new_id = self.db.copy_playlist(row["id"], uid, row["name"])
        return web.json_response({"playlist": self._playlist(self.db.get_playlist(new_id), uid)})

    async def pl_create(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        name = str(body.get("name") or "").strip()[:100] or "Playlist"
        pid = self.db.create_playlist(request["user_id"], name)
        song_id = body.get("song_id")
        if isinstance(song_id, int) and self.db.get(song_id):
            self.db.add_to_playlist(pid, song_id)
        return web.json_response({"playlist": self._playlist(self.db.get_playlist(pid), request["user_id"])})

    async def pl_update(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        row = self._own_playlist(request, body)
        if not row:
            return web.json_response({"error": "not_found"}, status=404)
        name = str(body.get("name") or "").strip()[:100] or row["name"]
        description = (str(body.get("description") or "").strip()[:300] if "description" in body
                       else row["description"])
        self.db.update_playlist(row["id"], name, description)
        if isinstance(body.get("is_public"), bool):
            self.db.set_public(row["id"], body["is_public"])
        if isinstance(body.get("sync"), bool):
            self.db.set_sync(row["id"], body["sync"])
        if isinstance(body.get("song_ids"), list):
            ids = [i for i in body["song_ids"] if isinstance(i, int)]
            current = {s["id"] for s in self.db.playlist_songs(row["id"])}
            for removed in current - set(ids):
                self.db.remove_from_playlist(row["id"], removed)
            self.db.reorder_playlist(row["id"], [i for i in ids if i in current])
        return web.json_response({"playlist": self._playlist(self.db.get_playlist(row["id"]), request["user_id"])})

    async def pl_delete(self, request: web.Request) -> web.Response:
        row = self._own_playlist(request, await self._body(request))
        if not row:
            return web.json_response({"error": "not_found"}, status=404)
        self.db.delete_playlist(row["id"])
        return web.json_response({"ok": True})

    async def pl_add(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        row = self._own_playlist(request, body)
        song = self.db.get(body["song_id"]) if isinstance(body.get("song_id"), int) else None
        if not row or not song:
            return web.json_response({"error": "not_found"}, status=404)
        added = self.db.add_to_playlist(row["id"], song["id"])
        return web.json_response({"ok": True, "added": added})

    async def pl_remove(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        row = self._own_playlist(request, body)
        if not row or not isinstance(body.get("song_id"), int):
            return web.json_response({"error": "not_found"}, status=404)
        self.db.remove_from_playlist(row["id"], body["song_id"])
        return web.json_response({"ok": True})

    async def pl_with_song(self, request: web.Request) -> web.Response:
        try:
            song_id = int(request.query["song_id"])
        except (KeyError, ValueError):
            return web.json_response({"error": "not_found"}, status=404)
        return web.json_response({"ids": self.db.playlists_with_song(request["user_id"], song_id)})

    # ---------------------------------------------------------- pornire

    async def _close_events(self, _app: web.Application) -> None:
        events.bus.close_all()                        # conexiunile SSE se închid la oprire

    async def start(self, port: int) -> web.AppRunner:
        app = web.Application(middlewares=[self.auth])
        app.on_response_prepare.append(_security_headers)
        log.debug("[FIX] anteturi de securitate active (CSP, nosniff, no-referrer)")
        app.router.add_get("/", self.index)
        app.router.add_get("/manifest.webmanifest", self.manifest)
        for path in ICONS:
            app.router.add_get(path, self.icon)
        app.router.add_get("/api/me", self.me)
        app.router.add_get("/api/events", self.events)
        app.router.add_post("/api/lang", self.lang)
        app.router.add_post("/api/theme", self.theme)
        app.router.add_get("/api/invites", self.invites_list)
        app.router.add_post("/api/invites", self.invites_create)
        app.router.add_post("/api/invites/revoke", self.invites_revoke)
        app.router.add_post("/api/player", self.player_state)
        app.router.add_get("/api/player", self.player_poll)
        app.router.add_post("/api/player/cmd", self.player_cmd)
        app.router.add_post("/api/web_link", self.web_link)
        app.router.add_get("/api/web_sessions", self.web_sessions_list)
        app.router.add_post("/api/web_sessions/revoke", self.web_sessions_revoke)
        app.router.add_get("/api/songs", self.songs)
        app.router.add_get("/api/search_online", self.search_online)
        app.router.add_post("/api/fetch", self.fetch)
        app.router.add_post("/api/radio", self.radio)
        app.router.add_get("/api/random", self.random)
        app.router.add_get("/api/top", self.top)
        app.router.add_get("/api/stats", self.stats)
        app.router.add_post("/api/songs/batch", self.songs_batch)
        app.router.add_post("/api/like", self.like)
        app.router.add_post("/api/played", self.played)
        app.router.add_get("/api/lyrics/{id:\\d+}", self.get_lyrics)
        app.router.add_post("/api/send", self.send_to_chat)
        app.router.add_post("/api/send_queue", self.send_queue)
        app.router.add_post("/api/delete", self.delete)
        app.router.add_post("/api/add", self.add)
        app.router.add_get("/api/audio/{id}", self.audio)
        app.router.add_get("/api/playlists", self.pl_list)
        app.router.add_get("/api/playlists/with_song", self.pl_with_song)
        app.router.add_get("/api/playlists/{id:\\d+}", self.pl_get)
        app.router.add_post("/api/playlists/create", self.pl_create)
        app.router.add_post("/api/playlists/import", self.pl_import)
        app.router.add_post("/api/playlists/copy", self.pl_copy)
        app.router.add_post("/api/playlists/update", self.pl_update)
        app.router.add_post("/api/playlists/delete", self.pl_delete)
        app.router.add_post("/api/playlists/add", self.pl_add)
        app.router.add_post("/api/playlists/remove", self.pl_remove)
        app.on_shutdown.append(self._close_events)
        events.bus.bind(asyncio.get_running_loop())
        self.db.subscribe(events.bus.on_db_event)     # schimbările din bază → aplicațiile deschise
        runner = web.AppRunner(app, access_log=None, shutdown_timeout=3)
        await runner.setup()
        await web.TCPSite(runner, config.WEBAPP_HOST, port).start()
        log.info("Serverul aplicației ascultă pe http://%s:%s", config.WEBAPP_HOST, port)
        return runner
