"""migrations.py: upgrade-ul unei baze vechi, backup-ul de dinainte și baza nou-creată."""

import sqlite3
from pathlib import Path

import pytest

import database
import migrations
from database import Database


def _legacy_db(path: Path) -> None:
    """O bază ca înainte de coloanele adăugate pe parcurs (SCHEMA de bază, user_version = 0)."""
    conn = sqlite3.connect(path)
    conn.executescript(database.SCHEMA)
    conn.execute("INSERT INTO songs (url, title, artist, file_id) VALUES ('u1', 'T', 'A', 'F')")
    conn.execute("INSERT INTO playlists (owner_id, name, description) VALUES "
                 "(1, 'Imported', 'Spotify · https://open.spotify.com/playlist/abc')")
    conn.execute("INSERT INTO playlists (owner_id, name, description) VALUES (1, 'Plain', 'my notes')")
    conn.commit()
    conn.close()


def _version(path: Path) -> int:
    conn = sqlite3.connect(path)
    try:
        return conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()


def test_legacy_db_is_upgraded_with_backup(tmp_path):
    path = tmp_path / "songs.db"
    _legacy_db(path)
    db = Database(path)
    assert _version(path) == migrations.LATEST_VERSION == 5

    song = db.get(1)
    for col in ("added_by", "thumbnail", "play_count", "duration", "color"):
        assert col in song.keys()
    imported = db.get_playlist(1)
    assert imported["source_url"] == "https://open.spotify.com/playlist/abc"
    assert imported["source_platform"] == "Spotify"
    assert imported["sync_enabled"] == 1 and imported["is_public"] == 0
    assert db.get_playlist(2)["source_url"] is None

    backup = tmp_path / "backups" / f"songs-pre-v{migrations.LATEST_VERSION}.db"
    assert backup.exists()
    assert _version(backup) == 0                      # copia e starea de dinainte de migrare
    conn = sqlite3.connect(backup)
    assert conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0] == 1
    conn.close()


def test_second_open_is_noop(tmp_path):
    path = tmp_path / "songs.db"
    _legacy_db(path)
    Database(path)
    backup = tmp_path / "backups" / f"songs-pre-v{migrations.LATEST_VERSION}.db"
    mtime = backup.stat().st_mtime_ns
    Database(path)
    assert backup.stat().st_mtime_ns == mtime
    assert _version(path) == migrations.LATEST_VERSION


def test_fresh_db_gets_no_backup(tmp_path):
    path = tmp_path / "new.db"
    Database(path)
    assert _version(path) == migrations.LATEST_VERSION
    assert not (tmp_path / "backups").exists()


def test_pre_migration_backup_survives_daily_rotation(tmp_path):
    import maintenance
    path = tmp_path / "songs.db"
    _legacy_db(path)
    Database(path)
    backups = tmp_path / "backups"
    maintenance.backup_db(path, backups, keep=0)        # rotația zilnică, cât se poate de agresivă
    assert (backups / f"songs-pre-v{migrations.LATEST_VERSION}.db").exists()


def test_failed_migration_rolls_back_and_raises(tmp_path, monkeypatch):
    path = tmp_path / "songs.db"
    _legacy_db(path)

    def boom(conn):
        conn.execute("ALTER TABLE playlists ADD COLUMN source_url TEXT")
        raise RuntimeError("boom")

    monkeypatch.setattr(migrations, "MIGRATIONS", [(1, migrations.m001_legacy_columns), (2, boom)])
    with pytest.raises(RuntimeError):
        Database(path)
    assert _version(path) == 1                           # v1 aplicată, v2 anulată
    conn = sqlite3.connect(path)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(playlists)")}
    conn.close()
    assert "source_url" not in cols

