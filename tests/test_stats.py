"""Statistica pe lună / an: granițe în ora locală, rezumat, grafic, /api/stats și rezumatul anual.

Fusul orar e fixat în teste la UTC+2 (Chișinău iarna) prin înlocuirea conversiilor din stats.py,
ca rezultatul să nu depindă de fusul orar al calculatorului care rulează testele.
"""

import asyncio
import datetime as dt
from types import SimpleNamespace

import pytest

import jobs
import runtime
import stats

OFFSET = dt.timedelta(hours=2)


@pytest.fixture(autouse=True)
def fixed_tz(monkeypatch):
    monkeypatch.setattr(stats, "local_to_utc", lambda local: (local - OFFSET).strftime(stats.SQL_TS))
    monkeypatch.setattr(stats, "to_local",
                        lambda text: dt.datetime.strptime(text[:19], stats.SQL_TS) + OFFSET)
    monkeypatch.setattr(stats, "today", lambda: dt.date(2026, 11, 29))


@pytest.fixture
def rdb(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "_db", None)
    db = runtime.init_db(tmp_path / "stats.db")
    yield db
    db.close()
    monkeypatch.setattr(runtime, "_db", None)


def _plays(db, rows):
    with db._connect() as conn:
        conn.executemany("INSERT INTO plays (user_id, song_id, played_at) VALUES (?, ?, ?)", rows)


@pytest.fixture
def library(rdb):
    a = rdb.save("u1", None, "Alpha", "Band A", "F1", duration=180)
    b = rdb.save("u2", None, "Beta", "band a", "F2", duration=240)        # același artist, altă scriere
    c = rdb.save("u3", None, "Gamma", "Band C", "F3")                      # durată necunoscută
    _plays(rdb, [
        (1, a, "2026-10-31 21:30:00"),   # local 31 oct 23:30 → octombrie
        (1, a, "2026-10-31 22:30:00"),   # local 1 nov 00:30 → noiembrie
        (1, a, "2026-11-05 10:00:00"),
        (1, b, "2026-11-06 10:00:00"),
        (1, c, "2026-11-06 11:00:00"),
        (1, b, "2025-03-01 10:00:00"),   # anul trecut
        (2, a, "2026-11-07 10:00:00"),   # alt utilizator
    ])
    return SimpleNamespace(a=a, b=b, c=c)


# ---------------------------------------------------------------- helpers

def test_bounds_and_shift():
    assert stats.bounds("month", 2026, 12) == (dt.datetime(2026, 12, 1), dt.datetime(2027, 1, 1))
    assert stats.bounds("year", 2026) == (dt.datetime(2026, 1, 1), dt.datetime(2027, 1, 1))
    assert stats.shift("month", 2026, 1, -1) == (2025, 12)
    assert stats.shift("month", 2026, 12, 1) == (2027, 1)
    assert stats.utc_bounds("month", 2026, 11) == ("2026-10-31 22:00:00", "2026-11-30 22:00:00")


def test_resolve_validation():
    first = dt.date(2025, 3, 1)
    got = stats.resolve(None, None, None, first)
    assert (got["period"], got["year"], got["month"], got["has_prev"], got["has_next"]) == ("month", 2026, 11, True, False)
    assert stats.resolve("year", "2025", None, first)["has_prev"] is False
    for bad in (("week", None, None), ("month", "2026", "13"), ("month", "2026", "12"), ("month", "2025", "2"),
                ("year", "2027", None), ("month", "abc", None)):
        with pytest.raises(stats.BadPeriod):
            stats.resolve(*bad, first)


def test_bucket_zero_fills_and_uses_local_time():
    rows = ["2026-10-31 22:30:00", "2026-11-05 10:00:00", "2026-11-05 11:00:00"]
    days = stats.bucket("month", rows, 2026, 11)
    assert len(days) == 30 and days[0] == {"key": "2026-11-01", "plays": 1}
    assert days[4] == {"key": "2026-11-05", "plays": 2}
    months = stats.bucket("year", rows, 2026, None)
    assert len(months) == 12 and months[10] == {"key": "2026-11", "plays": 3}


# ---------------------------------------------------------------- baza

def test_month_vs_year_summary(rdb, library):
    nov = rdb.period_summary(1, *stats.utc_bounds("month", 2026, 11))
    assert nov == {"plays": 4, "minutes": round((180 + 180 + 240) / 60), "unknown_duration_plays": 1,
                   "songs": 3, "artists": 2}
    oct_ = rdb.period_summary(1, *stats.utc_bounds("month", 2026, 10))
    assert oct_["plays"] == 1                                   # 23:30 local pe 31 oct rămâne în octombrie
    year = rdb.period_summary(1, *stats.utc_bounds("year", 2026))
    assert year["plays"] == 5                                   # fără 2025 și fără utilizatorul 2
    assert rdb.period_summary(2, *stats.utc_bounds("year", 2026))["plays"] == 1


def test_top_lists_per_period(rdb, library):
    start, end = stats.utc_bounds("year", 2026)
    assert [(r["title"], r["n"]) for r in rdb.period_top_songs(1, start, end, 5)][0] == ("Alpha", 3)
    assert rdb.first_play_at(1) == "2025-03-01 10:00:00"


# ---------------------------------------------------------------- /api/stats

def _api(rdb, query, uid=1):
    import webapp
    from aiohttp.test_utils import make_mocked_request
    app = webapp.MusicWebApp(None, rdb, None, None, None, None, None)
    request = make_mocked_request("GET", "/api/stats?" + query)
    request["user_id"] = uid
    resp = asyncio.run(app.stats(request))
    import json
    return resp.status, json.loads(resp.body)


def test_api_stats_month_and_year(rdb, library):
    status, d = _api(rdb, "period=month&year=2026&month=11")
    assert status == 200 and d["summary"]["plays"] == 4 and d["has_prev"] and not d["has_next"]
    assert d["top_songs"][0]["title"] in ("Alpha", "Beta") and "period_plays" in d["top_songs"][0]
    assert len(d["activity"]) == 30
    status, d = _api(rdb, "period=year&year=2026")
    assert status == 200 and d["summary"]["plays"] == 5 and len(d["activity"]) == 12
    assert d["top_artists"][0]["plays"] == 4                   # „Band A” + „band a”: același artist (fără diferență de litere)


def test_api_stats_rejects_bad_periods(rdb, library):
    for q in ("period=month&year=2026&month=12", "period=month&year=2025&month=1", "period=decade",
              "period=month&month=x"):
        status, d = _api(rdb, q)
        assert status == 400 and d["error"] == "bad_period", q


def test_api_stats_new_user_only_current_period(rdb):
    status, d = _api(rdb, "", uid=5)
    assert status == 200 and d["summary"]["plays"] == 0 and not d["has_prev"] and not d["has_next"]


# ---------------------------------------------------------------- rezumatul anual

class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append((chat_id, text))


async def _no_sleep(*_):
    return None


def test_yearly_recap_sent_once(rdb, library, monkeypatch):
    monkeypatch.setattr(jobs.asyncio, "sleep", _no_sleep)
    for uid in (1, 2, 99):
        rdb.set_lang(uid, "ro")
    bot = FakeBot()
    assert asyncio.run(jobs.send_yearly_recaps(bot, dt.date(2027, 1, 1))) == 2     # 1 și 2; 99 nu are acces
    text = dict(bot.sent)[1]
    assert "2026" in text and "Alpha" in text and "noiembrie" in text.lower()
    assert asyncio.run(jobs.send_yearly_recaps(bot, dt.date(2027, 1, 3))) == 0     # deja trimis


def test_yearly_recap_only_first_week_of_january(rdb):
    bot = FakeBot()
    assert asyncio.run(jobs.send_yearly_recaps(bot, dt.date(2027, 1, 8))) == 0
    assert asyncio.run(jobs.send_yearly_recaps(bot, dt.date(2026, 12, 1))) == 0
    assert rdb.get_meta("recap-year:2026") is None
