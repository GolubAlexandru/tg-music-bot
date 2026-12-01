"""Baza SQLite cu melodiile deja trimise (link, titlu, artist, file_id)."""

import logging
import re
import sqlite3
import threading
import unicodedata
from collections.abc import Callable
from difflib import SequenceMatcher
from pathlib import Path

import migrations

log = logging.getLogger("music_bot.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS songs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    url         TEXT NOT NULL UNIQUE,   -- linkul exact pe care l-ai trimis
    webpage_url TEXT,                   -- linkul canonic găsit de yt-dlp
    title       TEXT NOT NULL,
    artist      TEXT NOT NULL,
    file_id     TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_songs_webpage_url ON songs(webpage_url);

CREATE TABLE IF NOT EXISTS users (
    user_id     INTEGER PRIMARY KEY,
    lang        TEXT,                   -- NULL = încă n-a ales limba
    first_name  TEXT,
    username    TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS playlists (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id    INTEGER NOT NULL,
    name        TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_playlists_owner ON playlists(owner_id);

CREATE TABLE IF NOT EXISTS playlist_songs (
    playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
    song_id     INTEGER NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    added_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (playlist_id, song_id)
);

CREATE TABLE IF NOT EXISTS likes (
    user_id     INTEGER NOT NULL,
    song_id     INTEGER NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, song_id)
);

CREATE TABLE IF NOT EXISTS lyrics (
    song_id     INTEGER PRIMARY KEY REFERENCES songs(id) ON DELETE CASCADE,
    synced      TEXT,                   -- versuri cu timp ([mm:ss.xx] rând), dacă există
    plain       TEXT,                   -- versuri simple
    instrumental INTEGER NOT NULL DEFAULT 0,
    found       INTEGER NOT NULL DEFAULT 0,  -- 0 = căutat și negăsit (reîncercăm după o vreme)
    fetched_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- fiecare ascultare (pentru rezumatul lunar; play_count rămâne totalul pe piesă)
CREATE TABLE IF NOT EXISTS plays (
    user_id     INTEGER NOT NULL,
    song_id     INTEGER NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
    played_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_plays_user_time ON plays(user_id, played_at);

-- piesele din sursă (Spotify, YouTube…) deja văzute pentru un playlist importat (la sincronizare)
CREATE TABLE IF NOT EXISTS playlist_sources (
    playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
    source_url  TEXT NOT NULL,
    PRIMARY KEY (playlist_id, source_url)
);

CREATE TABLE IF NOT EXISTS meta (
    key         TEXT PRIMARY KEY,
    value       TEXT
);
"""


PLAYLIST_COLUMNS = """
    p.*,
    (SELECT COUNT(*) FROM playlist_songs ps WHERE ps.playlist_id = p.id) AS count,
    (SELECT COALESCE(u.first_name, u.username) FROM users u WHERE u.user_id = p.owner_id) AS owner_name
"""


def _normalize(text: str) -> str:
    """Litere mici, fără diacritice — ca „sfârșit” să se găsească și cu „sfarsit”."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


class Database:
    def __init__(self, path: Path):
        self.path = path
        # Cine vrea să afle de schimbări (ex. aplicația, pentru actualizări live): fn(eveniment, date).
        # Pot fi apelați și din fire de execuție (asyncio.to_thread) — trebuie să fie thread-safe.
        self._listeners: list[Callable[[str, dict], None]] = []
        # Indexul de căutare: id → (cuvintele normalizate din „artist titlu”, cuvintele lipite).
        self._index: dict[int, tuple[list[str], str]] = {}
        self._index_lock = threading.Lock()
        # O conexiune per fir de execuție (bucla asyncio + firele din asyncio.to_thread), refolosită:
        # fără connect + 3 PRAGMA la fiecare interogare. sqlite3 nu permite folosirea unei conexiuni
        # din alt fir, de aceea câte una pe fir.
        self._local = threading.local()
        self._all_conns: list[sqlite3.Connection] = []
        self._conns_lock = threading.Lock()
        with self._connect() as conn:
            # Baza exista deja (cu date)? Se decide ÎNAINTE de SCHEMA, care creează tabelele goale:
            # doar o bază existentă primește backup înainte de migrare.
            existed = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'songs'").fetchone() is not None
            # WAL: cititorii (aplicația) nu mai blochează scrierile (botul) și invers. Setarea rămâne
            # în fișierul bazei, deci e destul o dată.
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA)
            migrations.migrate(conn, Path(self.path), existed)
            for row in conn.execute("SELECT id, artist, title FROM songs"):
                self._index[row["id"]] = _index_entry(row["artist"], row["title"])

    def _connect(self) -> sqlite3.Connection:
        """Conexiunea firului curent (creată la prima folosire). `with conn:` = o tranzacție, ca înainte."""
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.total_changes            # ridică ProgrammingError dacă a fost închisă
                return conn
            except sqlite3.ProgrammingError:
                log.warning("Conexiunea la %s era închisă; deschid alta", self.path)
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA synchronous = NORMAL")   # sigur cu WAL, mult mai puține fsync-uri
        conn.execute("PRAGMA busy_timeout = 5000")
        self._local.conn = conn
        with self._conns_lock:
            self._all_conns.append(conn)
        return conn

    def close(self) -> None:
        """Închide conexiunile deschise (la oprirea botului / în teste)."""
        with self._conns_lock:
            conns, self._all_conns = self._all_conns, []
        for conn in conns:
            try:
                conn.close()
            except sqlite3.ProgrammingError:
                # creată în alt fir: sqlite3 refuză închiderea de aici; o închide GC-ul la ieșire
                pass

    # ---------------------------------------------------------- notificări (actualizări live)

    def subscribe(self, fn: Callable[[str, dict], None]) -> None:
        self._listeners.append(fn)

    def _emit(self, event: str, **data) -> None:
        for fn in self._listeners:
            try:
                fn(event, data)
            except Exception:
                log.exception("Notificarea %s a eșuat", event)

    def _playlist_changed(self, playlist_id: int, owner_id: int | None = None, is_public: bool | None = None,
                          deleted: bool = False) -> None:
        if not self._listeners:
            return
        if owner_id is None:
            row = self.get_playlist(playlist_id)
            if not row:
                return
            owner_id, is_public = row["owner_id"], bool(row["is_public"])
        self._emit("playlist_changed", playlist_id=playlist_id, owner_id=owner_id, is_public=bool(is_public),
                   deleted=deleted)

    # ---------------------------------------------------------- playlisturi

    def playlists(self, owner_id: int) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT {PLAYLIST_COLUMNS} FROM playlists p WHERE owner_id = ? ORDER BY updated_at DESC, id DESC",
                (owner_id,),
            ).fetchall()

    def public_playlists(self, viewer_id: int) -> list[sqlite3.Row]:
        """Playlisturile publice ale celorlalți utilizatori."""
        with self._connect() as conn:
            return conn.execute(
                f"SELECT {PLAYLIST_COLUMNS} FROM playlists p WHERE is_public = 1 AND owner_id != ? "
                "ORDER BY updated_at DESC, id DESC",
                (viewer_id,),
            ).fetchall()

    def set_public(self, playlist_id: int, is_public: bool) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE playlists SET is_public = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                         (int(is_public), playlist_id))
        row = self.get_playlist(playlist_id)
        if row:  # și când devine privat, ceilalți trebuie să afle (ca să-l scoată din „Publice”)
            self._playlist_changed(playlist_id, row["owner_id"], True)

    def copy_playlist(self, playlist_id: int, new_owner: int, name: str) -> int:
        with self._connect() as conn:
            src = conn.execute("SELECT description, source_url, source_platform FROM playlists WHERE id = ?",
                               (playlist_id,)).fetchone()
            # Copia păstrează și sursa (ca înainte, când sursa era în descriere): se sincronizează și ea.
            new_id = conn.execute(
                "INSERT INTO playlists (owner_id, name, description, source_url, source_platform) VALUES (?, ?, ?, ?, ?)",
                (new_owner, name, src["description"] if src else "", src["source_url"] if src else None,
                 src["source_platform"] if src else None),
            ).lastrowid
            conn.execute(
                "INSERT INTO playlist_songs (playlist_id, song_id, position) "
                "SELECT ?, song_id, position FROM playlist_songs WHERE playlist_id = ?",
                (new_id, playlist_id),
            )
        self._playlist_changed(new_id, new_owner, False)
        return new_id

    def get_playlist(self, playlist_id: int) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT {PLAYLIST_COLUMNS} FROM playlists p WHERE id = ?", (playlist_id,)
            ).fetchone()

    def playlist_songs(self, playlist_id: int, limit: int = -1) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                """
                SELECT s.* FROM playlist_songs ps JOIN songs s ON s.id = ps.song_id
                WHERE ps.playlist_id = ? ORDER BY ps.position, ps.added_at LIMIT ?
                """,
                (playlist_id, limit),
            ).fetchall()

    def playlist_covers(self, playlist_ids: list[int], per: int = 4) -> dict[int, list[sqlite3.Row]]:
        """Primele `per` piese din fiecare playlist (pentru coperte), cu o singură interogare."""
        covers: dict[int, list[sqlite3.Row]] = {pid: [] for pid in playlist_ids}
        if not playlist_ids:
            return covers
        with self._connect() as conn:
            for i in range(0, len(playlist_ids), 500):
                chunk = playlist_ids[i:i + 500]
                marks = ",".join("?" * len(chunk))
                for row in conn.execute(
                    f"""
                    SELECT * FROM (
                        SELECT ps.playlist_id AS cover_playlist_id, s.*,
                               ROW_NUMBER() OVER (PARTITION BY ps.playlist_id
                                                  ORDER BY ps.position, ps.added_at) AS cover_rank
                        FROM playlist_songs ps JOIN songs s ON s.id = ps.song_id
                        WHERE ps.playlist_id IN ({marks})
                    ) WHERE cover_rank <= ? ORDER BY cover_playlist_id, cover_rank
                    """,
                    (*chunk, per),
                ):
                    covers[row["cover_playlist_id"]].append(row)
        return covers

    def create_playlist(self, owner_id: int, name: str) -> int:
        with self._connect() as conn:
            new_id = conn.execute(
                "INSERT INTO playlists (owner_id, name) VALUES (?, ?)", (owner_id, name)
            ).lastrowid
        self._playlist_changed(new_id, owner_id, False)
        return new_id

    def update_playlist(self, playlist_id: int, name: str, description: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE playlists SET name = ?, description = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (name, description, playlist_id),
            )
        self._playlist_changed(playlist_id)

    def delete_playlist(self, playlist_id: int) -> None:
        row = self.get_playlist(playlist_id)
        with self._connect() as conn:
            conn.execute("DELETE FROM playlists WHERE id = ?", (playlist_id,))
        if row:
            self._playlist_changed(playlist_id, row["owner_id"], bool(row["is_public"]), deleted=True)

    def add_to_playlist(self, playlist_id: int, song_id: int) -> bool:
        with self._connect() as conn:
            added = conn.execute(
                """
                INSERT OR IGNORE INTO playlist_songs (playlist_id, song_id, position)
                VALUES (?, ?, (SELECT COALESCE(MAX(position), -1) + 1 FROM playlist_songs WHERE playlist_id = ?))
                """,
                (playlist_id, song_id, playlist_id),
            ).rowcount > 0
            conn.execute("UPDATE playlists SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (playlist_id,))
        self._playlist_changed(playlist_id)
        return added

    def remove_from_playlist(self, playlist_id: int, song_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM playlist_songs WHERE playlist_id = ? AND song_id = ?", (playlist_id, song_id))
            conn.execute("UPDATE playlists SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (playlist_id,))
        self._playlist_changed(playlist_id)

    def reorder_playlist(self, playlist_id: int, song_ids: list[int]) -> None:
        with self._connect() as conn:
            conn.executemany(
                "UPDATE playlist_songs SET position = ? WHERE playlist_id = ? AND song_id = ?",
                [(i, playlist_id, sid) for i, sid in enumerate(song_ids)],
            )
            conn.execute("UPDATE playlists SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (playlist_id,))
        self._playlist_changed(playlist_id)

    def playlists_with_song(self, owner_id: int, song_id: int) -> list[int]:
        with self._connect() as conn:
            return [r[0] for r in conn.execute(
                """
                SELECT p.id FROM playlists p JOIN playlist_songs ps ON ps.playlist_id = p.id
                WHERE p.owner_id = ? AND ps.song_id = ?
                """,
                (owner_id, song_id),
            )]

    # ---------------------------------------------------------- utilizatori

    def touch_user(self, user_id: int, first_name: str | None, username: str | None) -> sqlite3.Row:
        """Creează utilizatorul dacă e nou și îi actualizează numele. Întoarce rândul lui.

        Apelat la fiecare mesaj (AccessMiddleware): scrie în bază doar dacă ceva s-a schimbat.
        """
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
            if row is not None and row["first_name"] == first_name and row["username"] == username:
                return row
            conn.execute(
                """
                INSERT INTO users (user_id, first_name, username) VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET first_name = excluded.first_name,
                                                   username   = excluded.username
                """,
                (user_id, first_name, username),
            )
            return conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()

    def get_user(self, user_id: int) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()

    def set_lang(self, user_id: int, lang: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO users (user_id, lang) VALUES (?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET lang = excluded.lang",
                (user_id, lang),
            )

    # ---------------------------------------------------------- acces aprobat din Telegram

    def request_access(self, user_id: int, first_name: str | None, username: str | None) -> str | None:
        """Cerere de acces de la un necunoscut. Întoarce starea de DINAINTE (None = prima oară).

        Devine „pending” doar din None sau „removed”; „pending” / „rejected” / „approved” rămân neschimbate.
        """
        with self._connect() as conn:
            row = conn.execute("SELECT access FROM users WHERE user_id = ?", (user_id,)).fetchone()
            previous = row["access"] if row else None
            conn.execute(
                """
                INSERT INTO users (user_id, first_name, username, access, access_at)
                VALUES (?, ?, ?, 'pending', CURRENT_TIMESTAMP)
                ON CONFLICT(user_id) DO UPDATE SET
                    first_name = excluded.first_name,
                    username   = excluded.username,
                    access     = CASE WHEN users.access IS NULL OR users.access = 'removed'
                                      THEN 'pending' ELSE users.access END,
                    access_at  = CASE WHEN users.access IS NULL OR users.access = 'removed'
                                      THEN CURRENT_TIMESTAMP ELSE users.access_at END
                """,
                (user_id, first_name, username),
            )
        log.debug("request_access %s: stare anterioară %s", user_id, previous)
        return previous

    def set_access(self, user_id: int, state: str | None, by: int | None) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (user_id, access, access_by, access_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id) DO UPDATE SET access = excluded.access, access_by = excluded.access_by,
                                                   access_at = excluded.access_at
                """,
                (user_id, state, by),
            )
        log.debug("set_access %s → %s (de %s)", user_id, state, by)

    def access_state(self, user_id: int) -> str | None:
        with self._connect() as conn:
            row = conn.execute("SELECT access FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return row["access"] if row else None

    def approved_ids(self) -> set[int]:
        with self._connect() as conn:
            return {r[0] for r in conn.execute("SELECT user_id FROM users WHERE access = 'approved'")}

    def access_list(self) -> list[sqlite3.Row]:
        """Aprobații și cererile în așteptare, cu nume și dată (pentru /users)."""
        with self._connect() as conn:
            return conn.execute(
                "SELECT * FROM users WHERE access IN ('approved', 'pending') ORDER BY access, access_at"
            ).fetchall()

    # ---------------------------------------------------------- invitații

    def create_invite(self, code: str, inviter_id: int, days: int) -> sqlite3.Row:
        with self._connect() as conn:
            conn.execute("INSERT INTO invites (code, inviter_id, expires_at) VALUES (?, ?, datetime('now', ?))",
                         (code, inviter_id, f"+{int(days)} days"))
            return conn.execute("SELECT * FROM invites WHERE code = ?", (code,)).fetchone()

    def active_invite_count(self, inviter_id: int) -> int:
        with self._connect() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM invites WHERE inviter_id = ? AND used_by IS NULL AND revoked = 0 "
                "AND expires_at > datetime('now')", (inviter_id,)).fetchone()[0]

    def get_invite(self, code: str) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute("SELECT * FROM invites WHERE code = ?", (code,)).fetchone()

    def claim_invite(self, code: str, user_id: int) -> bool:
        """Atomic: un cod valabil poate fi folosit o singură dată, chiar dacă doi îl încearcă deodată."""
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE invites SET used_by = ?, used_at = CURRENT_TIMESTAMP WHERE code = ? AND used_by IS NULL "
                "AND revoked = 0 AND expires_at > datetime('now')", (user_id, code))
            return cur.rowcount == 1

    def revoke_invite(self, code: str, inviter_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("UPDATE invites SET revoked = 1 WHERE code = ? AND inviter_id = ? AND used_by IS NULL "
                               "AND revoked = 0", (code, inviter_id))
            return cur.rowcount == 1

    def invites_of(self, inviter_id: int, limit: int = 30) -> list[sqlite3.Row]:
        """Invitațiile cuiva, cele mai noi primele, cu numele și starea de acces a celui care a folosit linkul."""
        with self._connect() as conn:
            return conn.execute(
                """
                SELECT i.*, (i.expires_at <= datetime('now')) AS expired,
                       u.first_name AS used_name, u.username AS used_username, u.access AS used_access
                FROM invites i LEFT JOIN users u ON u.user_id = i.used_by
                WHERE i.inviter_id = ? ORDER BY i.created_at DESC, i.rowid DESC LIMIT ?
                """,
                (inviter_id, limit),
            ).fetchall()

    def set_invited_by(self, user_id: int, inviter_id: int) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE users SET invited_by = ? WHERE user_id = ?", (inviter_id, user_id))

    # ---------------------------------------------------------- sesiuni web (player în Safari)

    _WEB_ACTIVE = "revoked = 0 AND expires_at > datetime('now')"

    def create_web_session(self, user_id: int, token_hash: str, device: str, days: int, keep: int) -> sqlite3.Row:
        """Sesiune nouă; cele mai vechi sesiuni active peste `keep` - 1 sunt anulate (rămân cel mult `keep`)."""
        with self._connect() as conn:
            old = conn.execute(f"SELECT id FROM web_sessions WHERE user_id = ? AND {self._WEB_ACTIVE} "
                               "ORDER BY last_used_at DESC, id DESC", (user_id,)).fetchall()
            for r in old[max(0, keep - 1):]:
                conn.execute("UPDATE web_sessions SET revoked = 1 WHERE id = ?", (r["id"],))
            cur = conn.execute("INSERT INTO web_sessions (user_id, token_hash, device, expires_at) "
                               "VALUES (?, ?, ?, datetime('now', ?))", (user_id, token_hash, device, f"+{int(days)} days"))
            return conn.execute("SELECT * FROM web_sessions WHERE id = ?", (cur.lastrowid,)).fetchone()

    def web_session_by_hash(self, token_hash: str) -> sqlite3.Row | None:
        """Sesiunea activă (neanulată, neexpirată) cu acest hash, altfel None."""
        with self._connect() as conn:
            return conn.execute(f"SELECT * FROM web_sessions WHERE token_hash = ? AND {self._WEB_ACTIVE}",
                                (token_hash,)).fetchone()

    def touch_web_session(self, session_id: int, days: int) -> None:
        """Valabilitate glisantă: folosită acum → expiră peste `days` zile. Scrie cel mult o dată la 10 minute."""
        with self._connect() as conn:
            conn.execute("UPDATE web_sessions SET last_used_at = CURRENT_TIMESTAMP, expires_at = datetime('now', ?) "
                         "WHERE id = ? AND last_used_at < datetime('now', '-10 minutes')", (f"+{int(days)} days", session_id))

    def web_sessions_of(self, user_id: int) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(f"SELECT id, device, created_at, last_used_at, expires_at FROM web_sessions "
                                f"WHERE user_id = ? AND {self._WEB_ACTIVE} ORDER BY last_used_at DESC, id DESC",
                                (user_id,)).fetchall()

    def revoke_web_session(self, session_id: int, user_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("UPDATE web_sessions SET revoked = 1 WHERE id = ? AND user_id = ? AND revoked = 0",
                               (session_id, user_id))
            return cur.rowcount == 1

    def revoke_web_sessions_of(self, user_id: int) -> int:
        with self._connect() as conn:
            return conn.execute("UPDATE web_sessions SET revoked = 1 WHERE user_id = ? AND revoked = 0",
                                (user_id,)).rowcount

    # ---------------------------------------------------------- tema aplicației

    def get_theme(self, user_id: int) -> str | None:
        with self._connect() as conn:
            row = conn.execute("SELECT theme FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return row["theme"] if row else None

    def set_theme(self, user_id: int, theme: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO users (user_id, theme) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET theme = excluded.theme",
                (user_id, theme),
            )

    def users_menu_outdated(self, sig: str) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute("SELECT user_id, lang FROM users WHERE lang IS NOT NULL "
                                "AND (menu_sig IS NULL OR menu_sig != ?)", (sig,)).fetchall()

    def set_menu_sig(self, user_id: int, sig: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE users SET menu_sig = ? WHERE user_id = ?", (sig, user_id))

    def users_with_lang(self) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute("SELECT * FROM users WHERE lang IS NOT NULL").fetchall()

    def stats(self, user_id: int) -> dict:
        with self._connect() as conn:
            added = conn.execute("SELECT COUNT(*) FROM songs WHERE added_by = ?", (user_id,)).fetchone()[0]
            total = conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0]
            liked = conn.execute("SELECT COUNT(*) FROM likes WHERE user_id = ?", (user_id,)).fetchone()[0]
        return {"added": added, "total": total, "liked": liked}

    # ---------------------------------------------------------- melodii

    def find_by_url(self, url: str) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute(
                "SELECT * FROM songs WHERE url = ? OR webpage_url = ? ORDER BY id DESC LIMIT 1",
                (url, url),
            ).fetchone()

    def save(self, url: str, webpage_url: str | None, title: str, artist: str, file_id: str,
             added_by: int | None = None, thumbnail: str | None = None, duration: int | None = None) -> int:
        """Salvează (sau actualizează) melodia și întoarce id-ul ei."""
        with self._connect() as conn:
            existed = conn.execute("SELECT 1 FROM songs WHERE url = ?", (url,)).fetchone() is not None
            conn.execute(
                """
                INSERT INTO songs (url, webpage_url, title, artist, file_id, added_by, thumbnail, duration)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    webpage_url = excluded.webpage_url,
                    title       = excluded.title,
                    artist      = excluded.artist,
                    file_id     = excluded.file_id,
                    added_by    = COALESCE(songs.added_by, excluded.added_by),
                    thumbnail   = COALESCE(excluded.thumbnail, songs.thumbnail),
                    duration    = COALESCE(excluded.duration, songs.duration)
                """,
                (url, webpage_url, title, artist, file_id, added_by, thumbnail, duration),
            )
            song_id = conn.execute("SELECT id FROM songs WHERE url = ?", (url,)).fetchone()[0]
        with self._index_lock:
            self._index[song_id] = _index_entry(artist, title)
        if not existed:
            self._emit("song_added", song_id=song_id)
        return song_id

    def get(self, song_id: int) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute("SELECT * FROM songs WHERE id = ?", (song_id,)).fetchone()

    def recent(self, limit: int = 20, offset: int = 0) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute("SELECT * FROM songs ORDER BY id DESC LIMIT ? OFFSET ?",
                                (limit, offset)).fetchall()

    def count(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0]

    def get_many(self, song_ids: list[int]) -> list[sqlite3.Row]:
        """Melodiile cu id-urile date, în aceeași ordine (cele șterse lipsesc)."""
        wanted = list(dict.fromkeys(song_ids))
        found: dict[int, sqlite3.Row] = {}
        with self._connect() as conn:
            for i in range(0, len(wanted), 500):
                chunk = wanted[i:i + 500]
                marks = ",".join("?" * len(chunk))
                for row in conn.execute(f"SELECT * FROM songs WHERE id IN ({marks})", chunk):
                    found[row["id"]] = row
        return [found[i] for i in wanted if i in found]

    def find_by_file_id(self, file_id: str) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute("SELECT * FROM songs WHERE file_id = ? LIMIT 1", (file_id,)).fetchone()

    def set_color(self, song_id: int, color: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE songs SET color = ? WHERE id = ?", (color, song_id))

    def songs_without_color(self, limit: int = 50) -> list[sqlite3.Row]:
        """Piesele cărora încă nu le-am calculat culoarea copertei (cele mai noi întâi)."""
        with self._connect() as conn:
            return conn.execute("SELECT * FROM songs WHERE color IS NULL ORDER BY id DESC LIMIT ?",
                                (limit,)).fetchall()

    def set_duration(self, song_id: int, duration: int) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE songs SET duration = ? WHERE id = ? AND duration IS NULL", (duration, song_id))

    # ---------------------------------------------------------- favorite + statistici

    def add_play(self, song_id: int, user_id: int | None = None) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE songs SET play_count = play_count + 1 WHERE id = ?", (song_id,))
            if user_id is not None:
                conn.execute("INSERT INTO plays (user_id, song_id) VALUES (?, ?)", (user_id, song_id))

    # ---------------------------------------------------------- rezumatul lunar

    def month_top_songs(self, user_id: int, start: str, end: str, limit: int = 5) -> list[sqlite3.Row]:
        """Cele mai ascultate piese între `start` (inclusiv) și `end` (exclusiv), „AAAA-LL-ZZ”."""
        with self._connect() as conn:
            return conn.execute(
                """
                SELECT s.*, COUNT(*) AS n FROM plays p JOIN songs s ON s.id = p.song_id
                WHERE p.user_id = ? AND p.played_at >= ? AND p.played_at < ?
                GROUP BY s.id ORDER BY n DESC, MAX(p.played_at) DESC LIMIT ?
                """,
                (user_id, start, end, limit),
            ).fetchall()

    def month_top_artists(self, user_id: int, start: str, end: str, limit: int = 3) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                """
                SELECT s.artist, COUNT(*) AS n FROM plays p JOIN songs s ON s.id = p.song_id
                WHERE p.user_id = ? AND p.played_at >= ? AND p.played_at < ?
                GROUP BY LOWER(s.artist) ORDER BY n DESC LIMIT ?
                """,
                (user_id, start, end, limit),
            ).fetchall()

    def month_play_count(self, user_id: int, start: str, end: str) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM plays WHERE user_id = ? AND played_at >= ? AND played_at < ?",
                                (user_id, start, end)).fetchone()[0]

    # Aceleași interogări, pentru orice perioadă (lună / an): `start` / `end` sunt texte UTC (stats.utc_bounds).
    period_top_songs = month_top_songs
    period_top_artists = month_top_artists

    def period_summary(self, user_id: int, start: str, end: str) -> dict:
        """Ascultări, minute (din durata pieselor), piese și artiști distincți într-o perioadă."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS plays,
                       COALESCE(SUM(s.duration), 0) AS seconds,
                       SUM(CASE WHEN s.duration IS NULL OR s.duration <= 0 THEN 1 ELSE 0 END) AS unknown,
                       COUNT(DISTINCT p.song_id) AS songs,
                       COUNT(DISTINCT LOWER(s.artist)) AS artists
                FROM plays p JOIN songs s ON s.id = p.song_id
                WHERE p.user_id = ? AND p.played_at >= ? AND p.played_at < ?
                """,
                (user_id, start, end),
            ).fetchone()
        summary = {"plays": row["plays"], "minutes": round(row["seconds"] / 60), "unknown_duration_plays": row["unknown"] or 0,
                   "songs": row["songs"], "artists": row["artists"]}
        log.debug("period_summary %s [%s, %s): %s", user_id, start, end, summary)
        return summary

    def period_play_times(self, user_id: int, start: str, end: str) -> list[str]:
        """Momentele (UTC) ascultărilor dintr-o perioadă — pentru graficul pe zile / luni."""
        with self._connect() as conn:
            return [r[0] for r in conn.execute(
                "SELECT played_at FROM plays WHERE user_id = ? AND played_at >= ? AND played_at < ?",
                (user_id, start, end))]

    def first_play_at(self, user_id: int) -> str | None:
        with self._connect() as conn:
            row = conn.execute("SELECT MIN(played_at) FROM plays WHERE user_id = ?", (user_id,)).fetchone()
        return row[0] if row else None

    def get_meta(self, key: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
            return row[0] if row else None

    def set_meta(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                         (key, value))

    # ---------------------------------------------------------- sincronizarea playlisturilor importate

    def playlists_to_sync(self, older_than_hours: float = 23) -> list[sqlite3.Row]:
        """Playlisturile importate (cu link sursă în descriere), cu sincronizarea pornită, nesincronizate de o zi."""
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT {PLAYLIST_COLUMNS} FROM playlists p
                WHERE sync_enabled = 1 AND source_url IS NOT NULL AND source_url != ''
                  AND (last_synced_at IS NULL OR last_synced_at < datetime('now', ?))
                ORDER BY id
                """,
                (f"-{older_than_hours} hours",),
            ).fetchall()
        return rows

    def set_playlist_source(self, playlist_id: int, url: str, platform: str | None) -> None:
        """De unde a fost importat playlistul: de aici citește sincronizarea zilnică (nu din descriere)."""
        with self._connect() as conn:
            conn.execute("UPDATE playlists SET source_url = ?, source_platform = ? WHERE id = ?",
                         (url, platform, playlist_id))
        log.info("Sursa playlistului %s: %s", playlist_id, platform or url)

    def mark_synced(self, playlist_id: int) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE playlists SET last_synced_at = CURRENT_TIMESTAMP WHERE id = ?", (playlist_id,))

    def set_sync(self, playlist_id: int, enabled: bool) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE playlists SET sync_enabled = ? WHERE id = ?", (int(enabled), playlist_id))

    def known_sources(self, playlist_id: int) -> set[str]:
        """Linkurile din sursă deja văzute + linkurile pieselor din playlist (pentru playlisturile vechi)."""
        with self._connect() as conn:
            known = {r[0] for r in conn.execute("SELECT source_url FROM playlist_sources WHERE playlist_id = ?",
                                                 (playlist_id,))}
            for url, page in conn.execute(
                "SELECT s.url, s.webpage_url FROM playlist_songs ps JOIN songs s ON s.id = ps.song_id "
                "WHERE ps.playlist_id = ?", (playlist_id,),
            ):
                known.update(x for x in (url, page) if x)
        return known

    def add_sources(self, playlist_id: int, urls: list[str]) -> None:
        with self._connect() as conn:
            conn.executemany("INSERT OR IGNORE INTO playlist_sources (playlist_id, source_url) VALUES (?, ?)",
                             [(playlist_id, u) for u in urls if u])

    def top_played(self, limit: int = 10) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                "SELECT * FROM songs WHERE play_count > 0 ORDER BY play_count DESC, id DESC LIMIT ?", (limit,)
            ).fetchall()

    def set_like(self, user_id: int, song_id: int, liked: bool) -> None:
        with self._connect() as conn:
            if liked:
                conn.execute("INSERT OR IGNORE INTO likes (user_id, song_id) VALUES (?, ?)", (user_id, song_id))
            else:
                conn.execute("DELETE FROM likes WHERE user_id = ? AND song_id = ?", (user_id, song_id))

    def liked_ids(self, user_id: int) -> set[int]:
        with self._connect() as conn:
            return {r[0] for r in conn.execute("SELECT song_id FROM likes WHERE user_id = ?", (user_id,))}

    def favorites(self, user_id: int, limit: int = 100, offset: int = 0, query: str = "") -> list[sqlite3.Row]:
        """Melodiile apreciate (❤️), cele mai noi întâi; cu `query` — căutare tolerantă doar printre ele."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT s.* FROM likes l JOIN songs s ON s.id = l.song_id WHERE l.user_id = ? "
                "ORDER BY l.created_at DESC, s.id DESC",
                (user_id,),
            ).fetchall()
        if query:
            return _rank(rows, query)[offset:offset + limit]
        return rows[offset:offset + limit]

    def likes_count(self, user_id: int) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM likes WHERE user_id = ?", (user_id,)).fetchone()[0]

    # ---------------------------------------------------------- versuri (cache LRCLIB)

    def get_lyrics(self, song_id: int) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute(
                "SELECT *, (julianday('now') - julianday(fetched_at)) AS age_days FROM lyrics WHERE song_id = ?",
                (song_id,),
            ).fetchone()

    def save_lyrics(self, song_id: int, synced: str | None, plain: str | None, instrumental: bool,
                    found: bool) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO lyrics (song_id, synced, plain, instrumental, found) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(song_id) DO UPDATE SET synced = excluded.synced, plain = excluded.plain,
                    instrumental = excluded.instrumental, found = excluded.found,
                    fetched_at = CURRENT_TIMESTAMP
                """,
                (song_id, synced, plain, int(instrumental), int(found)),
            )

    def delete(self, song_id: int) -> bool:
        with self._connect() as conn:
            deleted = conn.execute("DELETE FROM songs WHERE id = ?", (song_id,)).rowcount > 0
        with self._index_lock:
            self._index.pop(song_id, None)
        if deleted:
            self._emit("song_deleted", song_id=song_id)
        return deleted

    def random(self) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute("SELECT * FROM songs ORDER BY RANDOM() LIMIT 1").fetchone()

    def search(self, query: str, limit: int = 20, offset: int = 0) -> list[sqlite3.Row]:
        """Căutare tolerantă la greșeli după titlu/artist.

        Scorul se calculează pe indexul din memorie (cuvintele deja normalizate ale fiecărei
        piese), fără să citim toată tabela; din bază se citesc doar rândurile găsite.
        Tot e CPU (SequenceMatcher) — din cod async se apelează prin asyncio.to_thread.

        Fiecare cuvânt căutat e comparat cu cuvintele din „artist titlu”: potrivirea exactă
        sau parțială (început de cuvânt, bucată din cuvânt) contează maxim, iar greșelile de
        scriere („rapsody”, „metalica”, „queeen”) sunt acceptate dacă seamănă destul.
        Rezultatele sunt ordonate de la cea mai bună potrivire.
        """
        words = _tokens(query)
        if not words:
            return []
        with self._index_lock:
            entries = list(self._index.items())
        scored = []
        memo: dict[tuple[str, str], float] = {}       # aceleași perechi de cuvinte apar la multe piese
        for song_id, (tokens, joined) in entries:
            score = _score_tokens(words, tokens, joined, memo)
            if score is not None:
                scored.append((score, song_id))
        scored.sort(reverse=True)                      # aceeași ordine: scor, apoi id descrescător
        return self.get_many([song_id for _, song_id in scored[offset:offset + limit]])


def _rank(rows: list[sqlite3.Row], query: str) -> list[sqlite3.Row]:
    """Rândurile care se potrivesc cu `query`, de la cea mai bună potrivire."""
    words = _tokens(query)
    if not words:
        return []
    scored = []
    for row in rows:
        score = _match_score(words, f"{row['artist']} {row['title']}")
        if score is not None:
            scored.append((score, row["id"], row))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [row for _, _, row in scored]


def _index_entry(artist: str, title: str) -> tuple[list[str], str]:
    words = _tokens(f"{artist} {title}")
    return words, "".join(words)


# Cât de asemănător trebuie să fie un cuvânt ca să fie acceptat (0–1).
WORD_THRESHOLD = 0.72
# Media minimă pe toate cuvintele căutate.
QUERY_THRESHOLD = 0.8


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", _normalize(text))


def _pair_ratio(query_word: str, word: str) -> float:
    ratio = SequenceMatcher(None, query_word, word).ratio()
    # „bohem” vs „bohemian”: comparăm și cu începutul cuvântului, de aceeași lungime
    if len(word) > len(query_word) >= 3:
        ratio = max(ratio, SequenceMatcher(None, query_word, word[: len(query_word)]).ratio() - 0.05)
    return ratio


def _word_score(query_word: str, words: list[str], joined: str,
                memo: dict[tuple[str, str], float] | None = None) -> float:
    if query_word in joined:  # bucată exactă (și cuvinte lipite: „bohemianrhapsody”)
        return 1.0
    best = 0.0
    for word in words:
        if memo is None:
            ratio = _pair_ratio(query_word, word)
        else:
            key = (query_word, word)
            ratio = memo.get(key)
            if ratio is None:
                ratio = memo[key] = _pair_ratio(query_word, word)
        best = max(best, ratio)
    return best


def _match_score(query_words: list[str], text: str) -> float | None:
    words = _tokens(text)
    return _score_tokens(query_words, words, "".join(words))


def _score_tokens(query_words: list[str], words: list[str], joined: str,
                  memo: dict[tuple[str, str], float] | None = None) -> float | None:
    if not words:
        return None
    scores = [_word_score(q, words, joined, memo) for q in query_words]
    if min(scores) < WORD_THRESHOLD:
        return None
    average = sum(scores) / len(scores)
    return average if average >= QUERY_THRESHOLD else None


def source_url(playlist_row) -> str | None:
    """Linkul de unde a fost importat playlistul (coloana source_url), sau None."""
    return playlist_row["source_url"] or None
