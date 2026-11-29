"""/profil: mesajul de profil se construiește în fiecare limbă (regresie: TypeError la t(..., lang=...))."""

import asyncio
import datetime as dt

import pytest
from aiogram.types import Chat, Message, User

import runtime
from i18n import LANGS


@pytest.fixture
def rdb(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "_db", None)
    db = runtime.init_db(tmp_path / "profile.db")
    yield db
    db.close()
    monkeypatch.setattr(runtime, "_db", None)


@pytest.mark.parametrize("lang", list(LANGS))
def test_send_profile_renders_in_every_language(rdb, monkeypatch, lang):
    from handlers.profile import send_profile
    sent = []

    async def answer(self, text, **_):
        sent.append(text)

    monkeypatch.setattr(Message, "answer", answer)
    user = User(id=2, is_bot=False, first_name="Ana", username="ana_m")
    rdb.touch_user(2, "Ana", "ana_m")
    rdb.set_lang(2, lang)
    msg = Message(message_id=1, date=dt.datetime.now(), chat=Chat(id=2, type="private"), from_user=user, text="/profil")

    asyncio.run(send_profile(msg, user, lang))

    assert len(sent) == 1
    assert "Ana" in sent[0] and "<code>2</code>" in sent[0] and LANGS[lang] in sent[0]
