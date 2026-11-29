#!/usr/bin/env bash
# Botul în Docker: cod nou → imagine nouă → teste în imaginea nouă → abia apoi înlocuirea containerului.
#   bash deploy/docker-update.sh                     # cod din remote-ul git
#   bash deploy/docker-update.sh ~/musicbot.bundle   # cod adus de pe PC (pack_for_server.ps1 -CodeOnly)
#   bash deploy/docker-update.sh --no-code           # doar reconstruire (ex. imagini de bază noi)
# yt-dlp NU are nevoie de asta: /update din Telegram îl actualizează pe volum, fără imagine nouă.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
SRC="${1:-}"

if [ "$SRC" = "--no-code" ]; then
    echo "==> Codul rămâne neschimbat"
elif [ -n "$SRC" ]; then
    echo "==> Cod nou din $SRC"
    git pull --ff-only "$SRC" main
else
    echo "==> Cod nou (git pull)"
    git pull --ff-only
fi

mkdir -p data
echo "==> Imaginea nouă"
docker compose build --pull

echo "==> Teste în imaginea nouă (containerul vechi rulează în continuare)"
if ! docker compose run --rm --no-deps --entrypoint python bot -m pytest -q -p no:cacheprovider; then
    echo "[EROARE] Testele au eșuat — containerul vechi rămâne pornit."
    exit 1
fi

echo "==> Înlocuiesc containerul"
docker compose up -d
sleep 10
docker compose ps
docker compose logs --tail 15 bot
