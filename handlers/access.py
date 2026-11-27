"""Acces privat + limbă: doar ID-urile din ALLOWED_USER_IDS trec; utilizatorii noi aleg întâi limba."""

import re
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, User

import config
from i18n import normalize_lang, t
from keyboards import lang_keyboard
from runtime import db


class AccessMiddleware(BaseMiddleware):
    """Doar ID-urile din ALLOWED_USER_IDS trec; utilizatorii noi aleg întâi limba."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user: User | None = data.get("event_from_user")
        if user is None:
            return None

        if user.id not in config.ALLOWED_USER_IDS:
            text = t(normalize_lang(user.language_code), "your_id", id=user.id)
            if isinstance(event, Message):
                await event.answer(text)
            elif isinstance(event, CallbackQuery):
                await event.answer(re.sub(r"<[^>]+>", "", text), show_alert=True)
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
