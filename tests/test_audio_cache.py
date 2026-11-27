"""audio_cache: cache local în folder temporar."""

import os
import time

import pytest

import audio_cache


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(audio_cache, "CACHE_DIR", tmp_path)
    return tmp_path


def _file(cache, name, size, age):
    path = cache / name
    path.write_bytes(b"x" * size)
    t = time.time() - age
    os.utime(path, (t, t))
    return path


def test_path_for_existing_and_new(cache):
    assert audio_cache.path_for(5) == cache / "5.mp3"
    (cache / "6.m4a").write_bytes(b"a")
    assert audio_cache.path_for(6) == cache / "6.m4a"
    assert audio_cache.path_for(7, ".MP4") == cache / "7.m4a"
    assert audio_cache.path_for(8, "ogg") == cache / "8.mp3"


def test_content_type():
    assert audio_cache.content_type(audio_cache.CACHE_DIR / "1.mp3") == "audio/mpeg"
    assert audio_cache.content_type(audio_cache.CACHE_DIR / "1.m4a") == "audio/mp4"


def test_store_replaces_other_extension(cache, tmp_path_factory):
    (cache / "3.mp3").write_bytes(b"old")
    src = tmp_path_factory.mktemp("src") / "audio.m4a"
    src.write_bytes(b"new")
    audio_cache.store(3, src)
    assert not (cache / "3.mp3").exists()
    assert (cache / "3.m4a").read_bytes() == b"new"
    audio_cache.remove(3)
    assert not (cache / "3.m4a").exists()


def test_trim_removes_small_and_old_first(cache, monkeypatch):
    monkeypatch.setattr(audio_cache, "TG_DOWNLOAD_LIMIT", 100)
    monkeypatch.setattr(audio_cache, "CACHE_MAX_BYTES", 250)
    old_small = _file(cache, "1.mp3", 80, age=300)
    new_small = _file(cache, "2.mp3", 80, age=10)
    big = _file(cache, "3.mp3", 150, age=500)          # > limita Telegram → păstrat cât se poate
    audio_cache.trim()
    assert not old_small.exists()
    assert new_small.exists() and big.exists()


def test_trim_never_removes_large_files(cache, monkeypatch, caplog):
    monkeypatch.setattr(audio_cache, "TG_DOWNLOAD_LIMIT", 100)
    monkeypatch.setattr(audio_cache, "CACHE_MAX_BYTES", 250)
    monkeypatch.setattr(audio_cache, "_last_over_limit_warn", -10**9)
    small = _file(cache, "1.mp3", 50, age=10)
    big1 = _file(cache, "2.mp3", 150, age=900)
    big2 = _file(cache, "3.mp3", 150, age=800)
    with caplog.at_level("WARNING", logger="music_bot.cache"):
        audio_cache.trim()
    assert not small.exists()                      # mic: se poate lua din nou de pe Telegram
    assert big1.exists() and big2.exists()          # mari: de neînlocuit
    assert "nu se șterg" in caplog.text
    caplog.clear()
    with caplog.at_level("WARNING", logger="music_bot.cache"):
        audio_cache.trim()                          # al doilea avertisment e limitat în timp
    assert caplog.text == ""


def test_stats(cache, monkeypatch):
    monkeypatch.setattr(audio_cache, "TG_DOWNLOAD_LIMIT", 100)
    _file(cache, "1.mp3", 50, age=0)
    _file(cache, "2.m4a", 150, age=0)
    assert audio_cache.stats() == {"total_bytes": 200, "files": 2, "protected_files": 1}


def test_cache_limit_comes_from_config():
    import config
    assert audio_cache.CACHE_MAX_BYTES == config.CACHE_MAX_MB * 1024 * 1024


def test_trim_noop_under_limit(cache, monkeypatch):
    monkeypatch.setattr(audio_cache, "CACHE_MAX_BYTES", 10_000)
    f = _file(cache, "1.mp3", 100, age=0)
    audio_cache.trim()
    assert f.exists()
