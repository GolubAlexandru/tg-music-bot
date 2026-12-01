"""Migrările bazei de date, numerotate prin PRAGMA user_version.

Fiecare migrare rulează o singură dată, în propria tranzacție, apoi user_version crește. O bază care
exista deja (nu una nou-creată) e copiată întâi în backups/<nume>-pre-v<țintă>.db, cu API-ul de backup
SQLite. Dacă o migrare eșuează, tranzacția ei se anulează și botul nu pornește (nu lucrăm pe o bază
migrată pe jumătate).
"""

import logging
import re
import sqlite3
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger("music_bot.db")

SOURCE_URL_RE = re.compile(r"https?://\S+")


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def m001_legacy_columns(conn: sqlite3.Connection) -> None:
    """Coloanele adăugate de-a lungul timpului (vechile verificări din Database.__init__)."""
    songs = _columns(conn, "songs")
    for name, ddl in (("added_by", "INTEGER"),                       # profil
                      ("thumbnail", "TEXT"),                         # coperte
                      ("play_count", "INTEGER NOT NULL DEFAULT 0"),  # statistici de ascultare
                      ("duration", "INTEGER"),                       # durata (secunde), pentru versuri
                      ("color", "TEXT")):                            # culoarea copertei („#rrggbb”; '' = n-are)
        if name not in songs:
            conn.execute(f"ALTER TABLE songs ADD COLUMN {name} {ddl}")
    playlists = _columns(conn, "playlists")
    for name, ddl in (("is_public", "INTEGER NOT NULL DEFAULT 0"),
                      ("sync_enabled", "INTEGER NOT NULL DEFAULT 1"),
                      ("last_synced_at", "TEXT")):
        if name not in playlists:
            conn.execute(f"ALTER TABLE playlists ADD COLUMN {name} {ddl}")


def m002_playlist_source(conn: sqlite3.Connection) -> None:
    """Sursa unui playlist importat în coloane proprii (până acum era doar în descriere: „Spotify · https://…”)."""
    playlists = _columns(conn, "playlists")
    if "source_url" not in playlists:
        conn.execute("ALTER TABLE playlists ADD COLUMN source_url TEXT")
    if "source_platform" not in playlists:
        conn.execute("ALTER TABLE playlists ADD COLUMN source_platform TEXT")
    filled = 0
    for pid, description in conn.execute("SELECT id, description FROM playlists WHERE source_url IS NULL").fetchall():
        m = SOURCE_URL_RE.search(description or "")
        if not m:
            continue
        platform = description.split(" · ", 1)[0].strip() if " · " in description else None
        conn.execute("UPDATE playlists SET source_url = ?, source_platform = ? WHERE id = ?",
                     (m.group(0), platform or None, pid))
        filled += 1
    if filled:
        log.info("Migrare v2: sursa completată din descriere pentru %s playlisturi", filled)


def m003_user_access(conn: sqlite3.Connection) -> None:
    """Accesul aprobat din Telegram: starea fiecărui utilizator (NULL = necunoscut / din .env)."""
    users = _columns(conn, "users")
    for name, ddl in (("access", "TEXT"),          # pending | approved | rejected | removed
                      ("access_by", "INTEGER"),    # adminul care a decis
                      ("access_at", "TEXT")):      # când s-a schimbat starea
        if name not in users:
            conn.execute(f"ALTER TABLE users ADD COLUMN {name} {ddl}")


def m004_user_theme(conn: sqlite3.Connection) -> None:
    """Tema aplicației aleasă de fiecare utilizator (NULL = „telegram”, culorile clientului)."""
    if "theme" not in _columns(conn, "users"):
        conn.execute("ALTER TABLE users ADD COLUMN theme TEXT")


def m005_invites(conn: sqlite3.Connection) -> None:
    """Invitațiile: linkuri de o singură folosință create de utilizatori; adminul tot aprobă accesul."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS invites (
            code        TEXT PRIMARY KEY,
            inviter_id  INTEGER NOT NULL,
            created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            expires_at  TEXT NOT NULL,
            used_by     INTEGER,
            used_at     TEXT,
            revoked     INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_invites_inviter ON invites(inviter_id)")
    if "invited_by" not in _columns(conn, "users"):
        conn.execute("ALTER TABLE users ADD COLUMN invited_by INTEGER")


def m006_web_sessions(conn: sqlite3.Connection) -> None:
    """Linkurile personale pentru playerul din browser (Safari): în bază stă doar hash-ul tokenului."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS web_sessions (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id       INTEGER NOT NULL,
            token_hash    TEXT NOT NULL UNIQUE,
            device        TEXT,
            created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_used_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            expires_at    TEXT NOT NULL,
            revoked       INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_web_sessions_user ON web_sessions(user_id)")


def m007_menu_signature(conn: sqlite3.Connection) -> None:
    """Ce versiune a meniului de jos are fiecare utilizator (services/menu_sync.py)."""
    if "menu_sig" not in _columns(conn, "users"):
        conn.execute("ALTER TABLE users ADD COLUMN menu_sig TEXT")


MIGRATIONS: list[tuple[int, Callable[[sqlite3.Connection], None]]] = [
    (1, m001_legacy_columns),
    (2, m002_playlist_source),
    (3, m003_user_access),
    (4, m004_user_theme),
    (5, m005_invites),
    (6, m006_web_sessions),
    (7, m007_menu_signature),
]
LATEST_VERSION = MIGRATIONS[-1][0]


def backup_path(db_path: Path, target: int, backup_dir: Path | None = None) -> Path:
    return (backup_dir or db_path.parent / "backups") / f"{db_path.stem}-pre-v{target}.db"


def _backup(conn: sqlite3.Connection, target_path: Path) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = target_path.with_suffix(".part")
    dst = sqlite3.connect(tmp)
    try:
        conn.backup(dst)
    finally:
        dst.close()
    tmp.replace(target_path)


def migrate(conn: sqlite3.Connection, db_path: Path, existed: bool, backup_dir: Path | None = None) -> int:
    """Aplică migrările lipsă. Întoarce versiunea finală a bazei."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    pending = [(v, fn) for v, fn in MIGRATIONS if v > version]
    if not pending:
        return version
    target = pending[-1][0]
    if existed:
        path = backup_path(Path(db_path), target, backup_dir)
        if path.exists():
            log.info("Backup-ul de dinainte de migrare există deja: %s", path)
        else:
            conn.commit()
            _backup(conn, path)
            log.info("Backup înainte de migrare (v%s → v%s): %s", version, target, path)
    for v, fn in pending:
        try:
            conn.commit()                      # nimic deschis înainte de BEGIN
            conn.execute("BEGIN")
            fn(conn)
            conn.execute(f"PRAGMA user_version = {int(v)}")
            conn.commit()
        except Exception:
            conn.rollback()
            log.exception("Migrarea bazei la v%s a eșuat; baza a rămas la v%s", v, version)
            raise
        log.info("Baza de date migrată la v%s (%s)", v, fn.__name__)
        version = v
    return version
