"""Cache-ul local de piese (cache/{song_id}.mp3 sau .m4a), folosit la redarea în aplicație.

Bot API dă înapoi doar fișiere de maxim 20 MB, așa că piesele mai mari pot fi redate în aplicație
doar dacă le-am păstrat la descărcare. La depășirea limitei de spațiu se șterg întâi piesele mici
(pot fi luate oricând din nou de pe Telegram), abia apoi cele mari.

Funcțiile sunt blocante — se rulează prin asyncio.to_thread.
"""

import logging
import shutil
import time
from pathlib import Path

import config

log = logging.getLogger("music_bot.cache")

CACHE_DIR = config.DATA_DIR / "cache"
CACHE_MAX_BYTES = config.CACHE_MAX_MB * 1024 * 1024
TG_DOWNLOAD_LIMIT = 20 * 1024 * 1024   # cât poate descărca botul înapoi prin get_file
OVER_LIMIT_WARN_EVERY = 3600           # secunde între avertismentele „cache plin doar cu piese mari”
_last_over_limit_warn = 0.0

# Extensiile păstrate în cache și Content-Type-ul lor (pentru /api/audio).
CONTENT_TYPES = {".mp3": "audio/mpeg", ".m4a": "audio/mp4"}
DEFAULT_EXT = ".mp3"

CACHE_DIR.mkdir(exist_ok=True)


def path_for(song_id: int, ext: str | None = None) -> Path:
    """Fișierul piesei din cache: cel existent (orice extensie), sau calea nouă pentru `ext`."""
    if ext is None:
        for known in CONTENT_TYPES:
            p = CACHE_DIR / f"{song_id}{known}"
            if p.exists():
                return p
        ext = DEFAULT_EXT
    return CACHE_DIR / f"{song_id}{normalize_ext(ext)}"


def normalize_ext(ext: str | None) -> str:
    ext = (ext or "").lower()
    if not ext.startswith("."):
        ext = "." + ext
    return ext if ext in CONTENT_TYPES else (".m4a" if ext in (".mp4", ".aac") else DEFAULT_EXT)


def content_type(path: Path) -> str:
    return CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")


def _cached_files() -> list[Path]:
    return [p for ext in CONTENT_TYPES for p in CACHE_DIR.glob(f"*{ext}")]


def _scan() -> list[tuple[float, int, Path]]:
    files = []
    for p in _cached_files():
        try:
            st = p.stat()
        except OSError:
            continue
        files.append((st.st_mtime, st.st_size, p))
    return files


def stats() -> dict:
    """Mărimea cache-ului: total, câte fișiere și câte sunt „protejate” (> 20 MB)."""
    files = _scan()
    return {
        "total_bytes": sum(size for _, size, _ in files),
        "files": len(files),
        "protected_files": sum(1 for _, size, _ in files if size > TG_DOWNLOAD_LIMIT),
    }


def trim() -> None:
    """Păstrează cache-ul sub CACHE_MAX_BYTES: piesele mici și vechi pleacă primele.

    Piesele de peste 20 MB nu se șterg niciodată: Bot API nu le mai dă înapoi, deci fără cache
    n-ar mai putea fi redate în aplicație. Dacă doar ele depășesc limita, scriem un avertisment.
    """
    global _last_over_limit_warn
    files = _scan()
    total = sum(size for _, size, _ in files)
    if total <= CACHE_MAX_BYTES:
        return
    removed, freed = 0, 0
    for _, size, p in sorted(f for f in files if f[1] <= TG_DOWNLOAD_LIMIT):
        if total <= CACHE_MAX_BYTES:
            break
        p.unlink(missing_ok=True)
        total -= size
        removed += 1
        freed += size
    if removed:
        log.info("Cache curățat: %s fișiere (%.1f MB), rămân %.1f MB", removed, freed / 2**20, total / 2**20)
    now = time.monotonic()
    if total > CACHE_MAX_BYTES and now - _last_over_limit_warn >= OVER_LIMIT_WARN_EVERY:
        _last_over_limit_warn = now
        protected = sum(1 for _, size, _ in files if size > TG_DOWNLOAD_LIMIT)
        log.warning("Cache-ul are %.1f MB (limita %s MB) doar din %s piese > 20 MB, care nu se șterg. "
                    "Mărește CACHE_MAX_MB în .env.", total / 2**20, CACHE_MAX_BYTES // 2**20, protected)


def store(song_id: int, src: str | Path) -> None:
    """Copiază piesa proaspăt descărcată în cache (înainte să fie șters folderul temporar)."""
    remove(song_id)                                   # o versiune veche, poate cu altă extensie
    dst = path_for(song_id, Path(src).suffix)
    tmp = dst.with_suffix(".part")
    shutil.copyfile(src, tmp)
    tmp.replace(dst)
    trim()


def remove(song_id: int) -> None:
    for ext in CONTENT_TYPES:
        (CACHE_DIR / f"{song_id}{ext}").unlink(missing_ok=True)
