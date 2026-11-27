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
os.environ["DB_PATH"] = str(_TMP / "unused.db")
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
