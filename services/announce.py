"""Anunțul către toți utilizatorii (/anunt, doar admin): botul e gata, cum se folosește, ecranul principal,
bug-uri și propuneri. Fiecare îl primește în limba lui; ritm ~15 mesaje/s (limita Telegram e ~30/s)."""

import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.types import LinkPreviewOptions

import access_control
from i18n import t
from keyboards import announce_keyboard, main_menu
from runtime import db

log = logging.getLogger("music_bot.announce")

PAUSE = 0.07


def recipients() -> list[tuple[int, str]]:
    """(user_id, limba) pentru cei care au pornit botul și au acces."""
    return [(r["user_id"], r["lang"]) for r in db.users_with_lang() if access_control.is_allowed(r["user_id"])]


async def send_one(bot: Bot, user_id: int, lang: str) -> bool:
    main_sent = False                            # la o reîncercare nu retrimitem anunțul deja ajuns
    for attempt in (1, 2):
        try:
            if not main_sent:
                await bot.send_message(user_id, t(lang, "announce_text"), reply_markup=announce_keyboard(lang),
                                       link_preview_options=LinkPreviewOptions(is_disabled=True))
                main_sent = True
            # meniul de jos se schimbă doar când botul trimite unul nou → îl trimitem cu toate comenzile
            await bot.send_message(user_id, t(lang, "menu_updated"),
                                   reply_markup=main_menu(lang, access_control.is_admin(user_id)))
            from services import menu_sync      # import târziu: menu_sync importă tot din keyboards
            menu_sync.mark(user_id)
            return True
        except TelegramRetryAfter as exc:
            log.warning("Anunț: Telegram cere pauză %ss", exc.retry_after)
            await asyncio.sleep(exc.retry_after + 1)
        except TelegramAPIError as exc:          # a blocat botul, cont șters…
            log.warning("Anunț: nu pot trimite lui %s: %s", user_id, exc)
            return False
    return False


async def send_all(bot: Bot) -> tuple[int, int]:
    ok = fail = 0
    targets = recipients()
    log.info("Anunț: încep, %s destinatari", len(targets))
    for user_id, lang in targets:
        if await send_one(bot, user_id, lang):
            ok += 1
        else:
            fail += 1
        await asyncio.sleep(PAUSE)
    log.info("Anunț: gata, %s trimise, %s eșuate", ok, fail)
    return ok, fail
