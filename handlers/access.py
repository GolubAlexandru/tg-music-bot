"""Acces privat + limbă: trec ID-urile din .env și cei aprobați din Telegram; utilizatorii noi aleg întâi limba.

Un necunoscut care scrie botului creează o cerere de acces: adminii primesc O SINGURĂ DATĂ mesajul
cu ✅ Aprobă / ❌ Refuză (vezi handlers/admin.py). Cât timp cererea așteaptă, îi spunem doar asta.
"""

import contextlib
import html
import logging
import re
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message, TelegramObject, User

import access_control
import config
from i18n import normalize_lang, t
from keyboards import access_keyboard, lang_keyboard
from runtime import db, user_lang

log = logging.getLogger("music_bot.access")


def _plain(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)


async def notify_admins(bot: Bot, user: User) -> None:
    """Cererea de acces → fiecărui admin, cu butoanele de decizie."""
    name = html.escape(user.full_name or str(user.id))
    username = f"@{html.escape(user.username)}" if user.username else ""
    for admin in config.ADMIN_USER_IDS:
        lang = user_lang(admin)
        with contextlib.suppress(TelegramAPIError):  # adminul n-a pornit încă botul
            await bot.send_message(admin, t(lang, "access_request", name=name, username=username, id=user.id),
                                   reply_markup=access_keyboard(user.id, lang))


async def handle_unknown(event: TelegramObject, user: User, bot: Bot | None) -> None:
    """Răspunsul pentru cineva care nu are (încă) acces."""
    lang = normalize_lang(user.language_code)
    if isinstance(event, CallbackQuery):
        # un buton vechi apăsat de cineva fără acces: nu creăm cereri din butoane
        await event.answer(_plain(t(lang, "your_id", id=user.id)), show_alert=True)
        return
    if not isinstance(event, Message):
        return
    if event.chat.type != "private":
        return  # în grupuri nu creăm cereri și nu răspundem
    previous = db.request_access(user.id, user.first_name, user.username)
    if previous in (None, access_control.REMOVED):
        log.info("Cerere de acces nouă de la %s", user.id)
        await event.answer(t(lang, "access_requested", id=user.id))
        if bot is not None:
            await notify_admins(bot, user)
    elif previous == access_control.PENDING:
        await event.answer(t(lang, "access_pending", id=user.id))
    else:  # refuzat: doar ID-ul, fără cerere nouă (adminul îl poate aproba cu /allow)
        await event.answer(t(lang, "your_id", id=user.id))


class AccessMiddleware(BaseMiddleware):
    """Doar cei permiși (access_control.is_allowed) trec; utilizatorii noi aleg întâi limba."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user: User | None = data.get("event_from_user")
        if user is None:
            return None

        if not access_control.is_allowed(user.id):
            await handle_unknown(event, user, data.get("bot"))
            return None

        row = db.touch_user(user.id, user.first_name, user.username)
        lang = row["lang"]
        if lang is None:
            choosing = isinstance(event, CallbackQuery) and (event.data or "").startswith("lang:")
            if not choosing:
                if isinstance(event, Message):
                    await event.answer(t(None, "choose_lang"), reply_markup=lang_keyboard())
                elif isinstance(event, CallbackQuery):
                    await event.answer()
                    await event.message.answer(t(None, "choose_lang"), reply_markup=lang_keyboard())
                return None

        data["lang"] = lang
        return await handler(event, data)
