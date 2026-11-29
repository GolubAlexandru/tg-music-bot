"""Anteturile de securitate ale Mini App: pe pagină și pe API, cu serverul real pornit pe 127.0.0.1."""

import asyncio
import socket

import aiohttp
import pytest

import webapp


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def _fetch(db, paths):
    port = _free_port()
    app = webapp.MusicWebApp(None, db, None, None, None, None, None)
    runner = await app.start(port)
    try:
        async with aiohttp.ClientSession() as session:
            out = {}
            for path in paths:
                async with session.get(f"http://127.0.0.1:{port}{path}") as resp:
                    out[path] = (resp.status, resp.headers)
            return out
    finally:
        await runner.cleanup()


@pytest.fixture
def responses(tmp_path):
    from database import Database
    db = Database(tmp_path / "h.db")
    try:
        return asyncio.run(_fetch(db, ["/", "/api/me"]))
    finally:
        db.close()


@pytest.mark.parametrize("path", ["/", "/api/me"])
def test_security_headers_present(responses, path):
    status, headers = responses[path]
    assert status in (200, 401)
    assert headers.get("X-Content-Type-Options") == "nosniff"
    assert headers.get("Referrer-Policy") == "no-referrer"
    csp = headers.get("Content-Security-Policy", "")
    for directive in ("default-src 'self'", "object-src 'none'", "base-uri 'self'", "connect-src 'self'"):
        assert directive in csp, directive
    # Telegram: scriptul oficial și clientul web (iframe) trebuie să meargă în continuare
    assert "https://telegram.org" in csp
    assert "frame-ancestors" in csp and "https://web.telegram.org" in csp
    # copertele vin de pe YouTube / Spotify / SoundCloud…
    assert "img-src" in csp and "https:" in csp.split("img-src", 1)[1].split(";", 1)[0]
