"""Temele aplicației: păstrarea în bază, API-ul și potrivirea listei din themes.py cu CSS-ul din index.html."""

import asyncio
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import runtime
import themes

INDEX = Path(__file__).resolve().parent.parent / "webapp" / "index.html"
CSS_RULE = re.compile(r'\[data-theme="([a-z]+)"\]\s*\{([^}]*)\}')


@pytest.fixture
def rdb(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "_db", None)
    db = runtime.init_db(tmp_path / "themes.db")
    yield db
    db.close()
    monkeypatch.setattr(runtime, "_db", None)


def _css_themes() -> dict[str, dict[str, str]]:
    found = {}
    for tid, body in CSS_RULE.findall(INDEX.read_text(encoding="utf-8")):
        found[tid] = dict(re.findall(r"--([a-z-]+):\s*(#[0-9a-fA-F]{6})", body))
    return found


def test_ten_themes_plus_telegram_default():
    assert themes.THEMES[0] == themes.DEFAULT == "telegram"
    others = themes.THEMES[1:]
    assert len(others) == 10 and len(set(others)) == 10


def test_backend_list_matches_css_and_js():
    html = INDEX.read_text(encoding="utf-8")
    assert set(_css_themes()) == set(themes.THEMES)          # și „telegram”, pentru previzualizare
    js_list = re.search(r"const THEMES = \[([^\]]*)\]", html).group(1)
    assert [x.strip().strip('"') for x in js_list.split(",")] == list(themes.THEMES)


def _lum(h: str) -> float:
    def ch(c):
        c = int(c, 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(h[i:i + 2]) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("tid", themes.THEMES[1:])
def test_theme_colours_are_readable(tid):
    c = _css_themes()[tid]
    assert set(c) >= {"bg", "card", "text", "hint", "accent", "accent-text", "danger"}
    assert _contrast(c["text"], c["bg"]) >= 4.5
    assert _contrast(c["text"], c["card"]) >= 4.5
    assert _contrast(c["hint"], c["card"]) >= 4.5
    assert _contrast(c["accent-text"], c["accent"]) >= 4.5
    assert _contrast(c["accent"], c["card"]) >= 3
    assert _contrast(c["danger"], c["card"]) >= 3


def test_db_theme_roundtrip(rdb):
    assert rdb.get_theme(7) is None
    rdb.set_theme(7, "ocean")
    assert rdb.get_theme(7) == "ocean"
    rdb.touch_user(7, "Ana", None)                 # actualizarea numelui nu atinge tema
    assert rdb.get_theme(7) == "ocean"


def _app(rdb):
    import webapp
    return webapp.MusicWebApp(SimpleNamespace(), rdb, None, None, None, None, None)


def _post_theme(rdb, uid, payload):
    class Req:
        def __init__(self):
            self._d = {"user_id": uid}

        def __getitem__(self, k):
            return self._d[k]

        async def json(self):
            if isinstance(payload, Exception):
                raise payload
            return payload

    resp = asyncio.run(_app(rdb).theme(Req()))
    return resp.status, json.loads(resp.body)


def test_api_theme_saves_valid_and_rejects_unknown(rdb):
    assert _post_theme(rdb, 7, {"theme": "neon"}) == (200, {"ok": True, "theme": "neon"})
    assert rdb.get_theme(7) == "neon"
    for bad in ({"theme": "hacker"}, {"theme": 3}, {}, ValueError("not json")):
        status, body = _post_theme(rdb, 7, bad)
        assert status == 400 and body["error"] == "bad_theme"
    assert rdb.get_theme(7) == "neon"              # valoarea veche rămâne


def test_api_me_includes_theme(rdb):
    from aiohttp.test_utils import make_mocked_request

    class FakeBot:
        async def me(self):
            return SimpleNamespace(username="testbot")

    import webapp
    app = webapp.MusicWebApp(FakeBot(), rdb, None, None, None, None, None)

    def me(uid):
        request = make_mocked_request("GET", "/api/me")
        request["user_id"] = uid
        request["tg_user"] = SimpleNamespace(id=uid, first_name="Ana", username=None)
        return json.loads(asyncio.run(app.me(request)).body)

    assert me(8)["theme"] == "telegram"
    rdb.set_theme(8, "light")
    assert me(8)["theme"] == "light"


def test_telegram_preview_card_uses_telegram_colours():
    """Cartonașul „Telegram” din selector trebuie să arate culorile Telegram, nu pe ale temei curente."""
    html = INDEX.read_text(encoding="utf-8")
    m = re.search(r'\[data-theme="telegram"\]\s*\{([^}]*)\}', html)
    assert m, "lipsește previzualizarea cu culorile Telegram"
    body = m.group(1)
    for var, tg_var in (("--bg", "--tg-theme-secondary-bg-color"), ("--text", "--tg-theme-text-color"),
                        ("--accent", "--tg-theme-button-color")):
        assert re.search(rf"{var}:\s*var\({tg_var}", body), var
    assert 'b.dataset.theme = id;' in html and 'if (id !== "telegram") b.dataset.theme' not in html
