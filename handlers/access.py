"""Acces + limbă: trec ID-urile din .env și cei aprobați din Telegram; utilizatorii noi aleg întâi limba.

Acces deschis (config.OPEN_ACCESS, implicit): cine scrie botului în privat primește acces pe loc, iar
adminii sunt doar anunțați (îl pot scoate cu /remove). Cei refuzați / scoși de admin rămân pe modul vechi.

Modul vechi (OPEN_ACCESS=0): un necunoscut creează o cerere de acces; adminii primesc O SINGURĂ DATĂ
mesajul cu ✅ Aprobă / ❌ Refuză (vezi handlers/admin.py). Cât timp cererea așteaptă, îi spunem doar asta.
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
import invites
from i18n import normalize_lang, t
from keyboards import access_keyboard, lang_keyboard
from runtime import db, user_lang

log = logging.getLogger("music_bot.access")


def _plain(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)


def display_name(user_id: int) -> str:
    """Numele cuiva din bază (pentru mesaje): prenume, @username sau ID-ul."""
    row = db.get_user(user_id)
    if row and row["first_name"]:
        return html.escape(row["first_name"])
    if row and row["username"]:
        return "@" + html.escape(row["username"])
    return str(user_id)


async def notify_admins(bot: Bot, user: User, inviter_id: int | None = None, source: str | None = None) -> None:
    """Cererea de acces → fiecărui admin, cu butoanele de decizie (și cine a invitat, dacă e cazul)."""
    name = html.escape(user.full_name or str(user.id))
    username = f"@{html.escape(user.username)}" if user.username else ""
    for admin in config.ADMIN_USER_IDS:
        lang = user_lang(admin)
        text = t(lang, "access_request", name=name, username=username, id=user.id)
        if source:
            text += "\n" + t(lang, SOURCES[source])
        if inviter_id is not None:
            text += "\n" + t(lang, "access_invited_by",
                             inviter=f"{display_name(inviter_id)} (<code>{inviter_id}</code>)")
        with contextlib.suppress(TelegramAPIError):  # adminul n-a pornit încă botul
            await bot.send_message(admin, text, reply_markup=access_keyboard(user.id, lang))


def _start_args(message: Message) -> str | None:
    text = (message.text or "").strip()
    if not text.startswith("/start"):
        return None
    parts = text.split(maxsplit=1)
    return parts[1] if len(parts) == 2 and parts[0].split("@")[0] == "/start" else None


# Linkuri publice cu sursă: t.me/<bot>?start=<sursă> → adminul vede de unde a venit omul.
SOURCES = {"github": "access_via_github"}


def start_source(message: Message) -> str | None:
    args = (_start_args(message) or "").strip().lower()
    return args if args in SOURCES else None


async def notify_admins_joined(bot: Bot, user: User, inviter_id: int | None = None,
                               source: str | None = None) -> None:
    """Acces deschis: adminii află de utilizatorul nou (fără butoane — accesul e deja dat)."""
    name = html.escape(user.full_name or str(user.id))
    username = f"@{html.escape(user.username)}" if user.username else ""
    for admin in config.ADMIN_USER_IDS:
        lang = user_lang(admin)
        text = t(lang, "access_joined", name=name, username=username, id=user.id)
        if source:
            text += "\n" + t(lang, SOURCES[source])
        if inviter_id is not None:
            text += "\n" + t(lang, "access_invited_by",
                             inviter=f"{display_name(inviter_id)} (<code>{inviter_id}</code>)")
        with contextlib.suppress(TelegramAPIError):
            await bot.send_message(admin, text)


async def try_open_join(event: TelegramObject, user: User, bot: Bot | None) -> bool:
    """Acces deschis: un mesaj privat de la cineva nou îi dă acces pe loc. True = poate trece mai departe."""
    if not config.OPEN_ACCESS or not isinstance(event, Message) or event.chat.type != "private":
        return False
    if not access_control.auto_approve(user.id):
        return False                         # refuzat / scos de admin → răspunsul obișnuit (handle_unknown)
    inviter_id = None
    code = invites.code_from_start(_start_args(event))
    if code:
        inviter_id = invites.claim(code, user.id)
        if inviter_id is not None:
            db.set_invited_by(user.id, inviter_id)
    source = start_source(event)
    log.info("Utilizator nou cu acces deschis: %s%s%s", user.id,
             f" (invitat de {inviter_id})" if inviter_id else "", f" (sursa: {source})" if source else "")
    if bot is not None:
        if inviter_id is not None:
            with contextlib.suppress(TelegramAPIError):
                await bot.send_message(inviter_id, t(user_lang(inviter_id), "invite_approved",
                                                     name=html.escape(user.full_name or str(user.id))))
        await notify_admins_joined(bot, user, inviter_id, source)
    return True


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

    # Link de invitație: nu dă acces, doar marchează cererea „invitat de X” (adminul tot decide).
    inviter_id = None
    code = invites.code_from_start(_start_args(event))
    if code:
        if db.access_state(user.id) == access_control.REJECTED:
            # decizia adminului rămâne; codul nu se consumă
            log.info("Invitație ignorată: %s a fost refuzat", user.id)
            await event.answer(t(lang, "your_id", id=user.id))
            return
        inviter_id = invites.claim(code, user.id)
        if inviter_id is None:
            await event.answer(t(lang, "invite_invalid"))

    previous = db.request_access(user.id, user.first_name, user.username)
    if inviter_id is not None:
        db.set_invited_by(user.id, inviter_id)
        if bot is not None:
            with contextlib.suppress(TelegramAPIError):
                await bot.send_message(inviter_id, t(user_lang(inviter_id), "invite_used",
                                                     name=html.escape(user.full_name or str(user.id))))
    if previous in (None, access_control.REMOVED):
        log.info("Cerere de acces nouă de la %s%s", user.id, f" (invitat de {inviter_id})" if inviter_id else "")
        if inviter_id is not None:
            await event.answer(t(lang, "invite_requested", inviter=display_name(inviter_id), id=user.id))
        else:
            await event.answer(t(lang, "access_requested", id=user.id))
        if bot is not None:
            await notify_admins(bot, user, inviter_id, start_source(event))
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
            if not await try_open_join(event, user, data.get("bot")):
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
