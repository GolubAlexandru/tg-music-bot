"""Accesul aprobat din Telegram: stări în bază, decizia unică (is_allowed) și toate locurile care o folosesc.

Rândurile din tabelul „Requirements Reconciliation” al planului: .env / aprobat / necunoscut / în așteptare /
refuzat / scos × chat, buton, inline, Mini App, link audio, sarcini din fundal.
"""

import asyncio
import datetime as dt
import time
from types import SimpleNamespace

import pytest
from aiogram.types import CallbackQuery, Chat, Message, User

import access_control
import runtime
from access_control import Result

ENV_USER, ADMIN, STRANGER = 2, 1, 777        # conftest: ALLOWED_USER_IDS=1,2 · ADMIN_USER_IDS=1


@pytest.fixture
def rdb(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "_db", None)
    db = runtime.init_db(tmp_path / "access.db")
    access_control.load()
    yield db
    db.close()
    monkeypatch.setattr(runtime, "_db", None)
    access_control._approved.clear()


class FakeBot:
    def __init__(self):
        self.sent: list[tuple[int, str, object]] = []

    async def send_message(self, chat_id, text, reply_markup=None, **_):
        self.sent.append((chat_id, text, reply_markup))


def _message(user_id: int, chat_type: str = "private") -> Message:
    return Message(message_id=1, date=dt.datetime.now(), chat=Chat(id=user_id, type=chat_type),
                   from_user=User(id=user_id, is_bot=False, first_name="Ana", username="ana_m"), text="salut")


@pytest.fixture
def answers(monkeypatch):
    """Message.answer / CallbackQuery.answer fără Telegram: textele ajung în listă."""
    got: list[str] = []

    async def msg_answer(self, text, **_):
        got.append(text)

    async def cb_answer(self, text=None, **_):
        got.append(text)

    monkeypatch.setattr(Message, "answer", msg_answer)
    monkeypatch.setattr(CallbackQuery, "answer", cb_answer)
    return got


def _run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- baza de date

def test_request_access_transitions(db):
    assert db.request_access(STRANGER, "Ana", "ana") is None
    assert db.access_state(STRANGER) == "pending"
    assert db.request_access(STRANGER, "Ana", "ana") == "pending"        # a doua oară: rămâne pending
    db.set_access(STRANGER, "rejected", ADMIN)
    assert db.request_access(STRANGER, "Ana", "ana") == "rejected"
    assert db.access_state(STRANGER) == "rejected"                        # refuzul nu se transformă în cerere
    db.set_access(STRANGER, "removed", ADMIN)
    assert db.request_access(STRANGER, "Ana", "ana") == "removed"
    assert db.access_state(STRANGER) == "pending"                         # după /remove poate cere din nou


def test_approved_ids_and_list(db):
    db.request_access(10, "A", None)
    db.request_access(11, "B", None)
    db.set_access(11, "approved", ADMIN)
    assert db.approved_ids() == {11}
    assert {r["user_id"]: r["access"] for r in db.access_list()} == {10: "pending", 11: "approved"}


# ---------------------------------------------------------------- decizia unică

def test_env_users_always_allowed_and_cannot_be_removed(rdb):
    assert access_control.is_allowed(ENV_USER)
    assert access_control.remove(ENV_USER, ADMIN) is Result.ENV_USER
    assert access_control.reject(ENV_USER, ADMIN) is Result.ENV_USER
    assert access_control.is_allowed(ENV_USER)
    assert access_control.remove(ADMIN, ADMIN) is Result.SELF


def test_approve_and_remove_take_effect_without_restart(rdb):
    rdb.request_access(STRANGER, "Ana", None)
    assert not access_control.is_allowed(STRANGER)
    assert access_control.approve(STRANGER, ADMIN) is Result.OK
    assert access_control.is_allowed(STRANGER)
    assert access_control.approve(STRANGER, ADMIN) is Result.ALREADY       # dublu click / al doilea admin
    assert access_control.reject(STRANGER, ADMIN) is Result.ALREADY        # deja decis
    assert access_control.remove(STRANGER, ADMIN) is Result.OK
    assert not access_control.is_allowed(STRANGER)
    assert access_control.remove(STRANGER, ADMIN) is Result.ALREADY


def test_approved_users_survive_restart(rdb):
    access_control.approve(STRANGER, ADMIN)
    access_control._approved.clear()          # „repornire”: memoria se golește
    access_control.load()
    assert access_control.is_allowed(STRANGER)


def test_none_user_is_never_allowed(rdb):
    assert not access_control.is_allowed(None)


# ---------------------------------------------------------------- chat: middleware

def _middleware(event, bot):
    from handlers.access import AccessMiddleware
    called = []

    async def handler(ev, data):
        called.append(data.get("lang"))

    user = event.from_user
    _run(AccessMiddleware()(handler, event, {"event_from_user": user, "bot": bot}))
    return called


def test_unknown_user_creates_one_request_and_admins_notified_once(rdb, answers):
    bot = FakeBot()
    assert _middleware(_message(STRANGER), bot) == []
    assert "cerere" in answers[-1] or "request" in answers[-1] or "запрос" in answers[-1]
    assert rdb.access_state(STRANGER) == "pending"
    admin_msgs = [s for s in bot.sent if s[0] == ADMIN]
    assert len(admin_msgs) == 1
    buttons = [b.callback_data for row in admin_msgs[0][2].inline_keyboard for b in row]
    assert buttons == [f"acc:ok:{STRANGER}", f"acc:no:{STRANGER}"]

    _middleware(_message(STRANGER), bot)                      # scrie din nou: fără spam la admin
    assert len([s for s in bot.sent if s[0] == ADMIN]) == 1
    assert str(STRANGER) in answers[-1]


def test_rejected_user_gets_only_id(rdb, answers):
    rdb.request_access(STRANGER, "Ana", None)
    access_control.reject(STRANGER, ADMIN)
    bot = FakeBot()
    _middleware(_message(STRANGER), bot)
    assert bot.sent == [] and rdb.access_state(STRANGER) == "rejected"
    assert str(STRANGER) in answers[-1]


def test_removed_user_can_request_again(rdb, answers):
    access_control.approve(STRANGER, ADMIN)
    access_control.remove(STRANGER, ADMIN)
    bot = FakeBot()
    _middleware(_message(STRANGER), bot)
    assert rdb.access_state(STRANGER) == "pending"
    assert len([s for s in bot.sent if s[0] == ADMIN]) == 1


def test_group_messages_from_strangers_are_ignored(rdb, answers):
    bot = FakeBot()
    _middleware(_message(STRANGER, chat_type="group"), bot)
    assert answers == [] and bot.sent == [] and rdb.access_state(STRANGER) is None


def test_approved_user_passes_middleware(rdb, answers):
    access_control.approve(STRANGER, ADMIN)
    rdb.set_lang(STRANGER, "ro")
    assert _middleware(_message(STRANGER), FakeBot()) == ["ro"]


def test_callback_from_stranger_creates_no_request(rdb, answers):
    cb = CallbackQuery(id="1", from_user=User(id=STRANGER, is_bot=False, first_name="Ana"),
                       chat_instance="x", data="acc:ok:777")
    bot = FakeBot()
    assert _middleware(cb, bot) == []
    assert bot.sent == [] and rdb.access_state(STRANGER) is None


# ---------------------------------------------------------------- acces deschis (OPEN_ACCESS, implicit)

@pytest.fixture
def open_access(monkeypatch):
    import config
    monkeypatch.setattr(config, "OPEN_ACCESS", True)


def test_open_access_new_user_gets_in_without_approval(rdb, answers, open_access):
    bot = FakeBot()
    _middleware(_message(STRANGER), bot)
    assert access_control.is_allowed(STRANGER) and rdb.access_state(STRANGER) == "approved"
    assert "/start" not in answers[-1] and ("limb" in answers[-1].lower() or "language" in answers[-1].lower())
    admin_msgs = [s for s in bot.sent if s[0] == ADMIN]
    assert len(admin_msgs) == 1 and admin_msgs[0][2] is None            # doar anunț, fără ✅/❌
    assert str(STRANGER) in admin_msgs[0][1] and "/remove" in admin_msgs[0][1]

    rdb.set_lang(STRANGER, "ro")
    assert _middleware(_message(STRANGER), bot) == ["ro"]                # trece direct la handler
    assert len([s for s in bot.sent if s[0] == ADMIN]) == 1              # fără alt anunț


def test_open_access_pending_request_is_let_in(rdb, answers, open_access):
    rdb.request_access(STRANGER, "Ana", None)                            # cerere rămasă din modul vechi
    _middleware(_message(STRANGER), FakeBot())
    assert access_control.is_allowed(STRANGER)


def test_open_access_keeps_admin_decisions(rdb, answers, open_access):
    rdb.request_access(STRANGER, "Ana", None)
    access_control.reject(STRANGER, ADMIN)
    bot = FakeBot()
    _middleware(_message(STRANGER), bot)
    assert not access_control.is_allowed(STRANGER) and bot.sent == []

    other = 778
    access_control.approve(other, ADMIN)
    access_control.remove(other, ADMIN)
    _middleware(_message(other), bot)
    assert not access_control.is_allowed(other) and rdb.access_state(other) == "pending"   # cerere ✅/❌ ca înainte


def test_open_access_ignores_groups_and_buttons(rdb, answers, open_access):
    bot = FakeBot()
    _middleware(_message(STRANGER, chat_type="group"), bot)
    cb = CallbackQuery(id="1", from_user=User(id=STRANGER, is_bot=False, first_name="Ana"),
                       chat_instance="x", data="x")
    _middleware(cb, bot)
    assert bot.sent == [] and rdb.access_state(STRANGER) is None


def test_open_access_invite_tells_inviter(rdb, answers, open_access):
    import invites
    row = invites.create(ENV_USER)
    msg = Message(message_id=1, date=dt.datetime.now(), chat=Chat(id=STRANGER, type="private"),
                  from_user=User(id=STRANGER, is_bot=False, first_name="Ana"), text=f"/start inv_{row['code']}")
    bot = FakeBot()
    _middleware(msg, bot)
    assert access_control.is_allowed(STRANGER)
    assert rdb.get_user(STRANGER)["invited_by"] == ENV_USER
    assert [s for s in bot.sent if s[0] == ENV_USER]                     # cel care a invitat află
    assert any(str(ENV_USER) in s[1] for s in bot.sent if s[0] == ADMIN)


def _start_msg(user_id: int, text: str) -> Message:
    return Message(message_id=1, date=dt.datetime.now(), chat=Chat(id=user_id, type="private"),
                   from_user=User(id=user_id, is_bot=False, first_name="Ana"), text=text)


def test_github_link_tells_admin_where_user_came_from(rdb, answers, open_access):
    bot = FakeBot()
    _middleware(_start_msg(STRANGER, "/start github"), bot)
    admin = [s[1] for s in bot.sent if s[0] == ADMIN]
    assert access_control.is_allowed(STRANGER) and len(admin) == 1 and "GitHub" in admin[0]

    _middleware(_start_msg(778, "/start"), bot)                         # fără sursă → fără mențiune
    assert "GitHub" not in [s[1] for s in bot.sent if s[0] == ADMIN][-1]


def test_github_link_in_request_mode(rdb, answers):
    bot = FakeBot()
    _middleware(_start_msg(STRANGER, "/start github"), bot)
    assert rdb.access_state(STRANGER) == "pending"
    assert "GitHub" in [s[1] for s in bot.sent if s[0] == ADMIN][0]


# ---------------------------------------------------------------- butoanele adminului

class FakeAdminMessage:
    html_text = "🙋 cerere"

    def __init__(self):
        self.edited: list[str] = []

    async def edit_text(self, text, **_):
        self.edited.append(text)


def _admin_callback(data: str, admin_id: int = ADMIN):
    got = []

    async def answer(text=None, **_):
        got.append(text)

    cb = SimpleNamespace(data=data, from_user=SimpleNamespace(id=admin_id, full_name="Admin"),
                         message=FakeAdminMessage(), answer=answer)
    return cb, got


def test_admin_filter_rejects_non_admin():
    from handlers.admin import IsAdmin
    assert _run(IsAdmin()(SimpleNamespace(from_user=SimpleNamespace(id=ENV_USER)))) is False
    assert _run(IsAdmin()(SimpleNamespace(from_user=SimpleNamespace(id=ADMIN)))) is True


def test_approve_button_grants_access_and_tells_user(rdb):
    from handlers.admin import cb_access
    rdb.request_access(STRANGER, "Ana", None)
    bot = FakeBot()
    cb, got = _admin_callback(f"acc:ok:{STRANGER}")
    _run(cb_access(cb, bot, "ro"))
    assert access_control.is_allowed(STRANGER)
    assert "Aprobat de Admin" in cb.message.edited[-1]
    assert [s[0] for s in bot.sent] == [STRANGER]             # utilizatorul află și primește alegerea limbii

    cb2, got2 = _admin_callback(f"acc:no:{STRANGER}")          # al doilea click, pe „Refuză”
    _run(cb_access(cb2, bot, "ro"))
    assert access_control.is_allowed(STRANGER) and cb2.message.edited == []
    assert "deja" in got2[-1]


def test_reject_button(rdb):
    from handlers.admin import cb_access
    rdb.request_access(STRANGER, "Ana", None)
    cb, _ = _admin_callback(f"acc:no:{STRANGER}")
    _run(cb_access(cb, FakeBot(), "ro"))
    assert rdb.access_state(STRANGER) == "rejected" and not access_control.is_allowed(STRANGER)


# ---------------------------------------------------------------- inline, Mini App, sarcini

def test_inline_denied_for_stranger_allowed_after_approval(rdb):
    from handlers.inline import on_inline
    calls = []

    class Q:
        def __init__(self, uid):
            self.from_user = SimpleNamespace(id=uid)
            self.offset, self.query = "", ""

        async def answer(self, results, **kw):
            calls.append((results, kw))

    _run(on_inline(Q(STRANGER)))
    assert calls[-1][0] == [] and calls[-1][1]["cache_time"] <= 5
    access_control.approve(STRANGER, ADMIN)
    _run(on_inline(Q(STRANGER)))
    assert calls[-1][1]["cache_time"] == 10                   # a trecut de verificare (răspunsul normal)


def _webapp_auth(uid, monkeypatch):
    import webapp
    from aiohttp.test_utils import make_mocked_request
    monkeypatch.setattr(webapp, "safe_parse_webapp_init_data",
                        lambda token, data: SimpleNamespace(user=SimpleNamespace(id=uid),
                                                            auth_date=dt.datetime.now()))
    app = webapp.MusicWebApp(None, None, None, None, None, None, None)
    request = make_mocked_request("GET", "/api/me", headers={"X-Init-Data": "x"})

    async def handler(req):
        return "ok"

    return asyncio.run(app.auth(request, handler))


def test_webapp_auth_follows_access(rdb, monkeypatch):
    assert _webapp_auth(STRANGER, monkeypatch).status == 403
    access_control.approve(STRANGER, ADMIN)
    assert _webapp_auth(STRANGER, monkeypatch) == "ok"
    access_control.remove(STRANGER, ADMIN)
    assert _webapp_auth(STRANGER, monkeypatch).status == 403
    assert _webapp_auth(ENV_USER, monkeypatch) == "ok"


def test_signed_audio_url_follows_access(rdb):
    import webapp
    from aiohttp import web
    from aiohttp.test_utils import make_mocked_request
    app = webapp.MusicWebApp(None, rdb, None, None, None, None, None)
    exp = int(time.time()) + 60
    sig = webapp._sign(5, STRANGER, exp)
    request = make_mocked_request("GET", f"/api/audio/5?u={STRANGER}&exp={exp}&sig={sig}",
                                  match_info={"id": "5"})
    with pytest.raises(web.HTTPForbidden):
        asyncio.run(app.audio(request))
    access_control.approve(STRANGER, ADMIN)
    with pytest.raises(web.HTTPNotFound):                     # trece de acces; piesa 5 nu există
        asyncio.run(app.audio(request))


def test_monthly_recap_includes_approved_excludes_removed(rdb, monkeypatch):
    import jobs
    for uid in (STRANGER, 888):
        rdb.set_lang(uid, "ro")
    access_control.approve(STRANGER, ADMIN)
    access_control.approve(888, ADMIN)
    access_control.remove(888, ADMIN)
    monkeypatch.setattr(rdb, "month_play_count", lambda uid, s, e: 1)
    monkeypatch.setattr(rdb, "month_top_songs", lambda *a: [])
    monkeypatch.setattr(rdb, "month_top_artists", lambda *a: [])
    real_sleep = asyncio.sleep
    monkeypatch.setattr(jobs.asyncio, "sleep", lambda s: real_sleep(0))
    bot = FakeBot()
    asyncio.run(jobs.send_monthly_recaps(bot, today=dt.date(2026, 12, 1)))
    assert {s[0] for s in bot.sent} == {STRANGER}


def test_admin_outside_allowed_list_is_allowed_and_permanent(rdb, monkeypatch):
    """Un admin din ADMIN_USER_IDS care nu e și în ALLOWED_USER_IDS trebuie să poată aproba cereri."""
    import config
    monkeypatch.setattr(config, "ADMIN_USER_IDS", {ADMIN, 99})
    assert access_control.is_allowed(99)
    assert access_control.remove(99, ADMIN) is Result.ENV_USER     # adminii nu pot fi scoși din Telegram
