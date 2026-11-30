"""Playerul în browser (Safari): link personal cu token, ca muzica să meargă și în fundal pe iPhone.

În Telegram aplicația se autentifică prin semnătura Telegram (initData). În Safari nu există Telegram,
deci aplicația din Telegram cere un token (POST /api/web_link) și deschide pagina cu el în fragmentul
adresei (#t=…): fragmentul nu ajunge la server, la tunel sau în istoricul de cereri. Pagina îl mută în
localStorage, îl șterge din adresă și îl trimite apoi în antetul X-Web-Token.

- tokenul are 32 de octeți aleatori; în bază stă DOAR hash-ul (SHA-256), deci o copie a bazei nu dă acces;
- valabil 30 de zile de la ultima folosire (glisant); cel mult 5 dispozitive / utilizator (cel mai vechi iese);
- se anulează din Profil („Deconectează”), iar toate se anulează când adminul scoate accesul (/remove);
- un token web nu poate crea alte linkuri (doar aplicația din Telegram poate).
"""

import hashlib
import logging
import secrets

import access_control
from runtime import db

log = logging.getLogger("music_bot.web_sessions")

TOKEN_BYTES = 32
SESSION_DAYS = 30
MAX_ACTIVE = 5


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _short(token_hash: str) -> str:
    return token_hash[:4] + "…"


def device_label(user_agent: str | None) -> str:
    """O etichetă scurtă („iPhone · Safari”), nu tot User-Agent-ul (nu păstrăm mai mult decât trebuie)."""
    ua = (user_agent or "").lower()
    if "iphone" in ua:
        dev = "iPhone"
    elif "ipad" in ua or ("macintosh" in ua and "mobile" in ua):
        dev = "iPad"
    elif "android" in ua:
        dev = "Android"
    elif "mac os" in ua or "macintosh" in ua:
        dev = "Mac"
    elif "windows" in ua:
        dev = "Windows"
    elif "linux" in ua:
        dev = "Linux"
    else:
        dev = "?"
    if "edg/" in ua:
        br = "Edge"
    elif "firefox" in ua or "fxios" in ua:
        br = "Firefox"
    elif "crios" in ua or ("chrome" in ua and "android" in ua) or "chrome/" in ua:
        br = "Chrome"
    elif "safari" in ua:
        br = "Safari"
    else:
        br = ""
    return f"{dev} · {br}" if br else dev


def create(user_id: int, user_agent: str | None = None) -> tuple[str, dict]:
    """Token nou pentru `user_id` (trebuie să aibă acces). Întoarce (tokenul în clar — o singură dată, rândul)."""
    if not access_control.is_allowed(user_id):
        raise PermissionError("doar utilizatorii cu acces pot deschide playerul în browser")
    token = secrets.token_urlsafe(TOKEN_BYTES)
    th = hash_token(token)
    row = db.create_web_session(user_id, th, device_label(user_agent), SESSION_DAYS, MAX_ACTIVE)
    log.info("Sesiune web %s creată pentru %s (id %s)", _short(th), user_id, row["id"])
    return token, dict(row)


def resolve(token: str | None):
    """(user_id, session_id) pentru un token valabil al unui utilizator care încă are acces, altfel None."""
    if not token or len(token) > 200:
        return None
    th = hash_token(token)
    row = db.web_session_by_hash(th)
    if row is None:
        log.warning("Token web respins %s (necunoscut, expirat sau anulat)", _short(th))
        return None
    if not access_control.is_allowed(row["user_id"]):
        log.warning("Token web %s al lui %s respins: utilizatorul nu mai are acces", _short(th), row["user_id"])
        return None
    db.touch_web_session(row["id"], SESSION_DAYS)
    log.debug("Token web %s → %s", _short(th), row["user_id"])
    return row["user_id"], row["id"]


def sessions(user_id: int) -> list[dict]:
    return [dict(r) for r in db.web_sessions_of(user_id)]


def revoke(session_id: int, user_id: int) -> bool:
    ok = db.revoke_web_session(session_id, user_id)
    log.info("Sesiunea web %s a lui %s anulată: %s", session_id, user_id, ok)
    return ok
