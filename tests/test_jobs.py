"""jobs.py: luna trecută și rezumatul lunar (cu un bot fals și o bază temporară)."""

import asyncio
import datetime as dt

import pytest

import jobs
import runtime


def test_previous_month():
    assert jobs.previous_month(dt.date(2026, 11, 27)) == (dt.date(2026, 10, 1), dt.date(2026, 11, 1))
    assert jobs.previous_month(dt.date(2027, 1, 1)) == (dt.date(2026, 12, 1), dt.date(2027, 1, 1))
    assert jobs.previous_month(dt.date(2028, 3, 1)) == (dt.date(2028, 2, 1), dt.date(2028, 3, 1))


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append((chat_id, text))


@pytest.fixture
def tmp_runtime_db(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "_db", None)
    db = runtime.init_db(tmp_path / "jobs.db")
    yield db
    monkeypatch.setattr(runtime, "_db", None)


async def _no_sleep(*_):
    return None


def test_monthly_recap_sent_once(tmp_runtime_db, monkeypatch):
    db = tmp_runtime_db
    monkeypatch.setattr(jobs.asyncio, "sleep", _no_sleep)
    sid = db.save("u1", None, "Song", "Band", "F1")
    for uid, lang in ((1, "en"), (2, "ro"), (99, "en")):     # 99 nu e în ALLOWED_USER_IDS
        db.set_lang(uid, lang)
    with db._connect() as conn:
        conn.executemany("INSERT INTO plays (user_id, song_id, played_at) VALUES (?, ?, ?)",
                         [(1, sid, "2026-10-10 12:00:00"), (1, sid, "2026-10-11 12:00:00"),
                          (99, sid, "2026-10-12 12:00:00")])
    bot = FakeBot()
    assert asyncio.run(jobs.send_monthly_recaps(bot, dt.date(2026, 11, 1))) == 1
    assert [chat for chat, _ in bot.sent] == [1]          # 2 n-a ascultat nimic, 99 nu are acces
    assert "Band" in bot.sent[0][1]
    assert asyncio.run(jobs.send_monthly_recaps(bot, dt.date(2026, 11, 2))) == 0   # deja trimis luna asta


def test_monthly_recap_skipped_after_day_7(tmp_runtime_db):
    bot = FakeBot()
    assert asyncio.run(jobs.send_monthly_recaps(bot, dt.date(2026, 11, 8))) == 0
    assert tmp_runtime_db.get_meta("recap:2026-11") is None
