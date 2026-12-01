"""Rapoarte de bug și propuneri de la utilizatori → adminii.

Utilizatorul apasă „🐞 Raportează un bug” / „💡 Propune ceva” (sau /bug, /idee): de atunci, până apasă
„✅ Gata” (sau 15 minute fără mesaje), tot ce trimite — text, poze, video, voce, fișiere, în câte mesaje vrea —
ajunge imediat la fiecare admin (copy_message, cu un rând de antet: cine, ce fel, al câtelea mesaj).
Starea e în memorie: la repornirea botului se pierde (utilizatorul apasă din nou butonul).
"""

import html
import logging
import time

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

import config
from i18n import t
from runtime import user_lang

log = logging.getLogger("music_bot.feedback")

KINDS = ("bug", "idea")
IDLE_TIMEOUT = 15 * 60          # după 15 min fără mesaje, mesajele merg din nou la bot ca de obicei
ACK_EVERY = 3                   # „✓ Primit” cel mult o dată la 3 s (un album = mai multe mesaje deodată)

_sessions: dict[int, dict] = {}


def start(user_id: int, kind: str) -> None:
    if kind not in KINDS:
        raise ValueError(kind)
    _sessions[user_id] = {"kind": kind, "count": 0, "last": time.time(), "ack": 0.0}
    log.info("Feedback %s început de %s", kind, user_id)


def active(user_id: int) -> dict | None:
    s = _sessions.get(user_id)
    if s and time.time() - s["last"] > IDLE_TIMEOUT:
        log.info("Feedback %s al lui %s expirat (%s mesaje)", s["kind"], user_id, s["count"])
        _sessions.pop(user_id, None)
        return None
    return s


def finish(user_id: int) -> dict | None:
    s = _sessions.pop(user_id, None)
    if s:
        log.info("Feedback %s terminat de %s: %s mesaje", s["kind"], user_id, s["count"])
    return s


def should_ack(session: dict) -> bool:
    now = time.time()
    if now - session["ack"] < ACK_EVERY:
        return False
    session["ack"] = now
    return True


def display(user) -> str:
    name = " ".join(x for x in (user.first_name, user.last_name) if x) or "?"
    if user.username:
        name += f" (@{user.username})"
    return name


async def forward(bot: Bot, message: Message, session: dict) -> int:
    """Trimite mesajul la toți adminii. Întoarce la câți a ajuns."""
    session["count"] += 1
    session["last"] = time.time()
    user = message.from_user
    sent = 0
    for admin in config.ADMIN_USER_IDS:
        lang = user_lang(admin)
        head = t(lang, f"fb_admin_head_{session['kind']}", name=html.escape(display(user)), id=user.id,
                 n=session["count"])
        try:
            await bot.send_message(admin, head)
            await bot.copy_message(admin, message.chat.id, message.message_id)
            sent += 1
        except TelegramAPIError as exc:
            log.warning("Nu pot trimite feedbackul lui %s adminului %s: %s", user.id, admin, exc)
    log.info("Feedback %s de la %s, mesajul %s → %s admini", session["kind"], user.id, session["count"], sent)
    return sent


def reset() -> None:
    _sessions.clear()
