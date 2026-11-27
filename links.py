"""Linkuri: găsirea unui URL în text și recunoașterea linkurilor sigur „o singură piesă”."""

import re
from urllib.parse import parse_qs, urlparse

URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)

_YT_SINGLE = re.compile(r"^https?://(?:www\.|m\.|music\.)?youtube\.com/(?:watch\?(?:[^#]*&)?v=|shorts/)([\w-]{11})(?![\w-])", re.I)
_YTB_SINGLE = re.compile(r"^https?://(?:www\.)?youtu\.be/([\w-]{11})(?![\w-])", re.I)
_SC_SINGLE = re.compile(r"^https?://(?:www\.|m\.)?soundcloud\.com/([\w-]+)/([\w-]+)/?(?:[?#].*)?$", re.I)
# Primul segment care nu e un artist / al doilea care nu e o piesă (pagini de profil, liste etc.)
_SC_NOT_ARTIST = {"discover", "stream", "you", "search", "charts", "upload", "pages", "mobile", "settings", "messages"}
_SC_NOT_TRACK = {"sets", "likes", "tracks", "albums", "reposts", "followers", "following", "comments",
                 "popular-tracks", "toptracks", "spotlight", "playlists"}


def find_url(text: str) -> str | None:
    """Primul link din mesaj, fără punctuația lipită de el la final, sau None."""
    match = URL_RE.search(text or "")
    return clean_url(match.group(0)) if match else None


def clean_url(url: str) -> str:
    return url.rstrip(".,;)>]")


def single_track_url(url: str) -> str | None:
    """Linkul canonic dacă `url` e sigur o singură piesă (YouTube / YouTube Music / SoundCloud), altfel None.

    Atunci sărim peste dl.resolve(): un singur apel yt-dlp în loc de două.
    """
    query = parse_qs(urlparse(url).query)
    if "list" in query:                      # video + playlist → lăsăm fluxul obișnuit
        return None
    if m := (_YT_SINGLE.match(url) or _YTB_SINGLE.match(url)):
        return f"https://www.youtube.com/watch?v={m.group(1)}"
    m = _SC_SINGLE.match(url)
    if m and m.group(1).lower() not in _SC_NOT_ARTIST and m.group(2).lower() not in _SC_NOT_TRACK:
        return f"https://soundcloud.com/{m.group(1)}/{m.group(2)}"
    return None
