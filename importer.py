"""Import de playlisturi / albume / piese de pe Spotify, Apple Music, Yandex Music, Deezer,
YouTube (Music), SoundCloud și alte site-uri suportate de yt-dlp.

Platformele de streaming (Spotify, Apple, Yandex, Deezer) nu permit descărcarea audio, așa că
citim doar lista de piese (titlu, artist, durată) și găsim fiecare piesă pe YouTube,
preferând varianta oficială de studio („Artist - Topic”) cu durata cea mai apropiată.

Toate funcțiile sunt blocante — botul le rulează prin asyncio.to_thread.
"""

import json
import logging
import re
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from urllib.parse import urlparse

import requests
import yt_dlp
from yt_dlp.utils import DownloadError, ExtractorError

import config
from downloader import DownloadFailed, _base_opts, friendly_error

log = logging.getLogger("music_bot.importer")

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "en",
}
TIMEOUT = 25

PLATFORM_NAMES = {
    "spotify": "Spotify",
    "apple": "Apple Music",
    "yandex": "Yandex Music",
    "deezer": "Deezer",
    "ytdlp": "YouTube / SoundCloud",
}


@dataclass
class SourceTrack:
    title: str
    artist: str
    duration: int | None = None          # secunde
    source_url: str = ""                 # link unic pe platforma de origine (cheie în bază)
    thumbnail: str | None = None
    direct_url: str | None = None        # dacă piesa se poate descărca direct (YouTube, SoundCloud)


@dataclass
class SourceCollection:
    platform: str
    kind: str                            # "playlist" | "album" | "track"
    name: str
    tracks: list[SourceTrack] = field(default_factory=list)
    total: int = 0                       # câte piese are în total (poate fi > len(tracks))

    @property
    def platform_name(self) -> str:
        return PLATFORM_NAMES.get(self.platform, self.platform)


# ---------------------------------------------------------------- detecție

_SHORT_HOSTS = ("spotify.link", "spotify.app.link", "link.deezer.com", "deezer.page.link", "apple.co")

_PATTERNS = {
    "spotify": re.compile(r"(?:open\.spotify\.com/(?:intl-[\w-]+/)?(?:embed/)?|spotify:)(playlist|album|track)[/:]([A-Za-z0-9]{22})"),
    "apple": re.compile(r"music\.apple\.com/[a-z]{2}/(playlist|album|song)/"),
    "yandex": re.compile(r"music\.yandex\.[a-z.]+/"),
    "deezer": re.compile(r"deezer\.com/(?:[a-z]{2}/)?(playlist|album|track)/(\d+)"),
}


def _is_short(url: str) -> bool:
    host = (urlparse(url if "://" in url else "https://" + url).hostname or "").lower()
    return host in _SHORT_HOSTS


def _follow_short_link(url: str) -> str:
    if _is_short(url):
        try:
            return requests.get(url, headers=UA, timeout=TIMEOUT, allow_redirects=True).url
        except requests.RequestException:
            return url
    return url


def detect(url: str) -> str | None:
    """Platforma de streaming a linkului, sau None (atunci linkul merge direct prin yt-dlp)."""
    if _is_short(url):
        return "short"
    for name, pattern in _PATTERNS.items():
        if pattern.search(url):
            return name
    return None


# ---------------------------------------------------------------- utilitare

def _get_json(url: str) -> dict:
    r = requests.get(url, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def _get_html(url: str) -> str:
    r = requests.get(url, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    return r.content.decode("utf-8", errors="replace")


def _iso_duration(value: str | None) -> int | None:
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", value or "")
    if not m or not any(m.groups()):
        return None
    h, mi, s = (float(x) if x else 0 for x in m.groups())
    return int(h * 3600 + mi * 60 + s)


# ---------------------------------------------------------------- Spotify

SPOTIFY_API = "https://api.spotify.com/v1"
_spotify_token = {"value": None, "expires": 0.0}


def _spotify_api_token() -> str:
    """Token „client credentials” din API-ul oficial (SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET)."""
    if _spotify_token["value"] and time.time() < _spotify_token["expires"] - 60:
        return _spotify_token["value"]
    r = requests.post("https://accounts.spotify.com/api/token", data={"grant_type": "client_credentials"},
                      auth=(config.SPOTIFY_CLIENT_ID, config.SPOTIFY_CLIENT_SECRET), timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    _spotify_token.update(value=data["access_token"], expires=time.time() + data.get("expires_in", 3600))
    return _spotify_token["value"]


SPOTIFY_USER_TOKEN_FILE = config.DATA_DIR / "spotify_token.json"
_spotify_user_token = {"value": None, "expires": 0.0}
# Două importuri simultane nu au voie să reîmprospăteze deodată: Spotify poate roti refresh
# tokenul, iar al doilea ar folosi unul deja invalidat (și l-ar suprascrie pe cel bun).
_spotify_user_lock = threading.Lock()


def _spotify_user_access_token() -> str | None:
    """Token de utilizator (din spotify_login.py) — necesar pentru piesele din playlisturi.

    None = nu avem token (fișier lipsă / stricat) → se folosește pagina publică.
    """
    with _spotify_user_lock:
        if _spotify_user_token["value"] and time.time() < _spotify_user_token["expires"] - 60:
            return _spotify_user_token["value"]
        try:
            refresh_token = json.loads(SPOTIFY_USER_TOKEN_FILE.read_text(encoding="utf-8"))["refresh_token"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        if not refresh_token:
            return None
        r = requests.post("https://accounts.spotify.com/api/token",
                          data={"grant_type": "refresh_token", "refresh_token": refresh_token},
                          auth=(config.SPOTIFY_CLIENT_ID, config.SPOTIFY_CLIENT_SECRET), timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json()
        if data.get("refresh_token"):  # Spotify poate roti tokenul → îl salvăm atomic
            tmp = SPOTIFY_USER_TOKEN_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps({"refresh_token": data["refresh_token"]}), encoding="utf-8")
            tmp.replace(SPOTIFY_USER_TOKEN_FILE)
        _spotify_user_token.update(value=data["access_token"], expires=time.time() + data.get("expires_in", 3600))
        return _spotify_user_token["value"]


def _spotify_get(path_or_url: str, user: bool = False, **params) -> dict:
    url = path_or_url if path_or_url.startswith("http") else SPOTIFY_API + path_or_url
    token = (_spotify_user_access_token() if user else None) or _spotify_api_token()
    r = requests.get(url, params=params or None, timeout=TIMEOUT, headers={"Authorization": f"Bearer {token}"})
    r.raise_for_status()
    return r.json()


def _api_track(t: dict, album_image: str | None = None) -> SourceTrack | None:
    if not t or t.get("type") not in (None, "track") or t.get("is_local") or not t.get("id"):
        return None
    images = (t.get("album") or {}).get("images") or []
    return SourceTrack(
        title=t.get("name", ""), artist=", ".join(a["name"] for a in t.get("artists") or []),
        duration=(t.get("duration_ms") or 0) // 1000 or None,
        source_url=f"https://open.spotify.com/track/{t['id']}",
        thumbnail=(images[1] if len(images) > 1 else images[0])["url"] if images else album_image,
    )


def _spotify_via_api(kind: str, sid: str) -> SourceCollection:
    """Toate piesele, pagină cu pagină (fără limita de 100 a paginii publice)."""
    if kind == "track":
        track = _api_track(_spotify_get(f"/tracks/{sid}"))
        return SourceCollection("spotify", "track", track.title, [track], 1)

    if kind == "album":
        album = _spotify_get(f"/albums/{sid}")
        images = album.get("images") or []
        cover = (images[1] if len(images) > 1 else images[0])["url"] if images else None
        page, items = album.get("tracks") or {}, []
        while True:
            items += page.get("items") or []
            if not page.get("next") or len(items) >= config.IMPORT_MAX:
                break
            page = _spotify_get(page["next"])
        tracks = [t for t in (_api_track(x, cover) for x in items) if t]
        return SourceCollection("spotify", "album", album.get("name") or "Spotify", tracks,
                                (album.get("tracks") or {}).get("total") or len(tracks))

    # Piesele din playlisturi le dă doar cu token de utilizator (vezi spotify_login.py).
    info = _spotify_get(f"/playlists/{sid}", user=True)
    page = _spotify_get(f"/playlists/{sid}/items", user=True, limit=50)
    total = page.get("total") or 0
    tracks: list[SourceTrack] = []
    while True:
        for x in page.get("items") or []:
            t = _api_track(x.get("item") or x.get("track"))
            if t:
                tracks.append(t)
        if not page.get("next") or len(tracks) >= config.IMPORT_MAX:
            break
        page = _spotify_get(page["next"], user=True)
    return SourceCollection("spotify", "playlist", info.get("name") or "Spotify", tracks, total or len(tracks))


def _spotify(url: str) -> SourceCollection:
    kind, sid = _PATTERNS["spotify"].search(url).groups()
    if config.SPOTIFY_CLIENT_ID and config.SPOTIFY_CLIENT_SECRET:
        try:
            return _spotify_via_api(kind, sid)
        except requests.RequestException as exc:
            # ex. playlisturile editoriale Spotify nu sunt accesibile aplicațiilor noi → pagina publică
            log.warning("Spotify API a eșuat pentru %s (%s); folosesc pagina publică (max 100)", url, exc)
    html = _get_html(f"https://open.spotify.com/embed/{kind}/{sid}")
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.+?)</script>', html, re.S)
    if not m:
        raise DownloadFailed("import_failed")
    entity = json.loads(m.group(1))["props"]["pageProps"]["state"]["data"]["entity"]

    if kind == "track":
        artists = ", ".join(a["name"] for a in entity.get("artists") or []) or entity.get("subtitle", "")
        track = SourceTrack(
            title=entity.get("title") or entity.get("name"), artist=artists,
            duration=(entity.get("duration") or 0) // 1000 or None,
            source_url=f"https://open.spotify.com/track/{sid}",
            thumbnail=_spotify_image(entity),
        )
        return SourceCollection("spotify", "track", track.title, [track], 1)

    tracks = []
    for t in entity.get("trackList") or []:
        uri = t.get("uri", "")
        if not uri.startswith("spotify:track:"):
            continue  # episoade de podcast etc.
        tracks.append(SourceTrack(
            title=t.get("title", ""), artist=t.get("subtitle", ""),
            duration=(t.get("duration") or 0) // 1000 or None,
            source_url="https://open.spotify.com/track/" + uri.rsplit(":", 1)[1],
            thumbnail=_spotify_image(entity) if kind == "album" else None,
        ))
    return SourceCollection("spotify", kind, entity.get("name") or entity.get("title") or "Spotify",
                            tracks, len(tracks))


def _spotify_image(entity: dict) -> str | None:
    sources = ((entity.get("visualIdentity") or {}).get("image") or [])
    sources = sorted(sources, key=lambda s: s.get("maxWidth") or 0)
    for s in sources:
        if (s.get("maxWidth") or 0) >= 300:
            return s.get("url")
    return sources[-1]["url"] if sources else None


# ---------------------------------------------------------------- Apple Music

def _apple(url: str) -> SourceCollection:
    html = _get_html(url)
    kind = _PATTERNS["apple"].search(url).group(1)
    song_id = re.search(r"[?&]i=(\d+)", url)

    # O piesă (link /song/ sau /album/...?i=ID): citim datele structurate (ld+json).
    if kind == "song" or song_id:
        for m in re.finditer(r'type="application/ld\+json"[^>]*>(.+?)</script>', html, re.S):
            j = json.loads(m.group(1))
            if j.get("@type") in ("MusicComposition", "MusicRecording"):
                audio = j.get("audio") or {}
                by = audio.get("byArtist") or j.get("byArtist") or []
                artists = ", ".join(a.get("name", "") for a in (by if isinstance(by, list) else [by]))
                track = SourceTrack(
                    title=j.get("name") or audio.get("name", ""), artist=artists,
                    duration=_iso_duration(audio.get("duration") or j.get("duration")),
                    source_url=url.split("&")[0], thumbnail=audio.get("thumbnailUrl") or j.get("image"),
                )
                if not song_id or kind == "song":
                    return SourceCollection("apple", "track", track.title, [track], 1)

    m = re.search(r'id="serialized-server-data">(.+?)</script>', html, re.S)
    if not m:
        raise DownloadFailed("import_failed")
    page = json.loads(m.group(1))["data"][0]["data"]
    name = "Apple Music"
    tracks = []
    for section in page.get("sections") or []:
        items = section.get("items") or []
        if section.get("itemKind") == "containerDetailHeaderLockup" and items:
            name = items[0].get("title") or name
        if section.get("itemKind") not in ("trackLockup", "trackListItem"):
            continue
        for it in items:
            if not it.get("title"):
                continue
            art = ((it.get("artwork") or {}).get("dictionary") or {}).get("url")
            link = ((it.get("playAction") or {}).get("presentationMetrics") or {})
            tracks.append(SourceTrack(
                title=it["title"], artist=it.get("artistName") or "",
                duration=(it.get("duration") or 0) // 1000 or None,
                source_url=f"apple:{it.get('id') or it['title'] + '|' + (it.get('artistName') or '')}",
                thumbnail=art.replace("{w}", "300").replace("{h}", "300").replace("{f}", "jpg") if art else None,
            ))
    if song_id:  # piesa dintr-un album
        wanted = [t for t in tracks if t.source_url == f"apple:{song_id.group(1)}"] or tracks[:1]
        return SourceCollection("apple", "track", wanted[0].title if wanted else name, wanted, len(wanted))
    return SourceCollection("apple", "album" if kind == "album" else "playlist", name, tracks, len(tracks))


# ---------------------------------------------------------------- Yandex Music

YANDEX_API = "https://api.music.yandex.net"


def _yandex_track(t: dict) -> SourceTrack | None:
    if not t or not t.get("title"):
        return None
    title = t["title"] + (f" ({t['version']})" if t.get("version") else "")
    albums = t.get("albums") or []
    cover = t.get("coverUri") or (albums[0].get("coverUri") if albums else None)
    src = (f"https://music.yandex.ru/album/{albums[0]['id']}/track/{t['id']}" if albums
           else f"https://music.yandex.ru/track/{t['id']}")
    return SourceTrack(
        title=title, artist=", ".join(a["name"] for a in t.get("artists") or []),
        duration=(t.get("durationMs") or 0) // 1000 or None, source_url=src,
        thumbnail=f"https://{cover.replace('%%', '300x300')}" if cover else None,
    )


def _yandex(url: str) -> SourceCollection:
    if m := re.search(r"/users/([^/?#]+)/playlists/(\d+)", url):
        data = _get_json(f"{YANDEX_API}/users/{m.group(1)}/playlists/{m.group(2)}")["result"]
        kind = "playlist"
    elif m := re.search(r"/playlists/([\w.-]+)", url):
        data = _get_json(f"{YANDEX_API}/playlist/{m.group(1)}")["result"]
        kind = "playlist"
    elif m := re.search(r"/album/\d+/track/(\d+)|/track/(\d+)", url):
        tid = m.group(1) or m.group(2)
        track = _yandex_track(_get_json(f"{YANDEX_API}/tracks/{tid}")["result"][0])
        if not track:
            raise DownloadFailed("import_failed")
        return SourceCollection("yandex", "track", track.title, [track], 1)
    elif m := re.search(r"/album/(\d+)", url):
        data = _get_json(f"{YANDEX_API}/albums/{m.group(1)}/with-tracks")["result"]
        volumes = data.get("volumes") or []
        tracks = [t for t in (_yandex_track(x) for vol in volumes for x in vol) if t]
        return SourceCollection("yandex", "album", data.get("title") or "Yandex Music", tracks, len(tracks))
    else:
        raise DownloadFailed("import_unsupported")

    tracks = [t for t in (_yandex_track(x.get("track")) for x in data.get("tracks") or []) if t]
    return SourceCollection("yandex", kind, data.get("title") or "Yandex Music", tracks,
                            data.get("trackCount") or len(tracks))


# ---------------------------------------------------------------- Deezer

def _deezer_track(t: dict, cover: str | None = None) -> SourceTrack:
    album = t.get("album") or {}
    return SourceTrack(
        title=t.get("title", ""), artist=(t.get("artist") or {}).get("name", ""),
        duration=t.get("duration") or None, source_url=t.get("link") or f"https://www.deezer.com/track/{t['id']}",
        thumbnail=album.get("cover_medium") or cover,
    )


def _deezer(url: str) -> SourceCollection:
    kind, did = _PATTERNS["deezer"].search(url).groups()
    data = _get_json(f"https://api.deezer.com/{kind}/{did}")
    if data.get("error"):
        raise DownloadFailed("import_failed")
    if kind == "track":
        track = _deezer_track(data)
        return SourceCollection("deezer", "track", track.title, [track], 1)

    cover = data.get("cover_medium") or data.get("picture_medium")
    items = list((data.get("tracks") or {}).get("data") or [])
    next_url = (data.get("tracks") or {}).get("next")
    while next_url and len(items) < config.IMPORT_MAX:
        page = _get_json(next_url)
        items += page.get("data") or []
        next_url = page.get("next")
    tracks = [_deezer_track(t, cover) for t in items]
    return SourceCollection("deezer", kind, data.get("title") or "Deezer", tracks,
                            data.get("nb_tracks") or len(tracks))


# ---------------------------------------------------------------- YouTube, SoundCloud etc. (yt-dlp)

def _ytdlp(url: str) -> SourceCollection:
    opts = _base_opts() | {"extract_flat": "in_playlist", "skip_download": True, "noplaylist": False}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except (DownloadError, ExtractorError) as exc:
        raise DownloadFailed(friendly_error(exc)) from exc
    if not info:
        raise DownloadFailed("err_nothing")

    if info.get("_type") not in ("playlist", "multi_video"):
        link = info.get("webpage_url") or url
        track = SourceTrack(title=info.get("title") or "", artist=info.get("uploader") or "",
                            duration=info.get("duration"), source_url=link, direct_url=link)
        return SourceCollection("ytdlp", "track", track.title, [track], 1)

    tracks = []
    for e in info.get("entries") or []:
        if len(tracks) >= config.IMPORT_MAX:
            break
        link = e and (e.get("webpage_url") or e.get("url"))
        if link:
            tracks.append(SourceTrack(title=e.get("title") or "", artist=e.get("uploader") or e.get("channel") or "",
                                      duration=e.get("duration"), source_url=link, direct_url=link))
    return SourceCollection("ytdlp", "playlist", info.get("title") or "Playlist", tracks,
                            info.get("playlist_count") or len(tracks))


# ---------------------------------------------------------------- punctul de intrare

def fetch(url: str) -> SourceCollection:
    url = _follow_short_link(url.strip())
    platform = detect(url)
    try:
        collection = {
            "spotify": _spotify, "apple": _apple, "yandex": _yandex, "deezer": _deezer,
        }.get(platform, _ytdlp)(url)
    except DownloadFailed:
        raise
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as exc:
        raise DownloadFailed("import_failed") from exc
    if not collection.tracks:
        raise DownloadFailed("import_empty")
    collection.total = max(collection.total, len(collection.tracks))
    collection.tracks = collection.tracks[: config.IMPORT_MAX]
    return collection


# ---------------------------------------------------------------- căutarea pe YouTube

_BAD_WORDS = ("live", "cover", "karaoke", "instrumental", "remix", "sped up", "speed up", "slowed",
              "nightcore", "8d", "reverb", "1 hour", "10 hours", "bass boosted", "reaction", "tutorial",
              "минус", "кавер", "концерт", "live версия")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^\w]+", " ", text).strip()


def _clean_title(title: str) -> str:
    """„Song (feat. X) [From Y]” → „Song”, dar păstrăm Remix/Live/Acoustic etc."""
    def keep(m):
        inner = m.group(0).lower()
        return m.group(0) if any(w in inner for w in ("remix", "live", "acoustic", "version", "edit", "mix")) else ""
    cleaned = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", keep, title).strip(" -")
    return cleaned or title


def build_query(track: SourceTrack) -> str:
    artists = [a.strip() for a in re.split(r",|&| feat\.? | ft\.? ", track.artist) if a.strip()][:2]
    return f"{' '.join(artists)} {_clean_title(track.title)}".strip()


def _score(track: SourceTrack, entry: dict) -> float:
    title = _norm(entry.get("title") or "")
    channel = _norm(entry.get("channel") or entry.get("uploader") or "")
    want_title = _norm(_clean_title(track.title))
    first_artist = _norm(re.split(r",|&", track.artist)[0]) if track.artist else ""

    score = 0.0
    if (entry.get("channel") or entry.get("uploader") or "").endswith(" - Topic"):
        score += 3                                   # piesa oficială de studio (YouTube Music)
    score += 4 * SequenceMatcher(None, want_title, title.replace(first_artist, "").strip()).ratio()
    if want_title and want_title in title:
        score += 2
    if first_artist and (first_artist in title or first_artist in channel):
        score += 2
    if first_artist and first_artist in channel:
        score += 1.5                                 # canalul oficial al artistului

    original = _norm(track.title)
    for word in _BAD_WORDS:
        if f" {word} " in f" {title} " and f" {word} " not in f" {original} ":
            score -= 4

    dur = entry.get("duration")
    if track.duration and dur:
        diff = abs(track.duration - dur)
        score += 3 if diff <= 3 else 2 if diff <= 10 else 0 if diff <= 30 else -4
    if "official audio" in title or "audio" in title:
        score += 0.5
    return score


# ---------------------------------------------------------------- căutare liberă (ca în Spotify)

_JUNK_RE = re.compile(
    r"\s*[\(\[][^\)\]]*(official|video|lyric|audio|visuali[sz]er|versuri|клип|текст|премьера|hd|4k|mv|m/v)[^\)\]]*[\)\]]",
    re.IGNORECASE,
)
_search_cache: dict[str, tuple[float, list[dict]]] = {}


def _split_artist(title: str, channel: str) -> tuple[str, str]:
    """(artist, titlu) dintr-un rezultat YouTube."""
    clean = _JUNK_RE.sub("", title.split(" | ")[0]).strip()
    if channel.endswith(" - Topic"):
        return channel[: -len(" - Topic")], clean
    chan = _norm(re.sub(r"\s*(VEVO|Official)$", "", channel, flags=re.IGNORECASE))
    for sep in (" - ", " – ", " — "):
        if sep in clean:
            artist, name = (x.strip() for x in clean.split(sep, 1))
            # „Numb – Linkin Park” pe canalul Linkin Park → ordinea e Titlu – Artist
            if chan and chan in _norm(name) and chan not in _norm(artist):
                artist, name = name, artist
            return artist, name
    return re.sub(r"\s*(VEVO|Official)$", "", channel, flags=re.IGNORECASE).strip(), clean


def search_youtube(query: str, limit: int = 12) -> list[dict]:
    """Rezultatele de pe YouTube pentru o căutare liberă (piese, nu transmisiuni sau mixuri de ore)."""
    key = f"{limit}:{query.strip().casefold()}"
    hit = _search_cache.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    opts = _base_opts() | {"extract_flat": "in_playlist", "skip_download": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch{limit + 6}:{query}", download=False)
    except (DownloadError, ExtractorError):
        return []
    results = []
    for e in (info or {}).get("entries") or []:
        dur = e and e.get("duration")
        if not e or not e.get("id") or not dur or dur < 30 or dur > 20 * 60:
            continue
        artist, title = _split_artist(e.get("title") or "", e.get("channel") or e.get("uploader") or "")
        results.append({
            "yt_id": e["id"],
            "url": f"https://www.youtube.com/watch?v={e['id']}",
            "title": title or e.get("title") or "",
            "artist": artist,
            "duration": int(dur),
            "thumb": f"https://i.ytimg.com/vi/{e['id']}/mqdefault.jpg",
        })
        if len(results) >= limit:
            break
    _search_cache[key] = (time.time(), results)
    if len(_search_cache) > 300:
        _search_cache.pop(next(iter(_search_cache)))
    return results


def radio(yt_id: str, limit: int = 20) -> list[dict]:
    """Piese asemănătoare cu o piesă YouTube: mixul „up next” al YouTube Music (list=RD<id>).

    Întoarce rezultate în același format ca search_youtube (fără piesa de la care pornim).
    """
    opts = _base_opts() | {"extract_flat": "in_playlist", "skip_download": True, "noplaylist": False,
                           "playlistend": limit + 10}
    info = None
    for url in (f"https://music.youtube.com/watch?v={yt_id}&list=RD{yt_id}",
                f"https://www.youtube.com/watch?v={yt_id}&list=RD{yt_id}"):
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
            if info and info.get("entries"):
                break
        except (DownloadError, ExtractorError) as exc:
            log.info("Radio %s: %s", url, exc)
    results, seen = [], {yt_id}
    for e in (info or {}).get("entries") or []:
        dur = e and e.get("duration")
        if not e or not e.get("id") or e["id"] in seen or not dur or dur < 30 or dur > 20 * 60:
            continue
        seen.add(e["id"])
        artist, title = _split_artist(e.get("title") or "", e.get("channel") or e.get("uploader") or "")
        results.append({
            "yt_id": e["id"], "url": f"https://www.youtube.com/watch?v={e['id']}",
            "title": title or e.get("title") or "", "artist": artist, "duration": int(dur),
            "thumb": f"https://i.ytimg.com/vi/{e['id']}/mqdefault.jpg",
        })
        if len(results) >= limit:
            break
    return results


def _queries(track: SourceTrack) -> list[str]:
    """Mai multe formulări ale căutării: YouTube întoarce uneori 0 rezultate pentru o combinație
    de cuvinte (ex. „N1NT3ND0 Олина попа”), dar găsește piesa cu „Artist - Titlu” sau doar titlul."""
    artists = [a.strip() for a in re.split(r",|&| feat\.? | ft\.? ", track.artist) if a.strip()]
    title = _clean_title(track.title)
    queries = [build_query(track)]
    if artists:
        queries += [f"{artists[0]} - {title}", f"{title} {artists[0]}"]
    queries.append(title)
    return list(dict.fromkeys(q for q in queries if q.strip()))


GOOD_SCORE = 7     # potrivire sigură: nu mai încercăm alte formulări
MIN_SCORE = 2      # sub asta considerăm că nu am găsit piesa


def find_on_youtube(track: SourceTrack) -> str | None:
    """Linkul YouTube care se potrivește cel mai bine cu piesa, sau None."""
    opts = _base_opts() | {"extract_flat": "in_playlist", "skip_download": True}
    best, best_score = None, float("-inf")
    with yt_dlp.YoutubeDL(opts) as ydl:
        for query in _queries(track):
            try:
                info = ydl.extract_info(f"ytsearch8:{query}", download=False)
            except (DownloadError, ExtractorError):
                continue
            for entry in (info or {}).get("entries") or []:
                if entry and entry.get("id"):
                    score = _score(track, entry)
                    if score > best_score:
                        best, best_score = entry, score
            if best_score >= GOOD_SCORE:
                break
    if best is None or best_score < MIN_SCORE:
        log.info("Negăsită pe YouTube: %s - %s (cel mai bun scor %.1f)", track.artist, track.title, best_score)
        return None
    return f"https://www.youtube.com/watch?v={best['id']}"
