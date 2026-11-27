"""Culoarea dominantă a unei coperte (pentru fundalul playerului din aplicație).

Imaginea e descărcată mic și decodată cu ffmpeg (deja necesar pentru MP3), redusă la 24×24 pixeli;
culoarea e media ponderată a pixelilor, în care contează mai mult pixelii colorați (saturați) și
nu contează aproape deloc cei aproape negri / albi (benzi negre, fundaluri albe).

Funcțiile sunt blocante — se rulează prin asyncio.to_thread.
"""

import logging
import os
import subprocess

import requests

import config

log = logging.getLogger("music_bot.colors")

SIZE = 24
MAX_IMAGE_BYTES = 3 * 1024 * 1024
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36"}


def _pixels(image: bytes) -> bytes | None:
    cmd = [config.FFMPEG_PATH, "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
           "-vf", f"scale={SIZE}:{SIZE}:flags=area", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        out = subprocess.run(cmd, input=image, capture_output=True, timeout=20, creationflags=flags).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out if len(out) == SIZE * SIZE * 3 else None


def average_color(rgb: bytes) -> str:
    """Media ponderată (hex „#rrggbb”) a pixelilor RGB."""
    total = r_sum = g_sum = b_sum = 0.0
    plain = [0, 0, 0]
    for i in range(0, len(rgb), 3):
        r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
        plain[0] += r; plain[1] += g; plain[2] += b
        hi, lo = max(r, g, b), min(r, g, b)
        if hi < 28 or lo > 232:          # aproape negru / aproape alb
            continue
        weight = 0.15 + (hi - lo) / hi   # pixelii saturați contează mai mult
        total += weight
        r_sum += r * weight; g_sum += g * weight; b_sum += b * weight
    if total < 1:                        # imagine aproape alb-negru → media simplă
        n = len(rgb) // 3
        r_sum, g_sum, b_sum, total = plain[0], plain[1], plain[2], n
    return "#{:02x}{:02x}{:02x}".format(*(round(v / total) for v in (r_sum, g_sum, b_sum)))


def dominant_color(url: str | None) -> str | None:
    """Culoarea copertei de la `url`, sau None dacă imaginea nu poate fi luată / citită."""
    if not url or not config.FFMPEG_PATH:
        return None
    try:
        r = requests.get(url, headers=HEADERS, timeout=15, stream=True)
        r.raise_for_status()
        image = r.raw.read(MAX_IMAGE_BYTES, decode_content=True)
    except (requests.RequestException, OSError) as exc:
        log.info("Copertă indisponibilă %s: %s", url, exc)
        return None
    rgb = _pixels(image)
    return average_color(rgb) if rgb else None
