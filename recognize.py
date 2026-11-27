"""Recunoașterea unei piese dintr-un mesaj vocal / video-notă / clip, cu Shazam (shazamio).

Fișierul de la Telegram e trecut întâi prin ffmpeg (mono, opus, max RECOGNIZE_SECONDS secunde), ca
Shazam să primească mereu același format, indiferent dacă a venit ogg, mp4 sau webm.
"""

import asyncio
import logging
import os
import subprocess
from dataclasses import dataclass

import config

log = logging.getLogger("music_bot.recognize")

RECOGNIZE_SECONDS = 20

_shazam = None   # un singur client pe toată durata botului (își ține sesiunea HTTP)


@dataclass
class Recognized:
    title: str
    artist: str


def _to_clip(src: str, dst: str) -> None:
    """Primele RECOGNIZE_SECONDS secunde de sunet, mono — blocant (prin asyncio.to_thread)."""
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    subprocess.run([config.FFMPEG_PATH, "-hide_banner", "-loglevel", "error", "-y", "-i", src, "-vn",
                    "-t", str(RECOGNIZE_SECONDS), "-ac", "1", "-c:a", "libopus", "-b:a", "48k", dst],
                   check=True, capture_output=True, creationflags=flags, timeout=60)


async def recognize(path: str) -> Recognized | None:
    """Titlul și artistul piesei din fișier, sau None dacă Shazam n-o recunoaște."""
    global _shazam
    from shazamio import Shazam   # importat aici: botul pornește și fără shazamio instalat

    clip = os.path.splitext(path)[0] + "_clip.ogg"
    try:
        await asyncio.to_thread(_to_clip, path, clip)
    except (OSError, subprocess.SubprocessError) as exc:
        log.info("Nu pot pregăti clipul pentru Shazam: %s", exc)
        return None
    if _shazam is None:
        _shazam = Shazam()
    out = await _shazam.recognize(clip)
    track = (out or {}).get("track") or {}
    title, artist = (track.get("title") or "").strip(), (track.get("subtitle") or "").strip()
    return Recognized(title, artist) if title else None
