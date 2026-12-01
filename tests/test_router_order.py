"""Ordinea handlerelor după împărțirea bot.py: trebuie să fie exact cea veche.

aiogram încearcă routerele în ordinea includerii și primul handler potrivit câștigă, deci o schimbare
de ordine poate face, de exemplu, ca un buton din meniu să fie tratat ca text de căutat.
"""

from aiogram import Dispatcher

import handlers

# Ordinea din vechiul bot.py (decoratorii suprapuși se înregistrează de jos în sus).
EXPECTED_MESSAGE = [
    "cmd_bug", "cmd_idea", "on_feedback",
    "cmd_language", "cmd_profile", "cmd_profile",
    "cmd_start_playlist", "cmd_start", "cmd_start", "cmd_start", "cmd_invite", "cmd_app",
    "cmd_users", "cmd_allow", "cmd_remove", "cmd_update", "cmd_announce",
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
