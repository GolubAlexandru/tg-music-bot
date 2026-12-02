"""🐞 Bug-uri / 💡 propuneri (mesajele ajung la admini) și anunțul către toți (/anunt)."""

import asyncio
import datetime as dt
from types import SimpleNamespace

import pytest
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.methods import SendMessage
from aiogram.types import Chat, Message, PhotoSize, User

import access_control
import runtime
from handlers import feedback as fb_handlers
from services import announce, feedback

ADMIN, MEMBER, OUTSIDER = 1, 2, 777            # conftest: ALLOWED_USER_IDS=1,2 · ADMIN_USER_IDS=1


@pytest.fixture
def rdb(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "_db", None)
    db = runtime.init_db(tmp_path / "fb.db")
    access_control.load()
    feedback.reset()
    db.touch_user(ADMIN, "Admin", None)
    db.set_lang(ADMIN, "ro")                    # antetul ajunge la admin în limba lui
    yield db
    feedback.reset()
    db.close()
    monkeypatch.setattr(runtime, "_db", None)
    access_control._approved.clear()


class FakeBot:
    def __init__(self, fail_for=(), retry_for=()):
        self.sent: list[tuple[int, str]] = []
        self.copied: list[tuple[int, int, int]] = []
        self.fail_for, self.retry_for = set(fail_for), set(retry_for)

    async def send_message(self, chat_id, text, **_):
        if chat_id in self.retry_for:
            self.retry_for.discard(chat_id)
            raise TelegramRetryAfter(method=SendMessage(chat_id=chat_id, text=text), message="flood", retry_after=0)
        if chat_id in self.fail_for:
            raise TelegramForbiddenError(method=SendMessage(chat_id=chat_id, text=text), message="blocked")
        self.sent.append((chat_id, text))

    async def copy_message(self, chat_id, from_chat_id, message_id, **_):
        self.copied.append((chat_id, from_chat_id, message_id))

    async def me(self):
        return SimpleNamespace(username="musicbot")


@pytest.fixture
def answers(monkeypatch):
    got: list[str] = []

    async def msg_answer(self, text, **_):
        got.append(text)

    monkeypatch.setattr(Message, "answer", msg_answer)
    return got


def _msg(user_id, mid=1, text=None, photo=False) -> Message:
    extra = {"photo": [PhotoSize(file_id="p", file_unique_id="u", width=10, height=10)]} if photo else {"text": text}
    return Message(message_id=mid, date=dt.datetime.now(), chat=Chat(id=user_id, type="private"),
                   from_user=User(id=user_id, is_bot=False, first_name="Ana", username="ana"), **extra)


def _filter(message) -> bool:
    return asyncio.run(fb_handlers.InFeedback()(message))


# ---------------------------------------------------------------- feedback

def test_bug_report_messages_reach_admin_with_header(rdb, answers):
    bot = FakeBot()
    feedback.start(MEMBER, "bug")
    for i, m in enumerate([_msg(MEMBER, 10, "nu cântă după ce ies"), _msg(MEMBER, 11, photo=True)]):
        assert _filter(m) is True
        asyncio.run(fb_handlers.on_feedback(m, bot, "ro"))
    assert bot.copied == [(ADMIN, MEMBER, 10), (ADMIN, MEMBER, 11)]
    heads = [txt for chat, txt in bot.sent if chat == ADMIN]
    assert "Bug" in heads[0] and "Ana (@ana)" in heads[0] and str(MEMBER) in heads[0] and "mesajul 1" in heads[0]
    assert "mesajul 2" in heads[1]
    assert len(answers) == 1                       # „✓ Primit” o singură dată pentru mesaje venite repede


def test_idea_is_marked_as_suggestion(rdb, answers):
    bot = FakeBot()
    feedback.start(MEMBER, "idea")
    asyncio.run(fb_handlers.on_feedback(_msg(MEMBER, 5, "adăugați versuri traduse"), bot, "ro"))
    assert "Propunere" in bot.sent[0][1]


def test_commands_and_menu_buttons_leave_the_report(rdb):
    feedback.start(MEMBER, "bug")
    assert _filter(_msg(MEMBER, text="/start")) is False
    assert feedback.active(MEMBER) is None
    feedback.start(MEMBER, "bug")
    from i18n import t
    assert _filter(_msg(MEMBER, text=t("ro", "btn_history"))) is False
    assert feedback.active(MEMBER) is None


def test_without_report_messages_go_to_the_bot_as_usual(rdb):
    assert _filter(_msg(MEMBER, text="Nightcall")) is False


def test_report_expires_after_idle_time(rdb, monkeypatch):
    feedback.start(MEMBER, "bug")
    feedback._sessions[MEMBER]["last"] -= feedback.IDLE_TIMEOUT + 1
    assert _filter(_msg(MEMBER, text="ceva")) is False


def _cb(user_id, data):
    async def answer(*_, **__):
        pass
    return SimpleNamespace(data=data, from_user=SimpleNamespace(id=user_id), answer=answer)


def test_done_thanks_and_empty_or_cancel_says_cancelled(rdb, answers):
    bot = FakeBot()
    asyncio.run(fb_handlers.cb_feedback(_cb(MEMBER, "fb:bug"), bot, "ro"))
    assert feedback.active(MEMBER)["kind"] == "bug" and "Raportează un bug" in bot.sent[-1][1]
    asyncio.run(fb_handlers.cb_feedback(_cb(MEMBER, "fb:done"), bot, "ro"))
    assert bot.sent[-1][1] == "Anulat."            # n-a trimis nimic
    asyncio.run(fb_handlers.cb_feedback(_cb(MEMBER, "fb:idea"), bot, "ro"))
    asyncio.run(fb_handlers.on_feedback(_msg(MEMBER, 3, "idee"), bot, "ro"))
    asyncio.run(fb_handlers.cb_feedback(_cb(MEMBER, "fb:done"), bot, "ro"))
    assert "Mulțumim pentru idee" in bot.sent[-1][1] and feedback.active(MEMBER) is None


# ---------------------------------------------------------------- anunțul

def test_announcement_goes_to_allowed_users_with_language(rdb):
    for uid, lang in ((MEMBER, "ru"), (OUTSIDER, "en")):
        rdb.touch_user(uid, "X", None)
        rdb.set_lang(uid, lang)
    rdb.touch_user(3, "fără limbă", None)
    assert sorted(announce.recipients()) == [(ADMIN, "ro"), (MEMBER, "ru")]
    monkey = FakeBot(fail_for={MEMBER})
    announce.PAUSE = 0
    ok, fail = asyncio.run(announce.send_all(monkey))
    assert (ok, fail) == (1, 1)
    assert monkey.sent[0][0] == ADMIN and "Rezonance s-a actualizat" in monkey.sent[0][1]
    assert "⌨️" in monkey.sent[1][1]                    # butoanele de jos, cu mesajul lor


def test_announcement_retries_after_flood_wait(rdb):
    rdb.touch_user(MEMBER, "X", None)
    rdb.set_lang(MEMBER, "en")
    bot = FakeBot(retry_for={MEMBER})
    announce.PAUSE = 0
    assert asyncio.run(announce.send_all(bot)) == (2, 0)
    assert any(c == MEMBER and "Rezonance has been updated" in txt for c, txt in bot.sent)


def test_announce_texts_complete_in_every_language():
    from i18n import LANGS, TEXTS
    for key in ("announce_text", "fb_bug_start", "fb_idea_start", "btn_bug", "btn_idea", "announce_confirm"):
        assert set(TEXTS[key]) == set(LANGS), key
    for lang in LANGS:
        txt = TEXTS["announce_text"][lang]
        assert "iPhone" in txt and "Android" in txt and "/bug" in txt
        assert "bot.silvrx.site" in txt and "⌨️" in txt and "🔄" in txt


def test_announcement_android_steps_only_in_player():
    from i18n import LANGS, TEXTS
    for lang in LANGS:
        # rândul cu pașii pentru ecranul principal (fraza despre unde se deschide playerul poate pomeni Chrome)
        android = [ln for ln in TEXTS["announce_text"][lang].split("\n") if ln.startswith("• <b>Android")]
        assert len(android) == 1 and "Chrome" not in android[0] and "📲" in android[0]
