"""Starea comună a botului: baza de date, semafoarele, linkul aplicației, sarcinile din fundal.

Baza se deschide abia la init_db(), apelat din bot.main() DUPĂ blocarea bot.lock: o a doua copie
a botului se oprește înainte să atingă (sau să migreze) baza.
"""

import asyncio
import contextlib
import logging
from pathlib import Path

import config
from database import Database
from i18n import DEFAULT_LANG

log = logging.getLogger("music_bot")

UPLOAD_TIMEOUT = 300                   # secunde, pentru fișiere mari
IMPORT_WORKERS = 6                     # piese procesate deodată la import: căutările și descărcările se suprapun
download_slots = asyncio.Semaphore(2)  # maximum 2 descărcări simultan
search_slots = asyncio.Semaphore(4)    # maximum 4 căutări YouTube simultan (la import)

# playlist_id → (user_id, „oprește”) pentru importurile în curs
active_imports: dict[int, tuple[int, asyncio.Event]] = {}


# ---------------------------------------------------------------- baza de date

_db: Database | None = None


def init_db(path: Path | None = None) -> Database:
    """Deschide (și migrează) baza. Apelat o singură dată, după blocarea instanței."""
    global _db
    _db = Database(path or config.DB_PATH)
    return _db


def get_db() -> Database:
    if _db is None:
        raise RuntimeError("Baza de date nu e deschisă: apelează runtime.init_db() întâi.")
    return _db


class _DbProxy:
    """`runtime.db.metoda(...)` → baza deschisă de init_db(); eroare clară dacă nu e încă deschisă."""

    def __getattr__(self, name):
        return getattr(get_db(), name)


db = _DbProxy()


def user_lang(user_id: int) -> str:
    row = db.get_user(user_id)
    return row["lang"] if row and row["lang"] else DEFAULT_LANG


# ---------------------------------------------------------------- linkul aplicației (Mini App)

_webapp_url: str | None = None


def get_webapp_url() -> str | None:
    return _webapp_url


def set_webapp_url(url: str | None) -> None:
    global _webapp_url
    _webapp_url = url


# ---------------------------------------------------------------- un lock per URL

# Același link cerut de două ori simultan se descarcă o singură dată; a doua cerere așteaptă
# și retrimite apoi după file_id.
_url_locks: dict[str, asyncio.Lock] = {}
_url_waiting: dict[str, int] = {}


@contextlib.asynccontextmanager
async def url_lock(url: str):
    lock = _url_locks.setdefault(url, asyncio.Lock())
    _url_waiting[url] = _url_waiting.get(url, 0) + 1
    try:
        async with lock:
            yield
    finally:
        _url_waiting[url] -= 1
        if not _url_waiting[url]:  # nimeni nu mai folosește linkul → eliberăm memoria
            del _url_waiting[url], _url_locks[url]


# ---------------------------------------------------------------- sarcini în fundal

_bg_tasks: set[asyncio.Task] = set()


def spawn_bg(coro) -> asyncio.Task:
    """Pornește o corutină în fundal și ține referința până se termină (altfel o poate șterge GC)."""
    task = asyncio.create_task(coro)
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)
    return task


# ---------------------------------------------------------------- repornire cerută (/update)

RESTART_EXIT = 4                       # systemd / start_bot.bat repornesc botul la codul ăsta
IMPORT_WAIT_MAX = 30 * 60              # secunde: cât așteptăm importurile în curs înainte de repornire
IMPORT_WAIT_POLL = 10

_dispatcher = None
restart_requested = False


def set_dispatcher(dp) -> None:
    global _dispatcher
    _dispatcher = dp


async def wait_for_imports(on_wait=None, max_wait: float = IMPORT_WAIT_MAX, poll: float = IMPORT_WAIT_POLL) -> None:
    """Așteaptă (cel mult max_wait) să se termine importurile de playlist, ca să nu le tăiem la jumătate."""
    waited, announced = 0.0, False
    while active_imports and waited < max_wait:
        if not announced and on_wait is not None:
            await on_wait(len(active_imports))
            announced = True
        log.info("Repornire amânată: %s importuri în curs", len(active_imports))
        await asyncio.sleep(poll)
        waited += poll
    if active_imports:
        log.warning("Repornesc deși %s importuri rulează încă (am așteptat %s s)", len(active_imports), int(waited))


async def request_restart() -> None:
    """Oprește polling-ul; bot.main() închide totul curat și iese cu RESTART_EXIT."""
    global restart_requested
    restart_requested = True
    log.info("Repornire cerută: opresc polling-ul")
    if _dispatcher is not None:
        await _dispatcher.stop_polling()
