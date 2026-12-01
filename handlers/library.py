"""Biblioteca: istoric, căutare (bibliotecă + YouTube), piesă aleatorie, redare din butoane."""

import asyncio
import contextlib
import html
import logging
import re

import access_control
from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

import importer
from formatting import fmt_duration, short_label, song_label
from i18n import all_variants, t
from keyboards import main_menu, songs_keyboard
from runtime import db
from services.delivery import send_by_file_id
from services.dispatch import handle_link

log = logging.getLogger("music_bot")

router = Router(name="library")


@router.message(F.text.in_(all_variants("btn_search")))
async def btn_search(message: Message, lang: str) -> None:
    await message.answer(t(lang, "search_prompt"),
                         reply_markup=main_menu(lang, access_control.is_admin(message.from_user.id)))


@router.message(Command("istoric", "history"))
@router.message(F.text.in_(all_variants("btn_history")))
async def cmd_history(message: Message, lang: str) -> None:
    rows = db.recent(20)
    if not rows:
        await message.answer(t(lang, "library_empty"))
        return
    await message.answer(t(lang, "history_title"), reply_markup=songs_keyboard(rows))


async def do_search(message: Message, query: str, lang: str) -> None:
    """Ca în Spotify: întâi ce ai în bibliotecă (🎵), apoi toate melodiile de pe YouTube (🌐)."""
    rows = await asyncio.to_thread(db.search, query, 5)
    with contextlib.suppress(TelegramAPIError):
        await message.bot.send_chat_action(message.chat.id, "typing")
    try:
        online = await asyncio.to_thread(importer.search_youtube, query, 10)
    except Exception:
        log.exception("Căutare online: %s", query)
        online = []
    known = {r["webpage_url"] for r in rows} | {r["url"] for r in rows}
    online = [o for o in online if o["url"] not in known][:8]

    q = html.escape(query)
    if not rows and not online:
        await message.answer(t(lang, "search_none", q=q))
        return
    kb = InlineKeyboardBuilder()
    for row in rows:
        kb.button(text="🎵 " + song_label(row), callback_data=f"play:{row['id']}")
    for o in online:
        label = f"{o['artist']} – {o['title']}" if o["artist"] else o["title"]
        kb.button(text=f"🌐 {short_label(label, 52)} · {fmt_duration(o['duration'])}", callback_data=f"yt:{o['yt_id']}")
    kb.adjust(1)
    await message.answer(t(lang, "search_results", q=q) + "\n" + t(lang, "search_legend"),
                         reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("yt:"))
async def cb_youtube(callback: CallbackQuery, lang: str) -> None:
    """Rezultat de pe YouTube apăsat în chat → îl descarcă și îl trimite (și îl salvează)."""
    yt_id = callback.data.split(":", 1)[1]
    await callback.answer(t(lang, "status"))
    if re.fullmatch(r"[\w-]{11}", yt_id):
        await handle_link(callback.bot, callback.message.chat.id, f"https://www.youtube.com/watch?v={yt_id}")


@router.message(Command("cauta", "search"))
async def cmd_search(message: Message, command: CommandObject, lang: str) -> None:
    query = (command.args or "").strip()
    if not query:
        await btn_search(message, lang)
        return
    await do_search(message, query, lang)


@router.message(Command("random"))
@router.message(F.text.in_(all_variants("btn_random")))
async def cmd_random(message: Message, lang: str) -> None:
    row = db.random()
    if not row:
        await message.answer(t(lang, "library_empty"))
        return
    if not await send_by_file_id(message.bot, message.chat.id, row):
        await message.answer(t(lang, "resend_fail"))


@router.callback_query(F.data.startswith("play:"))
async def cb_play(callback: CallbackQuery, lang: str) -> None:
    try:
        row = db.get(int(callback.data.split(":", 1)[1]))
    except ValueError:
        row = None
    if not row:
        await callback.answer(t(lang, "song_missing"), show_alert=True)
        return
    await callback.answer()
    if not await send_by_file_id(callback.bot, callback.message.chat.id, row):
        await callback.message.answer(t(lang, "resend_fail"))
