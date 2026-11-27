"""Comportamentul actual al downloader.py (fără rețea, fără ffmpeg)."""

import pytest

import downloader as dl


# ---------------------------------------------------------------- bitrate / mărime

def test_choose_bitrate_without_duration_is_max():
    assert dl.choose_bitrate(None) == 192
    assert dl.choose_bitrate(0) == 192


@pytest.mark.parametrize("seconds, kbps", [
    (4 * 60, 192),        # piesă obișnuită
    (30 * 60, 192),
    (40 * 60, 160),       # la 192 nu mai încape în 50 MB
    (60 * 60, 112),
    (4200, 96),           # ~70 min: ultimul bitrate permis
])
def test_choose_bitrate_by_duration(seconds, kbps):
    assert dl.choose_bitrate(seconds) == kbps


def test_choose_bitrate_too_long_returns_none():
    assert dl.choose_bitrate(4300) is None
    assert dl.choose_bitrate(3 * 3600) is None


def test_estimated_bytes_formula():
    assert dl.estimated_bytes(128, 100) == pytest.approx(128 * 1000 / 8 * 100 * 1.03 + 128 * 1024)


def test_chosen_bitrate_always_fits():
    for seconds in range(60, 4300, 37):
        kbps = dl.choose_bitrate(seconds)
        if kbps:
            assert dl.estimated_bytes(kbps, seconds) <= dl.MAX_FILE_BYTES


# ---------------------------------------------------------------- erori yt-dlp → chei i18n

@pytest.mark.parametrize("message, key", [
    ("Sign in to confirm your age", "err_age"),
    ("Sign in to confirm you're not a bot", "err_bot"),
    ("This video is private", "err_private"),
    ("Video not available in your country", "err_geo"),
    ("The uploader has not made this video available in your country", "err_geo"),   # mesajul real yt-dlp
    ("This video is geo restricted", "err_geo"),
    ("Unsupported URL: https://example.com", "err_invalid"),
    ("Video unavailable. This video has been removed", "err_unavailable"),
    ("This live event will begin in a few moments", "err_live"),
    ("Read timed out", "err_network"),
    ("something completely different", "err_generic"),
])
def test_friendly_error(message, key):
    assert dl.friendly_error(Exception(message)) == key


def test_download_failed_keeps_key_and_params():
    exc = dl.DownloadFailed("err_too_big", name="A - B", kbps=96, size="60.0")
    assert exc.key == "err_too_big"
    assert exc.params == {"name": "A - B", "kbps": 96, "size": "60.0"}


# ---------------------------------------------------------------- metadate / nume

def test_metadata_prefers_track_and_artist_fields():
    assert dl._metadata({"track": "Song", "artist": "Band", "title": "ignored"}) == ("Song", "Band")


def test_metadata_splits_artist_dash_title():
    assert dl._metadata({"title": "Artist - Song"}) == ("Song", "Artist")


def test_metadata_strips_topic_suffix():
    assert dl._metadata({"title": "Song", "uploader": "Band - Topic"}) == ("Song", "Band")


def test_metadata_falls_back_to_unknown():
    assert dl._metadata({}) == ("Necunoscut", "Necunoscut")


def test_safe_filename():
    assert dl._safe_filename('a/b:c*?"<>|d') == "a b c d"
    assert dl._safe_filename("   ") == "melodie"
    assert len(dl._safe_filename("x" * 500)) == 120


@pytest.mark.parametrize("info, ext", [
    ({"requested_downloads": [{"acodec": "mp4a.40.2", "ext": "m4a"}]}, ".m4a"),
    ({"requested_downloads": [{"acodec": "mp3", "ext": "mp3"}]}, ".mp3"),
    ({"requested_downloads": [{"acodec": "none", "ext": "mp3"}]}, ".mp3"),
    ({"requested_downloads": [{"acodec": "opus", "ext": "webm"}]}, None),
    ({"acodec": "aac"}, ".m4a"),
])
def test_copy_target(info, ext):
    assert dl._copy_target(info) == ext


# ---------------------------------------------------------------- respingere înainte de descărcare

class _FakeYDL:
    """Înlocuiește yt_dlp.YoutubeDL: întoarce `meta` și ține minte ce s-a cerut."""

    calls: list = []
    meta: dict = {}

    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=False):
        _FakeYDL.calls.append(("extract_info", download))
        return dict(_FakeYDL.meta)

    def sanitize_info(self, info, remove_private_keys=False):
        return info

    def process_ie_result(self, info, download=True):
        _FakeYDL.calls.append(("process_ie_result", download))
        raise RuntimeError("stop: download reached")


@pytest.fixture
def fake_ydl(monkeypatch):
    _FakeYDL.calls = []
    monkeypatch.setattr(dl.yt_dlp, "YoutubeDL", _FakeYDL)
    return _FakeYDL


def test_max_duration_matches_choose_bitrate():
    assert dl.choose_bitrate(dl.MAX_DURATION_SECONDS) == 96
    assert dl.choose_bitrate(dl.MAX_DURATION_SECONDS + 1) is None
    assert 65 * 60 < dl.MAX_DURATION_SECONDS < 75 * 60


def test_too_long_is_rejected_without_download(fake_ydl, tmp_path):
    fake_ydl.meta = {"title": "Artist - 3h Mix", "duration": 3 * 3600}
    with pytest.raises(dl.DownloadFailed) as exc:
        dl.download("https://x", str(tmp_path))
    assert exc.value.key == "err_too_big"
    assert exc.value.params["name"] == "Artist - 3h Mix"
    assert exc.value.params["kbps"] == 96
    assert fake_ydl.calls == [("extract_info", False)]


def test_too_long_uses_override_names(fake_ydl, tmp_path):
    fake_ydl.meta = {"title": "whatever", "duration": 5 * 3600}
    with pytest.raises(dl.DownloadFailed) as exc:
        dl.download("https://x", str(tmp_path), title="Clean", artist="Band")
    assert exc.value.params["name"] == "Band - Clean"


@pytest.mark.parametrize("meta", [{"is_live": True}, {"live_status": "is_upcoming"}])
def test_live_is_rejected_without_download(fake_ydl, tmp_path, meta):
    fake_ydl.meta = {"title": "Stream", **meta}
    with pytest.raises(dl.DownloadFailed) as exc:
        dl.download("https://x", str(tmp_path))
    assert exc.value.key == "err_live"
    assert fake_ydl.calls == [("extract_info", False)]


@pytest.mark.parametrize("duration", [5 * 60, None])
def test_normal_track_proceeds_to_single_download(fake_ydl, tmp_path, duration):
    fake_ydl.meta = {"title": "Song", "duration": duration}
    with pytest.raises(RuntimeError, match="download reached"):
        dl.download("https://x", str(tmp_path))
    assert fake_ydl.calls == [("extract_info", False), ("process_ie_result", True)]


def test_ytdlp_errors_still_mapped(monkeypatch, tmp_path):
    class Boom(_FakeYDL):
        def extract_info(self, url, download=False):
            raise dl.DownloadError("ERROR: This video is private")
    monkeypatch.setattr(dl.yt_dlp, "YoutubeDL", Boom)
    with pytest.raises(dl.DownloadFailed) as exc:
        dl.download("https://x", str(tmp_path))
    assert exc.value.key == "err_private"
