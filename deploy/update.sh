#!/usr/bin/env bash
# Actualizează botul pe server: cod nou din git, yt-dlp la zi, teste, repornire.
#   bash deploy/update.sh                      # cod din remote-ul git (ex. GitHub privat)
#   bash deploy/update.sh ~/musicbot.bundle    # cod adus de pe PC (pack_for_server.ps1 -CodeOnly)
#   bash deploy/update.sh --no-code            # doar yt-dlp + repornire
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

echo "==> Dependențe + yt-dlp la zi"
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install -U "yt-dlp[default]"

echo "==> Serviciul systemd (dacă deploy/musicbot.service s-a schimbat)"
UNIT=/etc/systemd/system/musicbot.service
RENDERED="$(sed -e "s|@BOT_DIR@|$(pwd)|g" -e "s|@BOT_USER@|$(id -un)|g" deploy/musicbot.service)"
if [ -f "$UNIT" ] && [ "$RENDERED" != "$(cat "$UNIT")" ]; then
    printf '%s\n' "$RENDERED" | sudo tee "$UNIT" >/dev/null
    sudo systemctl daemon-reload
    echo "Serviciul actualizat."
fi

echo "==> Teste"
if [ -f requirements-dev.txt ]; then
    .venv/bin/python -m pip install -q -r requirements-dev.txt
    if ! .venv/bin/python -m pytest -q; then
        echo "[EROARE] Testele au eșuat — NU repornesc botul (rulează în continuare versiunea veche)."
        exit 1
    fi
fi

echo "==> Repornire"
sudo systemctl restart musicbot
sleep 5
sudo systemctl --no-pager status musicbot | head -n 10
