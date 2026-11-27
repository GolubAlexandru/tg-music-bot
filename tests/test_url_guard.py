"""url_guard: linkurile către rețeaua locală sunt respinse (fără rețea: getaddrinfo e înlocuit)."""

import asyncio
import socket

import pytest

import url_guard


def _fake_dns(mapping):
    async def getaddrinfo(host, port):
        if host not in mapping:
            raise socket.gaierror("no such host")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in mapping[host]]
    return getaddrinfo


@pytest.fixture
def dns(monkeypatch):
    mapping = {
        "www.youtube.com": ["142.250.1.1"],
        "router.home": ["192.168.1.1"],
        "rebind.example": ["93.184.216.34", "10.0.0.5"],      # o adresă publică + una privată
    }
    monkeypatch.setattr(url_guard, "_getaddrinfo", _fake_dns(mapping))
    return mapping


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8080/api/songs",
    "http://localhost/",
    "http://foo.localhost/",
    "http://192.168.1.1/",
    "http://10.1.2.3/x",
    "http://172.16.0.1/",
    "http://169.254.169.254/latest/meta-data",
    "http://[::1]/",
    "http://[::ffff:127.0.0.1]/",
    "http://0.0.0.0/",
    "http://router.home/admin",
    "http://rebind.example/",
    "ftp://example.com/file.mp3",
    "file:///C:/Windows/win.ini",
    "http:///nohost",
    "http://example.com:abc/",
])
def test_blocked(dns, url):
    assert run(url_guard.is_public_url(url)) is False


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "https://8.8.8.8/",
    "spotify:playlist:37i9dQZF1DXcBWIGoYBM5M",
    "https://unknown-host.invalid/",            # DNS eșuează → lăsăm yt-dlp să răspundă
])
def test_allowed(dns, url):
    assert run(url_guard.is_public_url(url)) is True


def test_check_link_logs_rejection(dns, caplog):
    with caplog.at_level("WARNING", logger="music_bot.url_guard"):
        assert run(url_guard.check_link("http://192.168.1.1/", 42)) is False
    assert "host=192.168.1.1 user=42" in caplog.text


def test_handle_link_rejects_before_download(dns, monkeypatch, tmp_path):
    import runtime
    from services import dispatch

    monkeypatch.setattr(runtime, "_db", None)
    runtime.init_db(tmp_path / "g.db").set_lang(1, "en")

    class FakeBot:
        def __init__(self):
            self.sent = []

        async def send_message(self, chat_id, text, **kw):
            self.sent.append(text)

    def no_download(*a, **kw):
        raise AssertionError("nu trebuia să ajungă la yt-dlp")

    monkeypatch.setattr(dispatch.dl, "resolve", no_download)
    monkeypatch.setattr(dispatch.importer, "detect", no_download)
    bot = FakeBot()
    run(dispatch.handle_link(bot, 1, "http://192.168.1.1/song.mp3"))
    assert len(bot.sent) == 1 and "local" in bot.sent[0]
    runtime.get_db().close()
    monkeypatch.setattr(runtime, "_db", None)
