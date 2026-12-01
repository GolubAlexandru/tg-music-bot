"""Meniul de jos se actualizează singur la fiecare utilizator (un mesaj silențios, o singură dată per versiune)."""

import asyncio

import pytest
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage

import access_control
import keyboards
import runtime
from services import menu_sync

ADMIN, MEMBER, OUTSIDER = 1, 2, 777            # conftest: ALLOWED_USER_IDS=1,2 · ADMIN_USER_IDS=1


@pytest.fixture
def rdb(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "_db", None)
    db = runtime.init_db(tmp_path / "menu.db")
    access_control.load()
    monkeypatch.setattr(menu_sync, "PAUSE", 0)
    for uid, lang in ((ADMIN, "ro"), (MEMBER, "ru"), (OUTSIDER, "en")):
        db.touch_user(uid, "X", None)
        db.set_lang(uid, lang)
    yield db
    db.close()
    monkeypatch.setattr(runtime, "_db", None)


class FakeBot:
    def __init__(self, blocked=()):
        self.sent = []
        self.blocked = set(blocked)

    async def send_message(self, chat_id, text, reply_markup=None, disable_notification=None, **_):
        if chat_id in self.blocked:
            raise TelegramForbiddenError(method=SendMessage(chat_id=chat_id, text=text), message="blocked")
        self.sent.append((chat_id, text, reply_markup, disable_notification))


def test_every_allowed_user_gets_the_new_menu_once_and_silently(rdb):
    bot = FakeBot()
    assert asyncio.run(menu_sync.sync_all(bot)) == 2
    assert sorted(c for c, *_ in bot.sent) == [ADMIN, MEMBER]          # nu și celor fără acces
    for chat, text, markup, silent in bot.sent:
        assert silent is True
        labels = [b.text for row in markup.keyboard for b in row]
        assert labels == [b.text for row in keyboards.main_menu(
            "ro" if chat == ADMIN else "ru", admin=chat == ADMIN).keyboard for b in row]
    bot.sent.clear()
    assert asyncio.run(menu_sync.sync_all(bot)) == 0                   # a doua pornire: nimic
    assert bot.sent == []


def test_changing_the_menu_updates_everyone_again(rdb, monkeypatch):
    asyncio.run(menu_sync.sync_all(FakeBot()))
    monkeypatch.setattr(keyboards, "MENU_ROWS", keyboards.MENU_ROWS + [["btn_lang"]])
    bot = FakeBot()
    assert asyncio.run(menu_sync.sync_all(bot)) == 2


def test_blocked_user_is_not_retried_forever(rdb):
    assert asyncio.run(menu_sync.sync_all(FakeBot(blocked={MEMBER}))) == 1
    bot = FakeBot()
    assert asyncio.run(menu_sync.sync_all(bot)) == 0


def test_help_counts_as_having_the_new_menu(rdb):
    menu_sync.mark(MEMBER)
    bot = FakeBot()
    asyncio.run(menu_sync.sync_all(bot))
    assert [c for c, *_ in bot.sent] == [ADMIN]
