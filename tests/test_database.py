"""Comportamentul actual al database.py, pe o bază temporară."""


def _song(db, n, artist="Artist", title=None, **kw):
    return db.save(f"https://example.com/{n}", kw.pop("webpage_url", None), title or f"Song {n}", artist,
                   f"file{n}", **kw)


# ---------------------------------------------------------------- melodii

def test_save_and_find_by_url_and_webpage_url(db):
    sid = db.save("https://youtu.be/abc", "https://www.youtube.com/watch?v=abc", "Song", "Band", "F1", added_by=1)
    assert db.find_by_url("https://youtu.be/abc")["id"] == sid
    assert db.find_by_url("https://www.youtube.com/watch?v=abc")["id"] == sid
    assert db.find_by_url("https://nope") is None


def test_save_upsert_keeps_added_by_and_returns_same_id(db):
    sid = db.save("u1", None, "T", "A", "F1", added_by=1, thumbnail="t1")
    again = db.save("u1", "w", "T2", "A2", "F2", added_by=2, thumbnail=None)
    row = db.get(sid)
    assert again == sid
    assert row["added_by"] == 1            # primul care a adăugat rămâne
    assert row["thumbnail"] == "t1"        # thumbnail None nu șterge coperta
    assert row["file_id"] == "F2" and row["title"] == "T2"


def test_save_emits_song_added_only_once(db):
    seen = []
    db.subscribe(lambda event, data: seen.append(event))
    db.save("u1", None, "T", "A", "F1")
    db.save("u1", None, "T", "A", "F1")
    assert seen == ["song_added"]


def test_search_tolerates_typos_prefixes_and_diacritics(db):
    queen = db.save("q", None, "Bohemian Rhapsody", "Queen", "F1")
    sfarsit = db.save("s", None, "Sfârșit de drum", "Trupa", "F2")
    db.save("m", None, "Enter Sandman", "Metallica", "F3")
    assert [r["id"] for r in db.search("queeen")] == [queen]
    assert [r["id"] for r in db.search("bohem")] == [queen]
    assert [r["id"] for r in db.search("rhapsody queen")] == [queen]
    assert [r["id"] for r in db.search("sfarsit")] == [sfarsit]
    assert db.search("") == []
    assert db.search("zzzzzz") == []


def test_delete_cascades_and_removes_from_search(db):
    sid = _song(db, 1, title="Unique Name")
    pid = db.create_playlist(1, "P")
    db.add_to_playlist(pid, sid)
    db.set_like(1, sid, True)
    assert db.delete(sid) is True
    assert db.playlist_songs(pid) == []
    assert db.liked_ids(1) == set()
    assert db.search("unique") == []
    assert db.delete(sid) is False


def test_recent_random_count(db):
    ids = [_song(db, n) for n in range(3)]
    assert [r["id"] for r in db.recent(2)] == ids[::-1][:2]
    assert db.count() == 3
    assert db.random()["id"] in ids


# ---------------------------------------------------------------- playlisturi

def test_playlist_add_reorder_remove_copy(db):
    a, b, c = (_song(db, n) for n in range(3))
    pid = db.create_playlist(1, "Mine")
    assert db.add_to_playlist(pid, a) is True
    assert db.add_to_playlist(pid, b) is True
    assert db.add_to_playlist(pid, a) is False          # deja există
    db.add_to_playlist(pid, c)
    db.reorder_playlist(pid, [c, a, b])
    assert [r["id"] for r in db.playlist_songs(pid)] == [c, a, b]
    db.remove_from_playlist(pid, a)
    assert [r["id"] for r in db.playlist_songs(pid)] == [c, b]

    copy = db.copy_playlist(pid, 2, "Copy")
    assert [r["id"] for r in db.playlist_songs(copy)] == [c, b]
    assert db.get_playlist(copy)["owner_id"] == 2
    assert db.get_playlist(pid)["count"] == 2


def test_public_playlists_excludes_viewer(db):
    p1 = db.create_playlist(1, "One")
    p2 = db.create_playlist(2, "Two")
    db.set_public(p1, True)
    db.set_public(p2, True)
    assert [r["id"] for r in db.public_playlists(1)] == [p2]


def _imported(db, owner=1):
    pid = db.create_playlist(owner, "Imported")
    db.update_playlist(pid, "Imported", "Spotify · https://open.spotify.com/playlist/x")
    db.set_playlist_source(pid, "https://open.spotify.com/playlist/x", "Spotify")
    return pid


def test_playlists_to_sync_uses_source_column(db):
    pid = _imported(db)
    db.create_playlist(1, "Plain")
    only_link_in_text = db.create_playlist(1, "Text")
    db.update_playlist(only_link_in_text, "Text", "vezi https://example.com")   # link în descriere ≠ sursă
    assert [r["id"] for r in db.playlists_to_sync()] == [pid]
    db.mark_synced(pid)
    assert db.playlists_to_sync() == []
    db.set_sync(pid, False)
    assert db.playlists_to_sync(older_than_hours=-1) == []


def test_editing_description_does_not_stop_sync(db):
    pid = _imported(db)
    db.update_playlist(pid, "Imported", "descriere nouă, fără link")
    rows = db.playlists_to_sync()
    assert [r["id"] for r in rows] == [pid]
    from database import source_url
    assert source_url(rows[0]) == "https://open.spotify.com/playlist/x"


def test_copied_playlist_keeps_source(db):
    pid = _imported(db)
    copy = db.copy_playlist(pid, 2, "Copy")
    row = db.get_playlist(copy)
    assert row["source_url"] == "https://open.spotify.com/playlist/x"
    assert row["source_platform"] == "Spotify"
    assert {r["id"] for r in db.playlists_to_sync()} == {pid, copy}


def test_known_sources_combines_sources_and_song_links(db):
    sid = db.save("https://open.spotify.com/track/1", "https://www.youtube.com/watch?v=x", "T", "A", "F")
    pid = db.create_playlist(1, "P")
    db.add_to_playlist(pid, sid)
    db.add_sources(pid, ["https://open.spotify.com/track/2", ""])
    assert db.known_sources(pid) == {
        "https://open.spotify.com/track/1", "https://www.youtube.com/watch?v=x", "https://open.spotify.com/track/2"}


# ---------------------------------------------------------------- utilizatori / statistici

def test_touch_user_and_lang(db):
    row = db.touch_user(5, "Ana", "ana")
    assert row["lang"] is None
    db.set_lang(5, "ro")
    row = db.touch_user(5, "Ana2", None)
    assert row["lang"] == "ro" and row["first_name"] == "Ana2"
    assert [u["user_id"] for u in db.users_with_lang()] == [5]


def test_month_tops(db):
    a = _song(db, 1, artist="X")
    b = _song(db, 2, artist="Y")
    with db._connect() as conn:
        conn.executemany("INSERT INTO plays (user_id, song_id, played_at) VALUES (?, ?, ?)", [
            (1, a, "2026-10-05 10:00:00"), (1, a, "2026-10-06 10:00:00"), (1, b, "2026-10-07 10:00:00"),
            (1, b, "2026-11-01 00:00:01"),          # luna următoare
            (2, b, "2026-10-08 10:00:00"),          # alt utilizator
        ])
    assert db.month_play_count(1, "2026-10-01", "2026-11-01") == 3
    assert [(r["id"], r["n"]) for r in db.month_top_songs(1, "2026-10-01", "2026-11-01")] == [(a, 2), (b, 1)]
    assert [(r["artist"], r["n"]) for r in db.month_top_artists(1, "2026-10-01", "2026-11-01")] == [("X", 2), ("Y", 1)]


def test_add_play_updates_counter(db):
    sid = _song(db, 1)
    db.add_play(sid, 1)
    db.add_play(sid)
    assert db.get(sid)["play_count"] == 2
    assert db.top_played()[0]["id"] == sid


def test_meta_roundtrip(db):
    assert db.get_meta("k") is None
    db.set_meta("k", "v")
    db.set_meta("k", "w")
    assert db.get_meta("k") == "w"


# ---------------------------------------------------------------- conexiuni refolosite

def test_connection_is_reused_per_thread(db):
    assert db._connect() is db._connect()
    import threading
    other = []
    t = threading.Thread(target=lambda: other.append(db._connect()))
    t.start()
    t.join()
    assert other[0] is not db._connect()


def test_closed_connection_is_recreated(db, caplog):
    first = db._connect()
    first.close()
    with caplog.at_level("WARNING", logger="music_bot.db"):
        second = db._connect()
    assert second is not first
    assert db.count() == 0
    assert "închisă" in caplog.text


def test_parallel_writes_from_threads(db):
    from concurrent.futures import ThreadPoolExecutor

    def add(worker):
        for n in range(30):
            db.save(f"https://example.com/{worker}/{n}", None, f"T{n}", f"A{worker}", f"F{worker}-{n}")

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(add, range(6)))
    assert db.count() == 180
    assert len(db.search("A3")) == 20     # indexul de căutare e actualizat corect (limita implicită)


def test_touch_user_writes_only_on_change(db):
    db.touch_user(7, "Ion", "ion")
    conn = db._connect()
    before = conn.total_changes
    row = db.touch_user(7, "Ion", "ion")
    assert conn.total_changes == before          # nimic schimbat → nicio scriere
    assert row["first_name"] == "Ion"
    db.touch_user(7, "Ion", "ion_new")
    assert conn.total_changes == before + 1
    assert db.get_user(7)["username"] == "ion_new"


def test_close_closes_own_thread_connection(db):
    conn = db._connect()
    db.close()
    import sqlite3
    import pytest
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")
    assert db.count() == 0                        # se redeschide la nevoie


def test_playlist_covers_single_query(db):
    songs = [_song(db, n) for n in range(6)]
    p1, p2, empty = db.create_playlist(1, "A"), db.create_playlist(1, "B"), db.create_playlist(1, "C")
    for sid in songs:
        db.add_to_playlist(p1, sid)
    db.add_to_playlist(p2, songs[5])
    db.add_to_playlist(p2, songs[0])
    db.reorder_playlist(p1, songs[::-1])
    covers = db.playlist_covers([p1, p2, empty])
    assert [r["id"] for r in covers[p1]] == songs[::-1][:4]
    assert [r["id"] for r in covers[p2]] == [songs[5], songs[0]]
    assert covers[empty] == []
    assert db.playlist_covers([]) == {}
    # aceleași piese ca vechea interogare per playlist
    assert [r["id"] for r in covers[p1]] == [r["id"] for r in db.playlist_songs(p1, limit=4)]
