"""Descărcare cu yt-dlp + conversie în MP3 cu ffmpeg.

Funcțiile de aici sunt blocante; botul le rulează prin asyncio.to_thread.
Sunetul nu este filtrat/modificat în niciun fel: se ia cel mai bun stream audio
din linkul primit și se codează direct în MP3 (fără normalizare, fără efecte).
"""

import itertools
import logging
import os
import re
import subprocess
from dataclasses import dataclass

import yt_dlp
from yt_dlp.utils import DownloadError, ExtractorError

import config
from i18n import t

log = logging.getLogger("music_bot.downloader")

MAX_PLAYLIST_ITEMS = 25
# Bitrate-urile MP3 permise, de la cel preferat (192) în jos; sub 96 kbps nu coborâm.
MP3_BITRATES = (192, 160, 128, 112, 96)
# Limita Telegram pentru boți e 50 MB; lăsăm puțin loc pentru overhead-ul upload-ului.
MAX_FILE_BYTES = 50 * 1024 * 1024 - 256 * 1024
# Stream-uri care se pot trimite fără reconversie (doar reîmpachetate): codec → extensie.
COPY_TARGETS = {"aac": ".m4a", "mp3": ".mp3"}


class DownloadFailed(Exception):
    """Eroare cu un mesaj prietenos (cheie de traducere din i18n + parametri)."""

    def __init__(self, key: str, **params):
        super().__init__(key)
        self.key = key
        self.params = params

    def user_message(self, lang: str | None) -> str:
        return t(lang, self.key, **self.params)


@dataclass
class LinkInfo:
    is_playlist: bool
    webpage_url: str | None = None      # pentru o melodie
    playlist_title: str | None = None
    entries: list[str] | None = None    # pentru playlist: linkurile melodiilor (max 25)
    total_entries: int | None = None


@dataclass
class Track:
    path: str
    filename: str
    title: str
    artist: str
    duration: int | None
    webpage_url: str | None
    bitrate: int
    thumbnail: str | None = None


def _base_opts() -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,   # un link „video + playlist” = doar videoclipul
        "socket_timeout": 30,
        "retries": 3,
    }
    if config.COOKIES_FILE:
        opts["cookiefile"] = config.COOKIES_FILE
    return opts


def friendly_error(exc: Exception) -> str:
    """Cheia de traducere (i18n) potrivită pentru o eroare yt-dlp."""
    msg = str(exc).lower()
    if any(s in msg for s in ("confirm your age", "age-restricted", "age restricted",
                              "inappropriate for some users", "age verification")):
        return "err_age"
    if "not a bot" in msg:
        return "err_bot"
    if "private" in msg:
        return "err_private"
    # „available in your country” prinde și „not available in your country”, și mesajul real al
    # yt-dlp: „The uploader has not made this video available in your country”.
    if any(s in msg for s in ("available in your country", "geo restrict", "geo-restrict")):
        log.debug("[FIX] friendly_error: restricție geografică → err_geo (%s)", msg[:120])
        return "err_geo"
    if any(s in msg for s in ("unsupported url", "is not a valid url", "no suitable extractor")):
        return "err_invalid"
    if any(s in msg for s in ("unavailable", "not available", "has been removed", "does not exist",
                              "http error 404", "terminated", "copyright")):
        return "err_unavailable"
    if any(s in msg for s in ("live event", "is live", "premiere")):
        return "err_live"
    if any(s in msg for s in ("timed out", "connection", "network")):
        return "err_network"
    return "err_generic"


def resolve(url: str) -> LinkInfo:
    """Află dacă linkul e o melodie sau un playlist, fără să descarce nimic."""
    opts = _base_opts() | {"extract_flat": "in_playlist", "skip_download": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except (DownloadError, ExtractorError) as exc:
        raise DownloadFailed(friendly_error(exc)) from exc
    if not info:
        raise DownloadFailed("err_nothing")

    if info.get("_type") in ("playlist", "multi_video"):
        urls = []
        for entry in itertools.islice(info.get("entries") or [], MAX_PLAYLIST_ITEMS):
            if entry and (entry.get("url") or entry.get("webpage_url")):
                urls.append(entry.get("webpage_url") or entry["url"])
        if not urls:
            raise DownloadFailed("err_playlist_empty")
        return LinkInfo(
            is_playlist=True,
            playlist_title=info.get("title"),
            entries=urls,
            total_entries=info.get("playlist_count"),
        )

    return LinkInfo(is_playlist=False, webpage_url=info.get("webpage_url"))


def _metadata(info: dict) -> tuple[str, str]:
    title = info.get("track") or info.get("title") or "Necunoscut"
    artists = info.get("artists")
    artist = info.get("artist") or (artists[0] if artists else None) or info.get("creator")

    # Pe YouTube obișnuit titlul e de multe ori „Artist - Titlu”.
    if not artist:
        raw = info.get("title") or ""
        if not info.get("track") and " - " in raw:
            artist, title = (part.strip() for part in raw.split(" - ", 1))
        else:
            artist = info.get("uploader") or info.get("channel") or "Necunoscut"

    artist = re.sub(r"\s*-\s*Topic$", "", artist).strip() or "Necunoscut"
    return title.strip() or "Necunoscut", artist


def _safe_filename(text: str) -> str:
    text = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", text)
    return re.sub(r"\s+", " ", text).strip()[:120] or "melodie"


def _ffmpeg(args: list[str]) -> None:
    cmd = [config.FFMPEG_PATH, "-hide_banner", "-loglevel", "error", "-y", *args]
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        subprocess.run(cmd, check=True, capture_output=True, creationflags=flags)
    except FileNotFoundError as exc:
        raise DownloadFailed("err_ffmpeg") from exc
    except subprocess.CalledProcessError as exc:
        raise DownloadFailed("err_convert") from exc


def _tags(title: str, artist: str) -> list[str]:
    return ["-map_metadata", "-1", "-metadata", f"title={title}", "-metadata", f"artist={artist}"]


def _to_mp3(src: str, dst: str, kbps: int, title: str, artist: str) -> None:
    _ffmpeg(["-i", src, "-map", "0:a:0", "-vn", "-c:a", "libmp3lame", "-b:a", f"{kbps}k",
             *_tags(title, artist), "-id3v2_version", "3", dst])


def _remux(src: str, dst: str, title: str, artist: str) -> None:
    """Același sunet, alt „ambalaj”: -c:a copy (fără nicio reconversie), doar cu metadate noi."""
    extra = ["-id3v2_version", "3"] if dst.endswith(".mp3") else ["-movflags", "+faststart"]
    _ffmpeg(["-i", src, "-map", "0:a:0", "-vn", "-c:a", "copy", *_tags(title, artist), *extra, dst])


def _copy_target(info: dict) -> str | None:
    """Extensia în care stream-ul descărcat poate fi doar reîmpachetat (.m4a / .mp3), sau None."""
    req = (info.get("requested_downloads") or [{}])[0]
    acodec = (req.get("acodec") or info.get("acodec") or "").lower()
    ext = (req.get("ext") or info.get("ext") or "").lower()
    if acodec.startswith("mp4a") or acodec == "aac":
        return COPY_TARGETS["aac"]
    if acodec in ("mp3", "mp3float") or (acodec in ("", "none") and ext == "mp3"):
        return COPY_TARGETS["mp3"]
    return None


def estimated_bytes(kbps: int, duration: float) -> float:
    """Mărimea aproximativă a unui MP3 CBR (+3 % și 128 KB pentru cadre, etichete și antet)."""
    return kbps * 1000 / 8 * duration * 1.03 + 128 * 1024


def choose_bitrate(duration: float | None) -> int | None:
    """192 kbps dacă încape sub limită; altfel cel mai mare bitrate care încape (min 96). None = nu încape."""
    if not duration:
        return MP3_BITRATES[0]
    return next((k for k in MP3_BITRATES if estimated_bytes(k, duration) <= MAX_FILE_BYTES), None)


def _max_duration() -> int:
    """Cea mai lungă durată (secunde) care mai încape sub limită la bitrate-ul minim."""
    low, high = 0, 24 * 3600
    while low < high:
        mid = (low + high + 1) // 2
        if choose_bitrate(mid) is not None:
            low = mid
        else:
            high = mid - 1
    return low


MAX_DURATION_SECONDS = _max_duration()   # ~70 min la 96 kbps


def check_downloadable(meta: dict, title: str | None = None, artist: str | None = None) -> None:
    """Respinge, înainte de descărcare, live-urile și piesele care oricum n-ar încăpea în 50 MB."""
    if meta.get("is_live") or meta.get("live_status") in ("is_live", "is_upcoming"):
        log.info("Respinsă înainte de descărcare (live): %s", meta.get("webpage_url") or meta.get("id"))
        raise DownloadFailed("err_live")
    duration = meta.get("duration")
    if duration and choose_bitrate(duration) is None:
        meta_title, meta_artist = _metadata(meta)
        name = f"{artist or meta_artist} - {title or meta_title}"
        log.info("Respinsă înainte de descărcare: %s (%ss > %ss)", name, int(duration), MAX_DURATION_SECONDS)
        raise DownloadFailed("err_too_big", name=name, kbps=MP3_BITRATES[-1],
                             size=f"{estimated_bytes(MP3_BITRATES[-1], duration) / 1024 / 1024:.1f}")


def download(url: str, workdir: str, title: str | None = None, artist: str | None = None) -> Track:
    """Descarcă doar audio și îl pregătește pentru Telegram (max 50 MB).

    - AAC (m4a) sau MP3 → reîmpachetat cu -c:a copy, fără nicio pierdere și fără reconversie;
    - opus/webm/altele → MP3: 192 kbps dacă încape, altfel direct bitrate-ul calculat din durată.

    `title`/`artist` suprascriu metadatele (ex. la import din Spotify, unde numele sunt mai curate).
    """
    opts = _base_opts() | {
        "format": "bestaudio/best",
        "outtmpl": os.path.join(workdir, "source.%(ext)s"),
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            # Întâi doar metadatele: o piesă prea lungă sau un live e respins înainte de descărcare.
            meta = ydl.extract_info(url, download=False)
            if not meta:
                raise DownloadFailed("err_no_audio")
            check_downloadable(meta, title, artist)
            # Ca la „--load-info-json” din yt-dlp: aceleași metadate, fără a doua extragere.
            info = ydl.process_ie_result(ydl.sanitize_info(meta, remove_private_keys=True), download=True)
    except (DownloadError, ExtractorError) as exc:
        raise DownloadFailed(friendly_error(exc)) from exc

    if not info or not info.get("requested_downloads"):
        raise DownloadFailed("err_no_audio")
    src = info["requested_downloads"][0]["filepath"]

    meta_title, meta_artist = _metadata(info)
    title, artist = title or meta_title, artist or meta_artist
    duration = int(info["duration"]) if info.get("duration") else None
    base = _safe_filename(f"{artist} - {title}")
    name = f"{artist} - {title}"

    def track(path: str, ext: str, kbps: int) -> Track:
        return Track(path, base + ext, title, artist, duration, info.get("webpage_url"), kbps, info.get("thumbnail"))

    # 1) fără reconversie, dacă se poate
    ext = _copy_target(info)
    if ext:
        dst = os.path.join(workdir, "audio" + ext)
        try:
            _remux(src, dst, title, artist)
            if os.path.getsize(dst) <= MAX_FILE_BYTES:
                return track(dst, ext, int(info.get("abr") or 0))
            os.remove(dst)            # prea mare → MP3 cu bitrate mai mic, mai jos
        except DownloadFailed:
            pass                      # ambalaj neobișnuit → convertim normal

    # 2) MP3, cu bitrate-ul ales din prima după durată
    kbps = choose_bitrate(duration)
    if kbps is None:
        raise DownloadFailed("err_too_big", name=name, kbps=MP3_BITRATES[-1],
                             size=f"{estimated_bytes(MP3_BITRATES[-1], duration) / 1024 / 1024:.1f}")
    dst = os.path.join(workdir, f"audio_{kbps}.mp3")
    _to_mp3(src, dst, kbps, title, artist)
    size = os.path.getsize(dst)
    if size <= MAX_FILE_BYTES:
        return track(dst, ".mp3", kbps)

    # Rar: durata lipsea sau estimarea a greșit → o singură încercare cu bitrate-ul care chiar încape.
    os.remove(dst)
    fits = int(kbps * MAX_FILE_BYTES / size)
    lower = next((k for k in MP3_BITRATES if k < kbps and k <= fits), None)
    if lower:
        dst = os.path.join(workdir, f"audio_{lower}.mp3")
        _to_mp3(src, dst, lower, title, artist)
        size = os.path.getsize(dst)
        if size <= MAX_FILE_BYTES:
            return track(dst, ".mp3", lower)
        os.remove(dst)
    raise DownloadFailed("err_too_big", name=name, kbps=lower or kbps, size=f"{size / 1024 / 1024:.1f}")
