"""Versuri de la LRCLIB (lrclib.net, gratuit, fără cheie): sincronizate (cu timp) sau simple.

Funcțiile sunt blocante — se rulează prin asyncio.to_thread.
"""

import logging
import re
from dataclasses import dataclass

import requests

from importer import _JUNK_RE, _clean_title, _norm

log = logging.getLogger("music_bot.lyrics")

API = "https://lrclib.net/api"
# LRCLIB cere un User-Agent care descrie aplicația (fără date personale).
HEADERS = {"User-Agent": "tg-music-bot/1.0 (personal Telegram music bot)"}
TIMEOUT = 15


@dataclass
class Lyrics:
    synced: str | None = None
    plain: str | None = None
    instrumental: bool = False

    @property
    def found(self) -> bool:
        return bool(self.synced or self.plain or self.instrumental)


def _clean(title: str) -> str:
    title = _JUNK_RE.sub("", title.split(" | ")[0]).strip()
    return _clean_title(title)


def _from_json(j: dict) -> Lyrics:
    return Lyrics(synced=j.get("syncedLyrics") or None, plain=j.get("plainLyrics") or None,
                  instrumental=bool(j.get("instrumental")))


def fetch(artist: str, title: str, duration: int | None) -> Lyrics:
    """Caută versurile; întoarce Lyrics() gol dacă nu le găsește (sau dacă LRCLIB nu răspunde)."""
    first_artist = re.split(r",|&| feat\.? | ft\.? ", artist or "")[0].strip()
    name = _clean(title or "")
    if not name:
        return Lyrics()
    try:
        # 1) potrivire exactă după artist + titlu (+ durată, cu toleranță de ~2 s la LRCLIB)
        params = {"artist_name": first_artist, "track_name": name}
        if duration:
            params["duration"] = int(duration)
        r = requests.get(f"{API}/get", params=params, headers=HEADERS, timeout=TIMEOUT)
        if r.ok:
            lyr = _from_json(r.json())
            if lyr.found:
                return lyr

        # 2) căutare liberă → rezultatul cu artistul potrivit și durata cea mai apropiată
        r = requests.get(f"{API}/search", params={"q": f"{first_artist} {name}".strip()},
                         headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        want = _norm(first_artist)
        best, best_key = None, None
        for j in r.json() or []:
            if not (j.get("syncedLyrics") or j.get("plainLyrics") or j.get("instrumental")):
                continue
            artist_ok = not want or want in _norm(j.get("artistName") or "")
            diff = abs((j.get("duration") or 0) - duration) if duration else 0
            if duration and diff > 15:
                continue  # altă versiune (live, remix, extended…)
            key = (not artist_ok, diff, not j.get("syncedLyrics"))
            if best_key is None or key < best_key:
                best, best_key = j, key
        if best and not best_key[0]:
            return _from_json(best)
    except (requests.RequestException, ValueError) as exc:
        log.info("LRCLIB: %s - %s: %s", artist, title, exc)
        raise
    return Lyrics()
