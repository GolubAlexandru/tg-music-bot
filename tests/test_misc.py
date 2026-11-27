"""maintenance, events și funcțiile pure din importer (fără rețea)."""

import asyncio
import sqlite3

import events
import importer
import maintenance
from importer import SourceTrack


# ---------------------------------------------------------------- maintenance

def test_is_newer():
    assert maintenance.is_newer("2026.11.23", "2026.10.1")
    assert not maintenance.is_newer("2026.10.1", "2026.10.1")
    assert not maintenance.is_newer(None, "2026.10.1")


def test_backup_db_once_per_day_and_rotation(tmp_path):
    src = tmp_path / "songs.db"
    sqlite3.connect(src).execute("CREATE TABLE t (x)").connection.close()
    backups = tmp_path / "backups"
    backups.mkdir()
    for day in range(1, 5):
        (backups / f"songs-2020-01-0{day}.db").write_bytes(b"old")

    made = maintenance.backup_db(src, backups, keep=2)
    assert made is not None and made.exists()
    assert maintenance.backup_db(src, backups, keep=2) is None      # azi există deja
    names = sorted(p.name for p in backups.glob("songs-????-??-??.db"))
    assert len(names) == 2 and made.name in names


# ---------------------------------------------------------------- events

def test_event_bus_routing():
    async def scenario():
        bus = events.EventBus()
        bus.bind(asyncio.get_running_loop())
        q1, q2 = bus.subscribe(1), bus.subscribe(2)
        bus.publish(1, "only_one", {"a": 1})
        bus.on_db_event("song_added", {"song_id": 9})
        bus.on_db_event("playlist_changed", {"owner_id": 2, "is_public": False})
        bus.on_db_event("playlist_changed", {"owner_id": 1, "is_public": True})
        drain = lambda q: [q.get_nowait()[0] for _ in range(q.qsize())]
        got1, got2 = drain(q1), drain(q2)
        bus.unsubscribe(1, q1)
        bus.publish(1, "after", {})
        return got1, got2, q1.qsize()

    got1, got2, left = asyncio.run(scenario())
    assert got1 == ["only_one", "song_added", "playlist_changed"]
    assert got2 == ["song_added", "playlist_changed", "playlist_changed"]
    assert left == 0


# ---------------------------------------------------------------- importer (funcții pure)

def test_detect_platforms():
    assert importer.detect("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M") == "spotify"
    assert importer.detect("https://music.apple.com/us/album/x/123") == "apple"
    assert importer.detect("https://music.yandex.ru/album/1") == "yandex"
    assert importer.detect("https://www.deezer.com/en/playlist/123") == "deezer"
    assert importer.detect("https://spotify.link/abc") == "short"
    assert importer.detect("https://www.youtube.com/watch?v=dQw4w9WgXcQ") is None


def test_build_query_and_clean_title():
    track = SourceTrack(title="Song (feat. X) [Remix]", artist="A, B & C")
    assert importer.build_query(track) == "A B Song [Remix]"
    assert importer._clean_title("Song (Live at Wembley)") == "Song (Live at Wembley)"


def test_split_artist():
    assert importer._split_artist("Song (Official Video)", "Band - Topic") == ("Band", "Song")
    assert importer._split_artist("Numb – Linkin Park", "Linkin Park") == ("Linkin Park", "Numb")
    assert importer._split_artist("Artist - Title | Lyrics", "Some Channel") == ("Artist", "Title")
    assert importer._split_artist("Just a title", "BandVEVO") == ("Band", "Just a title")


def test_score_prefers_official_matching_duration():
    track = SourceTrack(title="Numb", artist="Linkin Park", duration=187)
    official = {"title": "Numb", "channel": "Linkin Park - Topic", "duration": 186}
    live = {"title": "Linkin Park - Numb (Live)", "channel": "Fan", "duration": 230}
    cover = {"title": "Numb cover", "channel": "Someone", "duration": 187}
    assert importer._score(track, official) > importer._score(track, cover)
    assert importer._score(track, official) > importer._score(track, live)
    assert importer._score(track, official) >= importer.GOOD_SCORE
