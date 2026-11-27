"""Texte afișate: etichete de piese, date, durate și metadate pentru fișierele audio trimise."""

import logging
import re

log = logging.getLogger("music_bot.formatting")

AUDIO_EXTENSIONS = (".mp3", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wav")


def song_label(row, limit: int = 60) -> str:
    label = f"{row['artist']} – {row['title']}"
    return label if len(label) <= limit else label[:limit - 1] + "…"


def short_label(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def format_date(sql_ts: str | None) -> str:
    if not sql_ts:
        return "—"
    y, m, d = sql_ts[:10].split("-")
    return f"{d}.{m}.{y}"


def fmt_duration(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def is_audio_document(doc) -> bool:
    # Filtrul F.document.func(...) o apelează și pentru mesaje fără document (vocal, video, poză,
    # sticker), cu doc=None: fără verificarea asta, mesajul dădea eroare și nu mai ajungea la Shazam.
    if doc is None:
        log.debug("[FIX] is_audio_document: mesaj fără document → nu e fișier audio")
        return False
    name = (doc.file_name or "").lower()
    return (doc.mime_type or "").startswith("audio/") or name.endswith(AUDIO_EXTENSIONS)


def audio_meta(title: str | None, performer: str | None, file_name: str | None) -> tuple[str, str]:
    """(titlu, artist) din etichetele fișierului sau, dacă lipsesc, din numele lui („Artist - Titlu.mp3”)."""
    stem = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", file_name or "").replace("_", " ").strip()
    stem = re.sub(r"^\d{1,3}\s*[.\-–)]\s*", "", stem)            # „01 - ”, „02. ” la început
    guess_artist, guess_title = "", stem
    for sep in (" - ", " – ", " — "):
        if sep in stem:
            guess_artist, guess_title = (x.strip() for x in stem.split(sep, 1))
            break
    title = (title or "").strip() or guess_title or "Necunoscut"
    artist = (performer or "").strip() or guess_artist or "Necunoscut"
    return title[:200], artist[:200]


def file_ext(file_name: str | None) -> str:
    m = re.search(r"\.[A-Za-z0-9]{2,4}$", file_name or "")
    return m.group(0).lower() if m else ".mp3"
