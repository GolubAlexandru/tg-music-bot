"""Mod inline: @bot <text> în orice chat → melodiile din bibliotecă, trimise direct după file_id."""

import asyncio

from aiogram import Router
from aiogram.types import InlineQuery, InlineQueryResultCachedAudio

import config
from runtime import db

router = Router(name="inline")

INLINE_PAGE = 50  # limita Telegram pentru un răspuns inline


@router.inline_query()
async def on_inline(query: InlineQuery) -> None:
    """@bot <text> în orice chat → melodiile din bibliotecă, trimise direct după file_id."""
    if query.from_user.id not in config.ALLOWED_USER_IDS:
        await query.answer([], is_personal=True, cache_time=300)
        return
    try:
        offset = max(0, int(query.offset or 0))
    except ValueError:
        offset = 0
    text = query.query.strip()
    if text:
        rows = await asyncio.to_thread(db.search, text, INLINE_PAGE + 1, offset)
    else:
        rows = await asyncio.to_thread(db.recent, INLINE_PAGE + 1, offset)
    results = [InlineQueryResultCachedAudio(id=str(r["id"]), audio_file_id=r["file_id"])
               for r in rows[:INLINE_PAGE]]
    next_offset = str(offset + INLINE_PAGE) if len(rows) > INLINE_PAGE else ""
    await query.answer(results, is_personal=True, cache_time=10, next_offset=next_offset)
