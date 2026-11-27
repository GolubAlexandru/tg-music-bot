"""Butonul „Oprește” de pe mesajul de progres al unui import."""

import contextlib

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery

from i18n import t
from runtime import active_imports

router = Router(name="imports")


@router.callback_query(F.data.startswith("impstop:"))
async def cb_import_stop(callback: CallbackQuery, lang: str) -> None:
    """Butonul „Oprește” de pe mesajul de progres al importului."""
    try:
        entry = active_imports.get(int(callback.data.split(":", 1)[1]))
    except ValueError:
        entry = None
    if not entry or entry[0] != callback.from_user.id:
        await callback.answer(t(lang, "import_not_running"), show_alert=True)
        return
    entry[1].set()
    await callback.answer(t(lang, "import_stopping"))
    with contextlib.suppress(TelegramAPIError):
        await callback.message.edit_text(callback.message.html_text + "\n\n" + t(lang, "import_stopping"))
