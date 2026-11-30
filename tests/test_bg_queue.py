"""„Ascultă în fundal”: coada trimisă în chat (ordine, limită, oprire, statistici) — fără Telegram real."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.methods import SendAudio

import runtime
from services import bg_queue


@pytest.fixture
def rdb(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "_db", None)
    db = runtime.init_db(tmp_path / "bg.db")
    monkeypatch.setattr(bg_queue, "SEND_INTERVAL", 0)
    yield db
    db.close()
    monkeypatch.setattr(runtime, "_db", None)
    bg_queue._jobs.clear()


class FakeBot:
    def __init__(self, bad_file_ids=(), retry_once_for=None, delay=0.0):
        self.audio: list[str] = []
        self.messages: list[str] = []
        self.bad, self.retry_for, self.delay = set(bad_file_ids), retry_once_for, delay
        self._retried = False

    async def send_message(self, chat_id, text, **_):
        self.messages.append(text)
        return SimpleNamespace(message_id=len(self.messages))

    async def edit_message_reply_markup(self, **_):
        return None

    async def send_audio(self, chat_id, file_id, **_):
        if self.delay:
            await asyncio.sleep(self.delay)
        if file_id in self.bad:
            raise TelegramBadRequest(method=SendAudio(chat_id=chat_id, audio=file_id), message="wrong file id")
        if file_id == self.retry_for and not self._retried:
            self._retried = True
            raise TelegramRetryAfter(method=SendAudio(chat_id=chat_id, audio=file_id), message="flood", retry_after=0)
        self.audio.append(file_id)


def _songs(db, n):
    return [db.save(f"u{i}", None, f"T{i}", "A", f"F{i}") for i in range(1, n + 1)]


async def _no_fetch(user_id, url):
    return None


def _run(bot, user, items, fetch=_no_fetch):
    async def go():
        task = bg_queue.start(bot, user, items, fetch)
        return await task
    return asyncio.run(go())


def test_order_preserved_and_no_plays_counted(rdb):
    ids = _songs(rdb, 4)
    order = [ids[2], ids[0], ids[3], ids[1]]
    bot = FakeBot()
    result = _run(bot, 1, [{"id": i} for i in order])
    assert bot.audio == [rdb.get(i)["file_id"] for i in order]
    assert result == {"sent": 4, "skipped": 0, "stopped": False}
    with rdb._connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM plays").fetchone()[0] == 0     # nu umflă statisticile
    assert "4" in bot.messages[0] and "4" in bot.messages[-1]


def test_single_send_still_counts_a_play(rdb):
    from services.delivery import send_by_file_id
    sid = _songs(rdb, 1)[0]
    asyncio.run(send_by_file_id(FakeBot(), 1, rdb.get(sid)))
    with rdb._connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM plays").fetchone()[0] == 1


def test_invalid_file_id_and_missing_songs_are_skipped(rdb):
    ids = _songs(rdb, 3)
    bot = FakeBot(bad_file_ids={rdb.get(ids[1])["file_id"]})
    result = _run(bot, 1, [{"id": ids[0]}, {"id": ids[1]}, {"id": 9999}, {"id": ids[2]}])
    assert result["sent"] == 2 and result["skipped"] == 2


def test_online_items_are_fetched_in_order(rdb):
    ids = _songs(rdb, 2)
    fetched = []

    async def fetch(user_id, url):
        fetched.append(url)
        return ids[1] if url.endswith("AAAAAAAAAAA") else None

    bot = FakeBot()
    result = _run(bot, 1, [{"id": ids[0]}, {"yt_id": "AAAAAAAAAAA"}, {"yt_id": "BBBBBBBBBBB"}], fetch)
    assert bot.audio == [rdb.get(ids[0])["file_id"], rdb.get(ids[1])["file_id"]]
    assert result["skipped"] == 1 and len(fetched) == 2


def test_retry_after_is_honoured(rdb):
    ids = _songs(rdb, 2)
    bot = FakeBot(retry_once_for=rdb.get(ids[0])["file_id"])
    assert _run(bot, 1, [{"id": i} for i in ids])["sent"] == 2


def test_stop_and_restart(rdb):
    ids = _songs(rdb, 30)
    bot = FakeBot(delay=0.01)

    async def scenario():
        first = bg_queue.start(bot, 1, [{"id": i} for i in ids], _no_fetch)
        await asyncio.sleep(0.03)
        assert bg_queue.is_running(1)
        second = bg_queue.start(bot, 1, [{"id": ids[0]}], _no_fetch)          # o cerere nouă o oprește pe prima
        r1 = await first
        r2 = await second
        assert bg_queue.stop(2) is False                                        # alt utilizator: nimic de oprit
        return r1, r2

    r1, r2 = asyncio.run(scenario())
    assert r1["stopped"] and r1["sent"] < 30
    assert r2 == {"sent": 1, "skipped": 0, "stopped": False}
    assert not bg_queue.is_running(1)


def test_normalize_validation_and_cap():
    items, capped = bg_queue.normalize([{"id": i} for i in range(1, 601)])
    assert len(items) == bg_queue.MAX_ITEMS and capped
    assert bg_queue.normalize([{"yt_id": "dQw4w9WgXcQ"}, {"id": 3}]) == ([{"yt_id": "dQw4w9WgXcQ"}, {"id": 3}], False)
    for bad in (None, [], [{"id": "x"}], [{"yt_id": "short"}], [{"id": 0}], [{"id": True}], ["1"]):
        with pytest.raises(bg_queue.BadQueue):
            bg_queue.normalize(bad)


def test_api_send_queue(rdb, monkeypatch):
    import webapp
    started = []
    monkeypatch.setattr(bg_queue, "start", lambda bot, uid, items, fetch, capped=False: started.append((uid, items)))
    app = webapp.MusicWebApp(SimpleNamespace(), rdb, None, None, None, None, None)

    class Req:
        def __init__(self, body):
            self.body = body

        def __getitem__(self, k):
            return {"user_id": 7}[k]

        async def json(self):
            return self.body

    ok = asyncio.run(app.send_queue(Req({"items": [{"id": 5}, {"yt_id": "dQw4w9WgXcQ"}]})))
    assert ok.status == 200 and json.loads(ok.body)["total"] == 2
    assert started == [(7, [{"id": 5}, {"yt_id": "dQw4w9WgXcQ"}])]
    bad = asyncio.run(app.send_queue(Req({"items": []})))
    assert bad.status == 400 and json.loads(bad.body)["error"] == "bad_queue"


def test_stop_button_only_stops_own_job(rdb, monkeypatch):
    from handlers.profile import cb_bgq_stop
    stopped = []
    monkeypatch.setattr(bg_queue, "stop", lambda uid: stopped.append(uid) or False)
    answers = []

    async def answer(text=None, **_):
        answers.append(text)

    cb = SimpleNamespace(from_user=SimpleNamespace(id=42), answer=answer)
    asyncio.run(cb_bgq_stop(cb, "ro"))
    assert stopped == [42] and answers[-1]                     # „Nu e nicio trimitere în curs.”
