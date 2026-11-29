"""Invitații: orice utilizator cu acces poate trimite un link unui prieten; adminul tot aprobă accesul.

Linkul e t.me/<bot>?start=inv_<cod>. Un cod e valabil o singură dată, 7 zile; fiecare utilizator are
cel mult 5 coduri active (adminii fără limită). Folosirea codului NU dă acces: creează cererea obișnuită
către admini, marcată „invitat de X” (vezi handlers/access.py).
"""

import logging
import re
import secrets

import access_control
from runtime import db

log = logging.getLogger("music_bot.invites")

INVITE_DAYS = 7
MAX_ACTIVE = 5
PREFIX = "inv_"
CODE_RE = re.compile(r"^inv_([A-Za-z0-9_-]{6,32})$")


class LimitReached(Exception):
    """Utilizatorul are deja MAX_ACTIVE invitații active."""


def short(code: str) -> str:
    """Codul scurtat pentru jurnal (nu scriem coduri valabile întregi în loguri)."""
    return code[:4] + "…"


def code_from_start(args: str | None) -> str | None:
    m = CODE_RE.match((args or "").strip())
    return m.group(1) if m else None


def link(bot_username: str, code: str) -> str:
    return f"https://t.me/{bot_username}?start={PREFIX}{code}"


def create(inviter_id: int):
    """Un cod nou pentru `inviter_id` (care trebuie să aibă acces). Ridică LimitReached la limită."""
    if not access_control.is_allowed(inviter_id):
        raise PermissionError("doar utilizatorii cu acces pot invita")
    if not access_control.is_admin(inviter_id) and db.active_invite_count(inviter_id) >= MAX_ACTIVE:
        log.warning("Limita de invitații atinsă pentru %s", inviter_id)
        raise LimitReached()
    code = secrets.token_urlsafe(8)
    row = db.create_invite(code, inviter_id, INVITE_DAYS)
    log.info("Invitație %s creată de %s", short(code), inviter_id)
    return row


def claim(code: str, user_id: int) -> int | None:
    """Folosește codul pentru `user_id`. Întoarce ID-ul celui care a invitat sau None dacă nu e valabil."""
    row = db.get_invite(code)
    if row is None or not access_control.is_allowed(row["inviter_id"]):
        log.warning("Invitație nevalabilă %s (de la %s)", short(code), row["inviter_id"] if row else "?")
        return None
    if not db.claim_invite(code, user_id):
        log.warning("Invitația %s e expirată, folosită sau anulată", short(code))
        return None
    log.info("Invitația %s de la %s folosită de %s", short(code), row["inviter_id"], user_id)
    return row["inviter_id"]


def revoke(code: str, inviter_id: int) -> bool:
    ok = db.revoke_invite(code, inviter_id)
    log.info("Invitația %s anulată de %s: %s", short(code), inviter_id, ok)
    return ok


def status(row) -> str:
    if row["used_by"] is not None:
        return "used"
    if row["revoked"]:
        return "revoked"
    if row["expired"]:
        return "expired"
    return "active"
