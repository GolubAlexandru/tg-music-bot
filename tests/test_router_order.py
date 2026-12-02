"""Ordinea handlerelor după împărțirea bot.py: trebuie să fie exact cea veche.

aiogram încearcă routerele în ordinea includerii și primul handler potrivit câștigă, deci o schimbare
de ordine poate face, de exemplu, ca un buton din meniu să fie tratat ca text de căutat.
"""

from aiogram import Dispatcher

import handlers

# Ordinea din vechiul bot.py (decoratorii suprapuși se înregistrează de jos în sus).
EXPECTED_MESSAGE = [
    # fiecare comandă are și butonul ei din meniul de jos (al doilea handler, același nume)
    "cmd_bug", "cmd_bug", "cmd_idea", "cmd_idea", "on_feedback",
    "cmd_language", "cmd_language", "cmd_profile", "cmd_profile",
    "cmd_start_playlist", "cmd_start", "cmd_start", "cmd_start", "cmd_invite", "cmd_invite", "cmd_app", "cmd_app",
    "cmd_users", "cmd_users", "cmd_allow", "cmd_remove", "cmd_update", "btn_update", "cmd_announce", "cmd_announce",
    "btn_search", "cmd_history", "cmd_history", "cmd_search", "cmd_random", "cmd_random",
    "on_text", "on_audio_file", "on_recognize", "on_other",
]
EXPECTED_CALLBACK = ["cb_feedback", "cb_lang", "cb_bgq_stop", "cb_access", "cb_announce", "cb_update", "cb_import_stop", "cb_youtube", "cb_play"]
EXPECTED_INLINE = ["on_inline"]


def _flatten(router, observer: str) -> list[str]:
    names = [h.callback.__name__ for h in getattr(router, observer).handlers]
    for sub in router.sub_routers:
        names += _flatten(sub, observer)
    return names


def test_handler_order_matches_original_bot():
    dp = Dispatcher()
    handlers.setup(dp)
    try:
        assert _flatten(dp, "message") == EXPECTED_MESSAGE
        assert _flatten(dp, "callback_query") == EXPECTED_CALLBACK
        assert _flatten(dp, "inline_query") == EXPECTED_INLINE
        assert len(dp.message.outer_middleware) == 1
        assert len(dp.callback_query.outer_middleware) == 1
    finally:
        for router in handlers.ROUTERS:   # routerele pot fi atașate o singură dată
            router._parent_router = None


def test_bot_module_imports_without_opening_db(monkeypatch):
    import runtime
    monkeypatch.setattr(runtime, "_db", None)
    import bot  # noqa: F401  — importul nu trebuie să deschidă baza (abia main() o face)
    assert runtime._db is None


def test_bottom_buttons_replace_the_keyboard():
    """Feedback: butoanele de jos în locul tastaturii (ca înainte), în ordinea din captura de ecran."""
    from aiogram.types import ReplyKeyboardMarkup
    from i18n import COMMAND_KEYS, LANGS, t
    from keyboards import main_menu
    rows = [["btn_history", "btn_random"], ["btn_search", "btn_profile", "btn_help"],
            ["btn_app", "btn_lang", "btn_invite"], ["btn_bug", "btn_idea"]]
    for lang in LANGS:
        kb = main_menu(lang)
        assert isinstance(kb, ReplyKeyboardMarkup) and kb.is_persistent and kb.resize_keyboard
        assert [[b.text for b in r] for r in kb.keyboard] == [[t(lang, k) for k in r] for r in rows]
        admin = main_menu(lang, admin=True)
        assert [b.text for b in admin.keyboard[-1]] == [t(lang, k) for k in ("btn_users", "btn_update", "btn_announce")]
    # „Menu” (lista comenzilor) rămâne și el
    assert COMMAND_KEYS[0] == "cmd_app"


def test_help_points_to_the_menu_button():
    from i18n import LANGS, TEXTS
    for lang in LANGS:
        txt = TEXTS["help"][lang]
        assert "{btn_history}" not in txt and "Menu" in txt or "Меню" in txt, lang


def test_language_buttons_do_not_get_cut():
    from i18n import LANGS
    from keyboards import lang_keyboard
    labels = [b.text for row in lang_keyboard("ru").inline_keyboard for b in row]
    assert labels == ["🇷🇴 Română", "🇬🇧 English", "✅ Русский"]


def test_menu_button_is_the_native_commands_menu():
    import asyncio
    from aiogram.types import MenuButtonCommands
    from handlers.profile import set_menu_button
    got = []

    class Bot:
        async def set_chat_menu_button(self, chat_id=None, menu_button=None):
            got.append((chat_id, menu_button))

    asyncio.run(set_menu_button(Bot(), 5, "ru"))
    assert got == [(5, MenuButtonCommands())]
