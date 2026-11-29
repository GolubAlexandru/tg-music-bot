"""Invitații: codurile, folosirea lor (cerere „invitat de X” — adminul tot decide) și API-ul din aplicație."""

import asyncio
import datetime as dt
import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from aiogram.types import Chat, Message, User

import access_control
import invites
import runtime

ADMIN, MEMBER, FRIEND = 1, 2, 777            # conftest: ALLOWED_USER_IDS=1,2 · ADMIN_USER_IDS=1


@pytest.fixture
def rdb(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "_db", None)
    db = runtime.init_db(tmp_path / "invites.db")
    access_control.load()
    yield db
    db.close()
    monkeypatch.setattr(runtime, "_db", None)
    access_control._approved.clear()


class FakeBot:
    def __init__(self):
        self.sent: list[tuple[int, str]] = []

    async def send_message(self, chat_id, text, reply_markup=None, **_):
        self.sent.append((chat_id, text))

    async def me(self):
        return SimpleNamespace(username="musicbot")


@pytest.fixture
def answers(monkeypatch):
    got: list[str] = []

    async def msg_answer(self, text, **_):
        got.append(text)

    monkeypatch.setattr(Message, "answer", msg_answer)
    return got


def _start(user_id: int, text: str) -> Message:
    return Message(message_id=1, date=dt.datetime.now(), chat=Chat(id=user_id, type="private"),
                   from_user=User(id=user_id, is_bot=False, first_name="Prieten"), text=text)


def _middleware(message: Message, bot) -> list:
    from handlers.access import AccessMiddleware
    called = []

    async def handler(ev, data):
        called.append(True)

    asyncio.run(AccessMiddleware()(handler, message, {"event_from_user": message.from_user, "bot": bot}))
    return called


def _expire(db, code):
    with db._connect() as conn:
        conn.execute("UPDATE invites SET expires_at = datetime('now', '-1 hour') WHERE code = ?", (code,))


# ---------------------------------------------------------------- codurile

def test_code_format_and_link(rdb):
    row = invites.create(MEMBER)
    assert invites.code_from_start(f"inv_{row['code']}") == row["code"]
    assert invites.code_from_start("pl_12") is None and invites.code_from_start(None) is None
    assert invites.link("musicbot", row["code"]) == f"https://t.me/musicbot?start=inv_{row['code']}"


def test_limit_five_active_admin_unlimited(rdb):
    codes = [invites.create(MEMBER)["code"] for _ in range(invites.MAX_ACTIVE)]
    with pytest.raises(invites.LimitReached):
        invites.create(MEMBER)
    invites.revoke(codes[0], MEMBER)                      # o invitație anulată eliberează un loc
    invites.create(MEMBER)
    for _ in range(invites.MAX_ACTIVE + 2):
        invites.create(ADMIN)


def test_only_allowed_users_can_invite(rdb):
    with pytest.raises(PermissionError):
        invites.create(FRIEND)


def test_claim_states(rdb):
    used, expired, revoked = (invites.create(MEMBER)["code"] for _ in range(3))
    assert invites.claim(used, FRIEND) == MEMBER
    assert invites.claim(used, 888) is None                # o singură folosință
    _expire(rdb, expired)
    assert invites.claim(expired, FRIEND) is None
    invites.revoke(revoked, MEMBER)
    assert invites.claim(revoked, FRIEND) is None
    assert invites.claim("necunoscut", FRIEND) is None


def test_inviter_who_lost_access_invalidates_code(rdb):
    access_control.approve(555, ADMIN)
    code = invites.create(555)["code"]
    access_control.remove(555, ADMIN)
    assert invites.claim(code, FRIEND) is None


def test_concurrent_claims_only_one_wins(rdb):
    code = invites.create(MEMBER)["code"]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda uid: rdb.claim_invite(code, uid), range(1000, 1008)))
    assert results.count(True) == 1


def test_revoke_only_own_code(rdb):
    code = invites.create(MEMBER)["code"]
    assert invites.revoke(code, ADMIN) is False
    assert invites.revoke(code, MEMBER) is True


# ---------------------------------------------------------------- linkul deschis de prieten

def test_invite_creates_pending_request_and_admin_decides(rdb, answers):
    code = invites.create(MEMBER)["code"]
    bot = FakeBot()
    assert _middleware(_start(FRIEND, f"/start inv_{code}"), bot) == []
    assert rdb.access_state(FRIEND) == "pending" and not access_control.is_allowed(FRIEND)   # NU dă acces singur
    assert rdb.get_user(FRIEND)["invited_by"] == MEMBER
    admin_msgs = [txt for chat, txt in bot.sent if chat == ADMIN]
    assert len(admin_msgs) == 1 and str(MEMBER) in admin_msgs[0]           # „Invitat de …”
    assert any(chat == MEMBER for chat, _ in bot.sent)                     # cel care a invitat află
    assert "777" in answers[-1]

    _middleware(_start(FRIEND, "salut"), bot)                              # scrie din nou: fără spam
    assert len([1 for chat, _ in bot.sent if chat == ADMIN]) == 1


def test_admin_approval_tells_inviter(rdb, answers):
    from handlers.admin import cb_access
    code = invites.create(MEMBER)["code"]
    bot = FakeBot()
    _middleware(_start(FRIEND, f"/start inv_{code}"), bot)
    bot.sent.clear()

    async def answer(text=None, **_):
        return None

    class Msg:
        html_text = "cerere"

        async def edit_text(self, *_, **__):
            return None

    cb = SimpleNamespace(data=f"acc:ok:{FRIEND}", from_user=SimpleNamespace(id=ADMIN, full_name="Admin"),
                         message=Msg(), answer=answer)
    asyncio.run(cb_access(cb, bot, "ro"))
    assert access_control.is_allowed(FRIEND)
    assert {chat for chat, _ in bot.sent} == {FRIEND, MEMBER}


def test_invalid_code_falls_back_to_normal_request(rdb, answers):
    bot = FakeBot()
    _middleware(_start(FRIEND, "/start inv_nuexista123"), bot)
    assert any("nu mai e valabil" in a or "no longer valid" in a or "больше не" in a for a in answers)
    assert rdb.access_state(FRIEND) == "pending" and rdb.get_user(FRIEND)["invited_by"] is None


def test_rejected_user_cannot_return_with_invite(rdb, answers):
    rdb.request_access(FRIEND, "Prieten", None)
    access_control.reject(FRIEND, ADMIN)
    code = invites.create(MEMBER)["code"]
    bot = FakeBot()
    _middleware(_start(FRIEND, f"/start inv_{code}"), bot)
    assert rdb.access_state(FRIEND) == "rejected" and bot.sent == []
    assert rdb.get_invite(code)["used_by"] is None                         # codul nu s-a consumat


def test_allowed_user_does_not_consume_code(rdb, answers):
    code = invites.create(ADMIN)["code"]
    rdb.set_lang(MEMBER, "ro")
    assert _middleware(_start(MEMBER, f"/start inv_{code}"), FakeBot()) == [True]   # trece la /start obișnuit
    assert rdb.get_invite(code)["used_by"] is None


# ---------------------------------------------------------------- API-ul din aplicație

def _app(rdb):
    import webapp
    return webapp.MusicWebApp(FakeBot(), rdb, None, None, None, None, None)


def _req(uid, body=None):
    class Req:
        def __getitem__(self, k):
            return {"user_id": uid}[k]

        async def json(self):
            return body or {}

    return Req()


def test_api_create_list_revoke(rdb):
    app = _app(rdb)
    created = json.loads(asyncio.run(app.invites_create(_req(MEMBER))).body)
    assert created["link"].startswith("https://t.me/musicbot?start=inv_") and created["days"] == 7
    listed = json.loads(asyncio.run(app.invites_list(_req(MEMBER))).body)
    assert listed["active"] == 1 and listed["limit"] == 5 and listed["invites"][0]["status"] == "active"
    assert json.loads(asyncio.run(app.invites_list(_req(ADMIN))).body)["limit"] is None

    other = asyncio.run(app.invites_revoke(_req(ADMIN, {"code": created["code"]})))
    assert other.status == 404                                              # nu poți anula codul altcuiva
    ok = asyncio.run(app.invites_revoke(_req(MEMBER, {"code": created["code"]})))
    assert ok.status == 200
    listed = json.loads(asyncio.run(app.invites_list(_req(MEMBER))).body)
    assert listed["invites"][0]["status"] == "revoked" and listed["active"] == 0


def test_api_limit_returns_429(rdb):
    app = _app(rdb)
    for _ in range(invites.MAX_ACTIVE):
        asyncio.run(app.invites_create(_req(MEMBER)))
    resp = asyncio.run(app.invites_create(_req(MEMBER)))
    assert resp.status == 429 and json.loads(resp.body)["error"] == "invite_limit"


def test_api_list_shows_who_used_it(rdb, answers):
    code = invites.create(MEMBER)["code"]
    _middleware(_start(FRIEND, f"/start inv_{code}"), FakeBot())
    item = json.loads(asyncio.run(_app(rdb).invites_list(_req(MEMBER))).body)["invites"][0]
    assert item["status"] == "used" and item["used_name"] == "Prieten" and item["used_access"] == "pending"


def test_users_command_shows_who_invited(rdb, answers):
    from handlers.admin import cmd_users
    code = invites.create(MEMBER)["code"]
    _middleware(_start(FRIEND, f"/start inv_{code}"), FakeBot())
    sent = []

    class Msg:
        async def answer(self, text, **_):
            sent.append(text)

    asyncio.run(cmd_users(Msg(), "ro"))
    pending_part = sent[0].split("În așteptare")[1]
    assert str(FRIEND) in pending_part and str(MEMBER) in pending_part    # „invitat de 2”
