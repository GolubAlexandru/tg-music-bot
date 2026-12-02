"""Playerul în browser (Safari): linkul personal (web_sessions), autentificarea API și aplicația de pe ecranul principal."""

import asyncio
import hashlib
import hmac
import json
import re
import socket
import time
from types import SimpleNamespace
from urllib.parse import urlencode

import aiohttp
import pytest

import access_control
import config
import runtime
import web_sessions
import webapp

ADMIN, MEMBER, FRIEND = 1, 2, 777            # conftest: ALLOWED_USER_IDS=1,2 · ADMIN_USER_IDS=1


@pytest.fixture
def rdb(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "_db", None)
    db = runtime.init_db(tmp_path / "web.db")
    access_control.load()
    yield db
    db.close()
    monkeypatch.setattr(runtime, "_db", None)
    access_control._approved.clear()


def _rows(db):
    with db._connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM web_sessions ORDER BY id")]


def _set(db, sql, *args):
    with db._connect() as conn:
        conn.execute(sql, args)


# ---------------------------------------------------------------- modulul web_sessions

def test_only_hash_is_stored(rdb):
    token, row = web_sessions.create(MEMBER, "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0) Safari/604.1")
    assert len(token) >= 40
    stored = _rows(rdb)
    assert len(stored) == 1
    assert stored[0]["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
    assert token not in json.dumps(stored, default=str)
    assert stored[0]["device"] == "iPhone · Safari"
    assert web_sessions.resolve(token) == (MEMBER, row["id"])


def test_unknown_revoked_and_expired_tokens_are_rejected(rdb):
    assert web_sessions.resolve("x" * 43) is None
    assert web_sessions.resolve("") is None and web_sessions.resolve(None) is None
    t1, r1 = web_sessions.create(MEMBER)
    t2, r2 = web_sessions.create(MEMBER)
    assert web_sessions.revoke(r1["id"], MEMBER)
    assert web_sessions.resolve(t1) is None
    _set(rdb, "UPDATE web_sessions SET expires_at = datetime('now', '-1 minute') WHERE id = ?", r2["id"])
    assert web_sessions.resolve(t2) is None


def test_sliding_expiry(rdb):
    token, row = web_sessions.create(MEMBER)
    _set(rdb, "UPDATE web_sessions SET last_used_at = datetime('now', '-1 day'), "
              "expires_at = datetime('now', '+2 days') WHERE id = ?", row["id"])
    assert web_sessions.resolve(token)
    exp = _rows(rdb)[0]["expires_at"]
    with rdb._connect() as conn:
        days = conn.execute("SELECT julianday(?) - julianday('now')", (exp,)).fetchone()[0]
    assert 29.9 < days <= 30


def test_at_most_five_devices_oldest_goes(rdb):
    tokens = [web_sessions.create(MEMBER)[0] for _ in range(6)]
    assert len(web_sessions.sessions(MEMBER)) == web_sessions.MAX_ACTIVE == 5
    assert web_sessions.resolve(tokens[0]) is None
    assert all(web_sessions.resolve(t) for t in tokens[1:])


def test_revoke_only_own_session(rdb):
    _, row = web_sessions.create(MEMBER)
    assert not web_sessions.revoke(row["id"], ADMIN)
    assert len(web_sessions.sessions(MEMBER)) == 1


def test_only_allowed_users_get_a_link(rdb):
    with pytest.raises(PermissionError):
        web_sessions.create(FRIEND)


def test_removing_access_revokes_web_links(rdb):
    assert access_control.approve(FRIEND, ADMIN) == access_control.Result.OK
    token, _ = web_sessions.create(FRIEND)
    assert web_sessions.resolve(token)
    assert access_control.remove(FRIEND, ADMIN) == access_control.Result.OK
    assert web_sessions.sessions(FRIEND) == []
    assert web_sessions.resolve(token) is None
    # chiar dacă ar fi reaprobat, linkul vechi rămâne anulat
    access_control.approve(FRIEND, ADMIN)
    assert web_sessions.resolve(token) is None


def test_lost_access_without_remove_is_rejected(rdb, monkeypatch):
    token, _ = web_sessions.create(MEMBER)
    monkeypatch.setattr(access_control, "is_allowed", lambda uid: False)
    assert web_sessions.resolve(token) is None


@pytest.mark.parametrize(("ua", "label"), [
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile Safari/604.1", "iPhone · Safari"),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) CriOS/131.0 Mobile/15E148 Safari/604.1", "iPhone · Chrome"),
    ("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36", "Android · Chrome"),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36 Edg/131.0", "Windows · Edge"),
    (None, "?"),
])
def test_device_label(ua, label):
    assert web_sessions.device_label(ua) == label


# ---------------------------------------------------------------- API prin serverul real

def _init_data(user_id: int, first_name: str = "Ana") -> str:
    """initData semnat exact ca de Telegram (cu tokenul de test din conftest)."""
    fields = {"auth_date": str(int(time.time())), "query_id": "q",
              "user": json.dumps({"id": user_id, "first_name": first_name}, separators=(",", ":"))}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", config.BOT_TOKEN.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


class FakeBot:
    async def me(self):
        return SimpleNamespace(username="musicbot")


def _port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _run(db, scenario):
    async def main():
        port = _port()
        runner = await webapp.MusicWebApp(FakeBot(), db, None, None, None, None, None).start(port)
        try:
            async with aiohttp.ClientSession() as http:
                return await scenario(http, f"http://127.0.0.1:{port}")
        finally:
            await runner.cleanup()
    return asyncio.run(main())


def test_api_web_link_flow(rdb):
    async def scenario(http, base):
        tg = {"X-Init-Data": _init_data(MEMBER)}
        async with http.post(base + "/api/web_link", headers=tg, json={}) as r:
            assert r.status == 200
            link = await r.json()
        token = link["token"]
        web = {"X-Web-Token": token}
        async with http.get(base + "/api/me", headers=web) as r:
            assert r.status == 200
            me = await r.json()
        assert me["id"] == MEMBER and me["web"] is True and me["name"] == "Ana"
        async with http.get(base + "/api/me", headers=tg) as r:
            assert (await r.json())["web"] is False
        async with http.get(base + "/api/web_sessions", headers=web) as r:
            sessions = (await r.json())["sessions"]
        assert [s["current"] for s in sessions] == [True]
        # un token web nu poate face linkuri noi
        async with http.post(base + "/api/web_link", headers=web, json={}) as r:
            assert r.status == 403
        # SSE cu tokenul în URL
        async with http.get(base + "/api/events", params={"wt": token}) as r:
            assert r.status == 200 and r.headers["Content-Type"].startswith("text/event-stream")
            assert b"conectat" in await r.content.readline() + await r.content.readline()
        # alt utilizator nu poate deconecta sesiunea
        async with http.post(base + "/api/web_sessions/revoke", headers={"X-Init-Data": _init_data(ADMIN)},
                             json={"id": sessions[0]["id"]}) as r:
            assert r.status == 404
        async with http.post(base + "/api/web_sessions/revoke", headers=web, json={"id": "1"}) as r:
            assert r.status == 400
        async with http.post(base + "/api/web_sessions/revoke", headers=web, json={"id": sessions[0]["id"]}) as r:
            assert r.status == 200
        async with http.get(base + "/api/me", headers=web) as r:
            assert r.status == 401 and (await r.json())["error"] == "web_expired"
        async with http.get(base + "/api/events", params={"wt": token}) as r:
            assert r.status == 401
        return True

    assert _run(rdb, scenario)


def test_api_rejects_missing_and_bad_tokens(rdb):
    async def scenario(http, base):
        out = {}
        for name, headers in {"none": {}, "bad": {"X-Web-Token": "nope" * 12},
                              "huge": {"X-Web-Token": "a" * 500}}.items():
            async with http.get(base + "/api/songs", headers=headers) as r:
                out[name] = (r.status, (await r.json())["error"])
        return out

    out = _run(rdb, scenario)
    assert out["none"] == (401, "open_in_tg")
    assert out["bad"] == (401, "web_expired")
    assert out["huge"] == (401, "web_expired")


def test_manifest_and_icons(rdb):
    async def scenario(http, base):
        async with http.get(base + "/manifest.webmanifest") as r:
            assert r.status == 200
            assert r.headers["Content-Type"].startswith("application/manifest+json")
            manifest = json.loads(await r.text())
        icons = {}
        for path in ("/icon-192.png", "/icon-512.png", "/apple-touch-icon.png"):
            async with http.get(base + path) as r:
                icons[path] = (r.status, r.headers["Content-Type"], (await r.read())[:8])
        return manifest, icons

    manifest, icons = _run(rdb, scenario)
    assert manifest["display"] == "standalone"
    assert "start_url" not in manifest          # telefonul păstrează adresa cu linkul personal (#t=…)
    assert {i["sizes"] for i in manifest["icons"]} == {"192x192", "512x512"}
    for status, ctype, head in icons.values():
        assert status == 200 and ctype == "image/png" and head == b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------- pagina

def _page() -> str:
    return (webapp.STATIC_DIR / "index.html").read_text(encoding="utf-8")


def test_page_has_no_duplicate_ids():
    ids = re.findall(r'\sid="([^"]+)"', _page())
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    assert dupes == []


def test_page_browser_mode_guards():
    html = _page()
    assert '<link rel="manifest" href="manifest.webmanifest">' in html
    assert 'name="apple-mobile-web-app-capable"' in html
    # în browser: fără Web Audio (iOS l-ar opri în fundal) și un singur element <audio>
    assert re.search(r"function ensureAudioGraph\(\) \{\s*//[^\n]*\n\s*if \(WEB\) return;", html)
    assert re.search(r"function preloadNext\(\) \{\s*//[^\n]*\n\s*if \(WEB\) return;", html)
    assert '"X-Web-Token": webToken' in html and '"api/events?wt="' in html
    for lang_marker in ('web_open: "🌐 Deschide', 'web_open: "🌐 Open', 'web_open: "🌐 Открыть'):
        assert lang_marker in html


def test_page_carries_its_version_equal_to_etag(rdb):
    async def scenario(http, base):
        async with http.get(base + "/") as r:
            return r.headers["ETag"].strip('"'), await r.text()

    etag, html = _run(rdb, scenario)
    assert "__PAGE_VERSION__" not in html
    assert f'const PAGE_VERSION = "{etag}".startsWith' in html


def test_page_version_survives_proxies_that_drop_etag(rdb):
    """Cloudflare (bot.silvrx.site) șterge ETag-ul la compresie → versiunea vine și într-un antet propriu."""
    async def scenario(http, base):
        async with http.head(base + "/") as r:
            return r.headers.get("ETag", "").strip('"'), r.headers.get("X-Page-Version")

    etag, version = _run(rdb, scenario)
    assert version and version == etag
    html = _page()
    assert 'r.headers.get("X-Page-Version")' in html
