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
