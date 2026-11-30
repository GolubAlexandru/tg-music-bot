"""Sincronizarea playerului între ferestrele aceluiași utilizator (ca „Spotify Connect”).

Pe Android, fiecare intrare în aplicație poate deschide o fereastră nouă, în timp ce fereastra veche
cântă mai departe în fundal; la fel, playerul din Safari și cel din Telegram. Fiecare fereastră are un
ID aleator (iid) și își anunță starea (piesa, pornit/oprit, poziția). Serverul o ține în memorie și o
trimite celorlalte ferestre ale aceluiași utilizator prin /api/events („player”). O fereastră nouă primește
la conectare starea celorlalte. Comenzile (pauză, următoarea…) merg tot prin server („player_cmd”).

Prin tunelul Cloudflare gratuit conexiunea live (SSE) nu livrează nimic (răspunsul stă în buffer),
deci ferestrele întreabă și singure, la câteva secunde (GET /api/player): primesc stările celorlalte și
comenzile adresate lor (păstrate aici până le iau; fiecare are un id, ca să nu fie executată de două ori).

Nimic nu se scrie în bază: la repornirea botului starea se pierde, iar ferestrele o retrimit.
"""

import logging
import re
import time

import events

log = logging.getLogger("music_bot.player_sync")

IID_RE = re.compile(r"^[A-Za-z0-9]{8,32}$")
COMMANDS = ("play", "pause", "next", "prev", "seek")
STALE = 30 * 60          # o stare neactualizată de 30 min nu se mai arată ferestrelor noi

CMD_TTL = 60             # o comandă neluată în 60 s se aruncă
CMD_MAX = 20

_states: dict[int, dict[str, dict]] = {}
_cmds: dict[int, dict[str, list[dict]]] = {}
_cmd_seq = 0


def valid_iid(iid) -> bool:
    return isinstance(iid, str) and bool(IID_RE.match(iid))


def _num(v, low: float, high: float) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high:
        return None
    return float(v)


def _clean_song(song) -> dict | None:
    if not isinstance(song, dict) or not isinstance(song.get("id"), int) or isinstance(song.get("id"), bool):
        return None
    out = {"id": song["id"]}
    for key, limit in (("title", 300), ("artist", 300), ("thumb", 1000)):
        val = song.get(key)
        out[key] = val[:limit] if isinstance(val, str) else None
    return out


def update(user_id: int, iid: str, body: dict) -> dict:
    """Starea nouă a ferestrei `iid`; o trimite celorlalte ferestre ale utilizatorului."""
    state = {
        "iid": iid,
        "song": _clean_song(body.get("song")),
        "playing": bool(body.get("playing")),
        "pos": _num(body.get("pos"), 0, 24 * 3600) or 0.0,
        "dur": _num(body.get("dur"), 0, 24 * 3600),
        "started": _num(body.get("started"), 0, 1e14),     # Date.now() din fereastră, când a pornit redarea
        "at": time.time(),
    }
    if state["song"] is None:
        state["playing"] = False
    prev = _states.setdefault(user_id, {}).get(iid)
    _states[user_id][iid] = state
    if not prev or prev["playing"] != state["playing"] or (prev["song"] or {}).get("id") != (state["song"] or {}).get("id"):
        log.info("Player %s/%s: %s %s", user_id, iid[:4], "cântă" if state["playing"] else "oprit",
                 (state["song"] or {}).get("id"))
    events.bus.publish(user_id, "player", state)
    return state


def gone(user_id: int, iid: str) -> None:
    """Fereastra s-a închis: celelalte nu o mai arată."""
    if _states.get(user_id, {}).pop(iid, None) is not None:
        log.info("Player %s/%s închis", user_id, iid[:4])
        events.bus.publish(user_id, "player", {"iid": iid, "gone": True})
    if user_id in _states and not _states[user_id]:
        del _states[user_id]


def others(user_id: int, iid: str | None) -> list[dict]:
    """Stările celorlalte ferestre (pentru o fereastră care tocmai s-a conectat)."""
    now = time.time()
    return [s for k, s in _states.get(user_id, {}).items() if k != iid and now - s["at"] < STALE and s["song"]]


def command(user_id: int, to: str, cmd: str, pos=None) -> None:
    global _cmd_seq
    _cmd_seq += 1
    data = {"id": _cmd_seq, "to": to, "cmd": cmd, "at": time.time()}
    if cmd == "seek":
        data["pos"] = _num(pos, 0, 24 * 3600) or 0.0
    log.info("Comandă player %s → %s: %s", user_id, to[:4], cmd)
    queue = _cmds.setdefault(user_id, {}).setdefault(to, [])
    queue.append(data)
    del queue[:-CMD_MAX]
    events.bus.publish(user_id, "player_cmd", data)


def take_cmds(user_id: int, iid: str) -> list[dict]:
    """Comenzile pentru fereastra `iid` (și le scoate din coadă)."""
    queue = _cmds.get(user_id, {}).pop(iid, [])
    now = time.time()
    return [c for c in queue if now - c["at"] < CMD_TTL]


def reset() -> None:
    _states.clear()
    _cmds.clear()
