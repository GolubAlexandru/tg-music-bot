"""links.py și formatting.py (funcțiile pure mutate din bot.py)."""

from types import SimpleNamespace

import pytest

import formatting as fmt
import links


# ---------------------------------------------------------------- links

@pytest.mark.parametrize("url, canonical", [
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ("https://youtube.com/watch?feature=share&v=dQw4w9WgXcQ", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ("https://music.youtube.com/watch?v=dQw4w9WgXcQ&si=abc", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ("https://m.youtube.com/shorts/dQw4w9WgXcQ", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ("https://youtu.be/dQw4w9WgXcQ?t=10", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ("https://soundcloud.com/artist-name/track-name", "https://soundcloud.com/artist-name/track-name"),
    ("https://m.soundcloud.com/artist/track?si=1", "https://soundcloud.com/artist/track"),
])
def test_single_track_url(url, canonical):
    assert links.single_track_url(url) == canonical


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL123",     # video + playlist
    "https://www.youtube.com/playlist?list=PL123",
    "https://soundcloud.com/artist/sets/album",
    "https://soundcloud.com/discover/sets",
    "https://soundcloud.com/artist/likes",
    "https://example.com/song.mp3",
])
def test_single_track_url_rejects_non_single(url):
    assert links.single_track_url(url) is None


def test_find_url_strips_trailing_punctuation():
    assert links.find_url("asculta (https://youtu.be/dQw4w9WgXcQ).") == "https://youtu.be/dQw4w9WgXcQ"
    assert links.find_url("fara link") is None
    assert links.find_url("") is None


# ---------------------------------------------------------------- formatting

def test_song_label_truncates():
    assert fmt.song_label({"artist": "A", "title": "B"}) == "A – B"
    long = fmt.song_label({"artist": "A" * 40, "title": "B" * 40})
    assert len(long) == 60 and long.endswith("…")


def test_format_date_and_duration():
    assert fmt.format_date("2026-11-27 20:08:28") == "27.11.2026"
    assert fmt.format_date(None) == "—"
    assert fmt.fmt_duration(187) == "3:07"
    assert fmt.fmt_duration(59) == "0:59"


@pytest.mark.parametrize("tags, file_name, expected", [
    (("Title", "Band"), "whatever.mp3", ("Title", "Band")),
    ((None, None), "Artist - Song.mp3", ("Song", "Artist")),
    ((None, None), "01 - Artist – Song.flac", ("Song", "Artist")),
    ((None, None), "02. Artist — Song_Name.m4a", ("Song Name", "Artist")),
    ((None, None), "JustTitle.mp3", ("JustTitle", "Necunoscut")),
    ((None, None), None, ("Necunoscut", "Necunoscut")),
    (("  ", "Band"), "A - B.mp3", ("B", "Band")),
])
def test_audio_meta(tags, file_name, expected):
    assert fmt.audio_meta(*tags, file_name) == expected


def test_audio_meta_caps_length():
    title, artist = fmt.audio_meta("t" * 300, "a" * 300, None)
    assert len(title) == 200 and len(artist) == 200


def test_file_ext_and_audio_document():
    assert fmt.file_ext("Song.FLAC") == ".flac"
    assert fmt.file_ext("noext") == ".mp3"
    assert fmt.is_audio_document(SimpleNamespace(file_name="x.opus", mime_type=None))
    assert fmt.is_audio_document(SimpleNamespace(file_name=None, mime_type="audio/mpeg"))
    assert not fmt.is_audio_document(SimpleNamespace(file_name="doc.pdf", mime_type="application/pdf"))


# ---------------------------------------------------------------- regresie: mesaje fără document

def test_is_audio_document_handles_missing_document():
    assert fmt.is_audio_document(None) is False


@pytest.mark.parametrize("kind", ["voice", "video_note", "sticker", "photo"])
def test_audio_filter_does_not_crash_on_other_media(kind):
    """Filtrul din handlers/media.py: un vocal / sticker / poză nu e fișier audio și nu dă eroare."""
    import datetime as dt
    from aiogram import F
    from aiogram.types import Chat, Message, PhotoSize, Sticker, VideoNote, Voice

    media = {
        "voice": {"voice": Voice(file_id="v", file_unique_id="v", duration=5)},
        "video_note": {"video_note": VideoNote(file_id="n", file_unique_id="n", length=240, duration=5)},
        "sticker": {"sticker": Sticker(file_id="s", file_unique_id="s", type="regular", width=1, height=1,
                                       is_animated=False, is_video=False)},
        "photo": {"photo": [PhotoSize(file_id="p", file_unique_id="p", width=1, height=1)]},
    }[kind]
    msg = Message(message_id=1, date=dt.datetime.now(), chat=Chat(id=1, type="private"), **media)
    flt = F.audio | F.document.func(fmt.is_audio_document)
    assert not flt.resolve(msg)
