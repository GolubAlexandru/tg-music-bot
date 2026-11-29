#!/bin/sh
# Pornirea containerului: pregătește /data, aplică un yt-dlp pregătit de /update, pornește botul.
# Codul de ieșire al botului ajunge la Docker: 4 = repornire după /update (restart: unless-stopped).
set -eu

mkdir -p "$DATA_DIR" "$TMPDIR" "$XDG_CACHE_HOME"
# descărcări rămase de la o oprire bruscă
find "$TMPDIR" -maxdepth 1 -name 'tgmusic_*' -mmin +60 -exec rm -rf {} + 2>/dev/null || true

python -m ytdlp_overlay
exec python bot.py
