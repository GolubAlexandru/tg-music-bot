"""Orice alt mesaj (sticker, poză, locație…) → indicația să trimită un link. Trebuie să fie ultimul."""

from aiogram import Router
from aiogram.types import Message

from i18n import t

router = Router(name="fallback")


@router.message()
async def on_other(message: Message, lang: str) -> None:
    await message.answer(t(lang, "send_link"))
