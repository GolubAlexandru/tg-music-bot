"""/update: pașii (pip, teste), revenirea la versiunea veche, repornirea cu codul 4 și nota de după pornire.

Niciun pip / pytest real: `run` e înlocuit cu un runner fals care răspunde după comandă.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest

import runtime
from services import updater


@pytest.fixture
def rdb(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "_db", None)
    db = runtime.init_db(tmp_path / "upd.db")
    yield db
    db.close()
    monkeypatch.setattr(runtime, "_db", None)


class FakeEnv:
    """Versiunea „instalată” + runner fals: pip -U schimbă versiunea, pin o readuce."""

    def __init__(self, monkeypatch, old="2026.1.1", new="2026.2.2", pip_code=0, tests_code=0,
                 tests_out="5 passed"):
        self.version, self.new = old, new
        self.pip_code, self.tests_code, self.tests_out = pip_code, tests_code, tests_out
        self.calls: list[tuple[list[str], dict | None]] = []
        self.reports: list[tuple[str, dict]] = []
        monkeypatch.setattr(updater.maintenance, "installed_ytdlp_version", lambda: self.version)

    async def run(self, cmd, timeout, env):
        self.calls.append((cmd, env))
        if "pytest" in cmd:
            return self.tests_code, self.tests_out
        if "-U" in cmd:
            if self.pip_code == 0:
                self.version = self.new
            return self.pip_code, "pip output"
        pinned = cmd[-1].split("==")[1]           # yt-dlp[default]==<veche>
        self.version = pinned
        return 0, "rolled back"

    async def report(self, key, params):
        self.reports.append((key, params))

    def keys(self):
        return [k for k, _ in self.reports]


def _update(env, chat_id=1):
    return asyncio.run(updater.run_update(env.report, chat_id, run=env.run))


def test_success_requests_restart_and_saves_notice(rdb, monkeypatch):
    env = FakeEnv(monkeypatch)
    result = _update(env)
    assert result.status == "restart" and (result.old, result.new) == ("2026.1.1", "2026.2.2")
    assert env.keys() == ["update_start", "update_step_tests", "update_restarting"]
    assert json.loads(rdb.get_meta(updater.RESTART_NOTICE_KEY)) == {"chat_id": 1, "old": "2026.1.1",
                                                                    "new": "2026.2.2"}


def test_upgrade_only_touches_ytdlp(rdb, monkeypatch):
    env = FakeEnv(monkeypatch)
    _update(env)
    pip_cmd = env.calls[0][0]
    assert pip_cmd[-3:] == ["--upgrade-strategy", "only-if-needed", "yt-dlp[default]"]


def test_already_up_to_date_does_not_restart(rdb, monkeypatch):
    env = FakeEnv(monkeypatch, new="2026.1.1")
    result = _update(env)
    assert result.status == "uptodate" and env.keys()[-1] == "update_uptodate"
    assert not any("pytest" in c for c, _ in env.calls)
    assert not rdb.get_meta(updater.RESTART_NOTICE_KEY)


def test_pip_failure_reports_and_keeps_old_version(rdb, monkeypatch):
    env = FakeEnv(monkeypatch, pip_code=1)
    result = _update(env)
    assert result.status == "failed" and result.step == "pip"
    assert env.version == "2026.1.1" and "update_failed" in env.keys()
    assert not rdb.get_meta(updater.RESTART_NOTICE_KEY)


def test_test_failure_rolls_back_without_restart(rdb, monkeypatch):
    env = FakeEnv(monkeypatch, tests_code=1, tests_out="FAILED tests/test_x.py <boom>")
    result = _update(env)
    assert result.status == "failed" and result.step == "tests"
    assert env.version == "2026.1.1"                                   # readus la versiunea veche
    assert env.calls[-1][0][-1] == "yt-dlp[default]==2026.1.1"
    assert env.keys()[-2:] == ["update_failed", "update_rolled_back"]
    failed = dict(env.reports)["update_failed"]
    assert "&lt;boom&gt;" in failed["output"]                          # ieșirea e scăpată pentru HTML
    assert not rdb.get_meta(updater.RESTART_NOTICE_KEY)


def test_missing_pytest_skips_tests_with_warning(rdb, monkeypatch):
    env = FakeEnv(monkeypatch, tests_code=1, tests_out="No module named pytest")
    result = _update(env)
    assert result.status == "restart" and "update_no_tests" in env.keys()


def test_timeout_is_a_failure(rdb, monkeypatch):
    env = FakeEnv(monkeypatch, tests_code=-1, tests_out="timeout după 300 s")
    assert _update(env).status == "failed" and env.version == "2026.1.1"


def test_tests_run_without_secrets(rdb, monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", "999:real-secret")
    monkeypatch.setenv("SPOTIFY_CLIENT_SECRET", "shh")
    env = FakeEnv(monkeypatch)
    _update(env)
    test_env = next(e for c, e in env.calls if "pytest" in c)
    assert "BOT_TOKEN" not in test_env and "SPOTIFY_CLIENT_SECRET" not in test_env


def test_concurrent_update_is_busy(rdb, monkeypatch):
    env = FakeEnv(monkeypatch)
    gate = asyncio.Event()
    original = env.run

    async def slow_run(cmd, timeout, e):
        await gate.wait()
        return await original(cmd, timeout, e)

    async def scenario():
        first = asyncio.create_task(updater.run_update(env.report, 1, run=slow_run))
        await asyncio.sleep(0)
        second = await updater.run_update(env.report, 1, run=slow_run)
        gate.set()
        return second, await first

    second, first = asyncio.run(scenario())
    assert second.status == "busy" and first.status == "restart"


# ---------------------------------------------------------------- repornire

def test_request_restart_stops_polling(monkeypatch):
    stopped = []

    class FakeDp:
        async def stop_polling(self):
            stopped.append(True)

    monkeypatch.setattr(runtime, "restart_requested", False)
    runtime.set_dispatcher(FakeDp())
    try:
        asyncio.run(runtime.request_restart())
        assert stopped == [True] and runtime.restart_requested
        assert runtime.RESTART_EXIT == 4
    finally:
        runtime.set_dispatcher(None)
        runtime.restart_requested = False


def test_wait_for_imports_waits_then_gives_up(monkeypatch):
    waits = []

    async def on_wait(count):
        waits.append(count)

    monkeypatch.setattr(runtime, "active_imports", {7: (1, asyncio.Event())})
    asyncio.run(runtime.wait_for_imports(on_wait, max_wait=0.03, poll=0.01))
    assert waits == [1]                       # anunțat o singură dată, apoi repornește oricum

    monkeypatch.setattr(runtime, "active_imports", {})
    waits.clear()
    asyncio.run(runtime.wait_for_imports(on_wait, max_wait=1, poll=0.01))
    assert waits == []


def test_restart_notice_sent_once(rdb):
    import bot as bot_module
    sent = []

    class FakeBot:
        async def send_message(self, chat_id, text, **_):
            sent.append((chat_id, text))

    rdb.set_meta(updater.RESTART_NOTICE_KEY, json.dumps({"chat_id": 1, "old": "a", "new": "b"}))
    asyncio.run(bot_module.send_restart_notice(FakeBot()))
    asyncio.run(bot_module.send_restart_notice(FakeBot()))
    assert len(sent) == 1 and "a → b" in sent[0][1]


def test_update_commands_are_admin_only():
    from handlers.admin import IsAdmin
    assert asyncio.run(IsAdmin()(SimpleNamespace(from_user=SimpleNamespace(id=2)))) is False
    assert asyncio.run(IsAdmin()(SimpleNamespace(from_user=SimpleNamespace(id=1)))) is True
