"""Mesaj text: link → descărcare / import; text simplu → căutare; comandă necunoscută → meniu."""

import access_control
from aiogram import F, Router
from aiogram.types import Message

from handlers.library import do_search
from i18n import t
from keyboards import main_menu
from links import find_url
from services.dispatch import handle_link

router = Router(name="links")


@router.message(F.text)
async def on_text(message: Message, lang: str) -> None:
    url = find_url(message.text)
    if not url:
        if message.text.startswith("/"):
            await message.answer(t(lang, "unknown_cmd"),
                                 reply_markup=main_menu(lang, access_control.is_admin(message.from_user.id)))
        else:
            await do_search(message, message.text, lang)
        return
    await handle_link(message.bot, message.chat.id, url)
