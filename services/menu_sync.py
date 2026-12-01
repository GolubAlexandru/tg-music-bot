"""Meniul de jos actualizat automat la toți utilizatorii.

Telegram schimbă tastatura de jos doar odată cu un mesaj de la bot. La fiecare pornire, celor care au o
versiune veche a meniului botul le trimite UN mesaj silențios (fără notificare) cu meniul nou. Versiunea
(„semnătura”) se calculează din butoane (keyboards.menu_signature), deci orice schimbare a meniului ajunge
singură la toți, o singură dată; cine primește meniul pe altă cale (Ajutor, /start, limba, anunțul) e marcat.
"""

import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter

import access_control
import keyboards
from i18n import t
from runtime import db

log = logging.getLogger("music_bot.menu")

PAUSE = 0.07


def mark(user_id: int) -> None:
    """Utilizatorul a primit meniul curent (îl trimite altcineva — ajutor, limbă, anunț)."""
    db.set_menu_sig(user_id, keyboards.menu_signature())


async def _send(bot: Bot, user_id: int, lang: str) -> bool:
    for _ in (1, 2):
        try:
            await bot.send_message(user_id, t(lang, "menu_updated"),
                                   reply_markup=keyboards.main_menu(lang, access_control.is_admin(user_id)),
                                   disable_notification=True)
            return True
        except TelegramRetryAfter as exc:
            log.warning("Meniu: Telegram cere pauză %ss", exc.retry_after)
            await asyncio.sleep(exc.retry_after + 1)
        except TelegramAPIError as exc:          # a blocat botul / cont șters: nu mai încercăm la fiecare pornire
            log.info("Meniu: nu pot trimite lui %s: %s", user_id, exc)
            return False
    return False


async def sync_all(bot: Bot) -> int:
    """Trimite meniul nou celor care au unul vechi. Întoarce câți l-au primit."""
    sig = keyboards.menu_signature()
    rows = [r for r in db.users_menu_outdated(sig) if access_control.is_allowed(r["user_id"])]
    if not rows:
        log.debug("Meniu: toți au versiunea %s", sig)
        return 0
    log.info("Meniu: versiunea %s → %s utilizatori", sig, len(rows))
    sent = 0
    for r in rows:
        if await _send(bot, r["user_id"], r["lang"]):
            sent += 1
        db.set_menu_sig(r["user_id"], sig)       # și la eșec, ca să nu-l încercăm la fiecare pornire
        await asyncio.sleep(PAUSE)
    log.info("Meniu: trimis la %s din %s", sent, len(rows))
    return sent
