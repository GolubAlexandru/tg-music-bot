"""Cine are voie să folosească botul: ID-urile din .env (mereu) + cei aprobați din Telegram (în bază).

O singură decizie pentru toate locurile: chat, butoane, mod inline, Mini App, linkurile audio și
sarcinile din fundal. Aprobații sunt ținuți și în memorie (`_approved`), ca verificarea de la fiecare
mesaj să nu citească baza; setul se încarcă la pornire (load) și se actualizează la fiecare decizie.
"""

import enum
import logging

import config
from runtime import db

log = logging.getLogger("music_bot.access")

PENDING, APPROVED, REJECTED, REMOVED = "pending", "approved", "rejected", "removed"

_approved: set[int] = set()


class Result(enum.Enum):
    OK = "ok"                    # starea s-a schimbat
    ALREADY = "already"          # era deja în starea cerută (alt admin a decis înainte)
    ENV_USER = "env_user"        # ID din .env: nu poate fi scos / refuzat din Telegram
    SELF = "self"                # adminul încearcă să se scoată pe sine


def load() -> None:
    """Citește aprobații din bază (după runtime.init_db())."""
    _approved.clear()
    _approved.update(db.approved_ids())
    log.info("Acces: %s utilizatori din .env, %s aprobați din Telegram",
             len(config.ALLOWED_USER_IDS), len(_approved))


def is_env_user(user_id: int) -> bool:
    """Permis din .env: ALLOWED_USER_IDS sau ADMIN_USER_IDS (un admin trebuie să poată aproba cereri)."""
    return user_id in config.ALLOWED_USER_IDS or user_id in config.ADMIN_USER_IDS


def is_admin(user_id: int) -> bool:
    return user_id in config.ADMIN_USER_IDS


def is_allowed(user_id: int | None) -> bool:
    allowed = user_id is not None and (is_env_user(user_id) or user_id in _approved)
    if not allowed:
        log.debug("Acces refuzat pentru %s", user_id)
    elif user_id not in config.ALLOWED_USER_IDS and user_id in config.ADMIN_USER_IDS:
        log.debug("[FIX] acces permis adminului %s (nu e în ALLOWED_USER_IDS)", user_id)
    return allowed


def approved_ids() -> set[int]:
    return set(_approved)


def approve(user_id: int, by: int) -> Result:
    if is_env_user(user_id) or db.access_state(user_id) == APPROVED:
        return Result.ALREADY
    db.set_access(user_id, APPROVED, by)
    _approved.add(user_id)
    log.info("Acces aprobat: %s (de %s)", user_id, by)
    return Result.OK


def auto_approve(user_id: int) -> bool:
    """Acces deschis (config.OPEN_ACCESS): un utilizator nou primește acces fără admin.

    Cei refuzați sau scoși de un admin rămân blocați (decizia adminului contează; îi poate readuce cu /allow).
    """
    state = db.access_state(user_id)
    if state in (REJECTED, REMOVED):
        log.info("Acces automat refuzat pentru %s: starea e %s (decizie de admin)", user_id, state)
        return False
    db.set_access(user_id, APPROVED, None)
    _approved.add(user_id)
    log.info("Acces automat acordat: %s (stare anterioară %s)", user_id, state)
    return True


def reject(user_id: int, by: int) -> Result:
    if is_env_user(user_id):
        return Result.ENV_USER
    state = db.access_state(user_id)
    if state in (APPROVED, REJECTED):
        return Result.ALREADY    # cererea a fost deja decisă; pentru a scoate un aprobat → /remove
    db.set_access(user_id, REJECTED, by)
    _approved.discard(user_id)
    log.info("Cerere de acces refuzată: %s (de %s)", user_id, by)
    return Result.OK


def remove(user_id: int, by: int) -> Result:
    if user_id == by:
        return Result.SELF
    if is_env_user(user_id):
        return Result.ENV_USER
    if db.access_state(user_id) != APPROVED:
        return Result.ALREADY
    db.set_access(user_id, REMOVED, by)
    _approved.discard(user_id)
    closed = db.revoke_web_sessions_of(user_id)        # linkurile din Safari nu mai merg
    log.info("Acces scos: %s (de %s); sesiuni web închise: %s", user_id, by, closed)
    return Result.OK
