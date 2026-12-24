# Rezonance — bot de muzică pentru Telegram

[![Încearcă botul în Telegram](https://img.shields.io/badge/Telegram-@RezonanceAbot-26A5E4?logo=telegram&logoColor=white)](https://t.me/RezonanceAbot?start=github)

**▶️ Încearcă-l:** [t.me/RezonanceAbot](https://t.me/RezonanceAbot?start=github)

Trimite-i un link de pe YouTube, YouTube Music sau SoundCloud și primești melodia direct în chat.
Din meniu deschizi playerul (Telegram Mini App), cu biblioteca ta, playlisturile și redarea în fundal.

## Ce face

- **Descărcare din linkuri**: păstrează calitatea originală când se poate (MP3 / AAC) și alege bitrate-ul
  potrivit ca piesa să încapă în limita Telegram.
- **Recunoaștere ca Shazam**: trimiți un mesaj vocal sau un clip și botul găsește piesa.
- **Import de playlisturi** din Spotify, Apple Music, Yandex, Deezer și YouTube, cu sincronizare zilnică.
- **Player web (Mini App)**: căutare, favorite, coadă, versuri sincronizate, radio cu piese asemănătoare,
  11 teme, statistici pe lună și an. Funcționează și în browser, cu ecranul blocat.
- **Aspect adaptat** pentru telefon, tabletă și PC (pe PC: meniu lateral și scurtături de tastatură).
- **Rezumat lunar și anual** cu topul pieselor și al artiștilor.
- **Invitații, raportare de bug-uri și propuneri** direct din bot; interfață în română, engleză și rusă.

## Tehnologii

Python · aiogram 3 · aiohttp · SQLite · yt-dlp · ffmpeg · HTML/CSS/JS (Mini App) · Docker · pytest

## Rulare locală

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
cp .env.example .env                           # completează BOT_TOKEN și ALLOWED_USER_IDS
python bot.py
```

Ai nevoie de **ffmpeg** în PATH. Varianta cu Docker: `docker compose up -d`.

## Teste

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Testele folosesc o bază temporară și nu ating Telegram sau rețeaua.
