"""Configurare comună pentru teste.

Variabilele de mediu sunt setate ÎNAINTE de orice import din proiect: config.py citește .env doar
pentru cheile care lipsesc (load_dotenv nu suprascrie), deci testele nu ating niciodată tokenul real,
baza reală (songs.db) sau utilizatorii reali.
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_TMP = Path(tempfile.mkdtemp(prefix="tgmusic_tests_"))

os.environ["BOT_TOKEN"] = "123:test-token"
os.environ["ALLOWED_USER_IDS"] = "1,2"
os.environ["ADMIN_USER_IDS"] = "1"
# Testele vechi verifică modul cu cerere ✅/❌; accesul deschis are testele lui (monkeypatch OPEN_ACCESS=True).
os.environ["OPEN_ACCESS"] = "0"
os.environ["DB_PATH"] = str(_TMP / "unused.db")
# În Docker, /update rulează testele în containerul botului: datele reale (/data) și modul overlay
# al lui yt-dlp nu trebuie să ajungă în teste.
os.environ["DATA_DIR"] = str(_TMP / "data")
os.environ.pop("YTDLP_OVERLAY", None)
os.environ.setdefault("LOG_LEVEL", "INFO")

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402


@pytest.fixture
def db(tmp_path):
    from database import Database
    database = Database(tmp_path / "t.db")
    yield database
    database.close()
