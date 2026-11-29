"""Întreținere: verificarea versiunii yt-dlp și backup-ul zilnic al bazei de date.

Funcțiile sunt blocante — botul le rulează prin asyncio.to_thread, în fundal.
"""

import datetime as dt
import importlib.metadata
import logging
import re
import sqlite3
from pathlib import Path

import requests
import yt_dlp.version

log = logging.getLogger("music_bot.maintenance")

BACKUP_KEEP = 7   # câte backup-uri zilnice păstrăm


# ---------------------------------------------------------------- yt-dlp

def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", version))


def installed_ytdlp_version() -> str:
    """Versiunea yt-dlp instalată ACUM pe disc (după un pip install, înainte de repornire, diferă de cea încărcată)."""
    try:
        return importlib.metadata.version("yt-dlp")
    except importlib.metadata.PackageNotFoundError:
        return yt_dlp.version.__version__


def ytdlp_versions() -> tuple[str, str | None]:
    """(versiunea instalată, cea mai nouă de pe PyPI — sau None dacă PyPI nu răspunde)."""
    current = installed_ytdlp_version()
    try:
        r = requests.get("https://pypi.org/pypi/yt-dlp/json", timeout=20)
        r.raise_for_status()
        return current, r.json()["info"]["version"]
    except (requests.RequestException, ValueError, KeyError) as exc:
        log.info("Nu pot verifica versiunea yt-dlp: %s", exc)
        return current, None


def is_newer(latest: str | None, current: str) -> bool:
    return bool(latest) and _version_key(latest) > _version_key(current)


# ---------------------------------------------------------------- backup

def backup_db(db_path: Path, backup_dir: Path, keep: int = BACKUP_KEEP) -> Path | None:
    """Copie consistentă a bazei (API-ul de backup SQLite — merge și cu botul pornit).

    Cel mult un backup pe zi (songs-AAAA-LL-ZZ.db); se păstrează ultimele `keep`.
    Întoarce calea backup-ului nou, sau None dacă cel de azi există deja.
    """
    backup_dir.mkdir(exist_ok=True)
    target = backup_dir / f"{db_path.stem}-{dt.date.today():%Y-%m-%d}.db"
    if target.exists():
        return None
    tmp = target.with_suffix(".part")
    src = sqlite3.connect(db_path)
    try:
        dst = sqlite3.connect(tmp)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    tmp.replace(target)

    old = sorted(backup_dir.glob(f"{db_path.stem}-????-??-??.db"))
    for path in old[:-keep] if keep > 0 else []:
        path.unlink(missing_ok=True)
    log.info("Backup baza de date: %s", target.name)
    return target
