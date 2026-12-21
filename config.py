"""Setările botului, citite din fișierul .env."""

import os
import re
import shutil
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Unde stau datele botului (baza, cache/, backups/, logs/, spotify_token.json, bot.lock).
# Implicit lângă cod; în Docker e volumul /data, ca imaginea să poată fi înlocuită fără pierderi.
DATA_DIR = Path(os.getenv("DATA_DIR", "").strip() or BASE_DIR)
DATA_DIR.mkdir(parents=True, exist_ok=True)


def _fail(msg: str) -> None:
    print(f"[EROARE CONFIG] {msg}", file=sys.stderr)
    sys.exit(1)


BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    _fail("Lipsește BOT_TOKEN în fișierul .env.")

def _parse_ids(name: str) -> list[int]:
    """Lista de ID-uri dintr-o variabilă .env, în ordinea în care sunt scrise."""
    try:
        return [int(x) for x in re.split(r"[,\s;]+", os.getenv(name, "")) if x]
    except ValueError:
        _fail(f"{name} trebuie să conțină doar numere, separate prin virgulă.")


_allowed = _parse_ids("ALLOWED_USER_IDS")
ALLOWED_USER_IDS = set(_allowed)
if not ALLOWED_USER_IDS:
    print("[ATENȚIE] ALLOWED_USER_IDS e gol: nu există niciun admin, deci nimeni nu poate aproba cererile de acces. "
          "Pune măcar ID-ul tău în ALLOWED_USER_IDS (sau ADMIN_USER_IDS).")

# Adminii pot șterge orice melodie din bibliotecă (ceilalți doar ce au adăugat ei).
# Implicit: primul ID din ALLOWED_USER_IDS.
ADMIN_USER_IDS = set(_parse_ids("ADMIN_USER_IDS")) or set(_allowed[:1])

# Acces deschis (implicit): oricine scrie botului primește acces pe loc, adminii sunt doar anunțați
# (și îl pot scoate cu /remove). OPEN_ACCESS=0 → modul vechi, cu cerere ✅ Aprobă / ❌ Refuză.
OPEN_ACCESS = os.getenv("OPEN_ACCESS", "1").strip().lower() not in ("0", "false", "no", "off")

DB_PATH = Path(os.getenv("DB_PATH", "") or DATA_DIR / "songs.db")

# Opțional: calea către ffmpeg (fișierul ffmpeg.exe sau folderul lui). Implicit e căutat în PATH.
_ffmpeg = os.getenv("FFMPEG_PATH", "").strip()
if _ffmpeg and Path(_ffmpeg).is_dir():
    _ffmpeg = shutil.which("ffmpeg", path=_ffmpeg) or ""
FFMPEG_PATH = _ffmpeg or shutil.which("ffmpeg") or ""

# Aplicația din Telegram (Mini App): serverul local + linkul public HTTPS.
WEBAPP_PORT = int(os.getenv("WEBAPP_PORT", "") or 8080)
# Dacă ai un domeniu propriu cu HTTPS, pune-l aici; altfel se folosește un tunel Cloudflare gratuit.
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip()
# Unde ascultă serverul aplicației. Implicit doar local; în Docker 0.0.0.0 (portul e publicat doar pe
# 127.0.0.1 al gazdei, de unde îl preia Caddy → https://bot.silvrx.site).
WEBAPP_HOST = os.getenv("WEBAPP_HOST", "").strip() or "127.0.0.1"
_cf = os.getenv("CLOUDFLARED_PATH", "").strip()
CLOUDFLARED_PATH = _cf or shutil.which("cloudflared") or next(
    (p for p in (r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
                 r"C:\Program Files\cloudflared\cloudflared.exe") if Path(p).exists()),
    "",
)

# Câte piese se importă maximum dintr-un playlist Spotify / Apple / Yandex / Deezer etc.
IMPORT_MAX = int(os.getenv("IMPORT_MAX", "") or 1000)

# Opțional: chei pentru API-ul oficial Spotify (gratuit, developer.spotify.com) → importă playlisturi
# întregi. Fără ele, de pe Spotify se pot citi doar primele 100 de piese.
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "").strip()
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "").strip()

# Câți MB poate ocupa cache/ (MP3-urile păstrate pentru aplicație). Piesele > 20 MB nu se șterg niciodată.
try:
    CACHE_MAX_MB = int(os.getenv("CACHE_MAX_MB", "") or 500)
except ValueError:
    _fail("CACHE_MAX_MB trebuie să fie un număr întreg (MB).")
if CACHE_MAX_MB <= 0:
    _fail("CACHE_MAX_MB trebuie să fie mai mare ca 0.")

# Nivelul jurnalului (logs/bot.log + consolă): DEBUG, INFO, WARNING, ERROR. Implicit INFO.
_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
LOG_LEVEL = os.getenv("LOG_LEVEL", "").strip().upper() or "INFO"
if LOG_LEVEL == "WARN":
    LOG_LEVEL = "WARNING"
if LOG_LEVEL not in _LOG_LEVELS:
    print(f"[ATENTIE] LOG_LEVEL={LOG_LEVEL!r} nu e valid ({', '.join(_LOG_LEVELS)}); folosesc INFO.")
    LOG_LEVEL = "INFO"

# Opțional: fișier cookies.txt (format Netscape) pentru videoclipuri cu restricție de vârstă.
COOKIES_FILE = os.getenv("COOKIES_FILE", "").strip() or None
