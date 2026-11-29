#!/usr/bin/env bash
# Instalează botul pe un server Ubuntu 22.04/24.04 (ex. Oracle Cloud Always Free) și îl pornește
# ca serviciu systemd. Mini App primește HTTPS fix prin Caddy + un subdomeniu gratuit DuckDNS.
#
# Rulează din folderul botului (unde e bot.py), ca utilizator obișnuit cu sudo:
#   DOMAIN=numele-tau.duckdns.org DUCKDNS_TOKEN=xxxx bash deploy/install.sh
# DOMAIN și DUCKDNS_TOKEN sunt opționale: fără DOMAIN, Mini App folosește tunelul Cloudflare
# gratuit (link nou la fiecare pornire). Scriptul poate fi rulat de mai multe ori fără probleme.
set -euo pipefail

BOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BOT_USER="$(id -un)"
SERVICE=musicbot
PY_VERSION=3.14
DOMAIN="${DOMAIN:-}"
DUCKDNS_TOKEN="${DUCKDNS_TOKEN:-}"

say() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m[ATENTIE] %s\033[0m\n' "$*"; }

[ -f "$BOT_DIR/bot.py" ] || { echo "Nu găsesc bot.py în $BOT_DIR"; exit 1; }
[ "$BOT_USER" != root ] || { echo "Rulează ca utilizator obișnuit (ex. ubuntu), nu ca root."; exit 1; }

say "Pachete de sistem (ffmpeg, git, curl, unzip, sqlite3)"
sudo apt-get update -y
sudo apt-get install -y ffmpeg git curl unzip sqlite3 ca-certificates

say "uv + Python $PY_VERSION"
if ! command -v uv >/dev/null && [ ! -x "$HOME/.local/bin/uv" ]; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$HOME/.local/bin:$HOME/.deno/bin:$PATH"
uv python install "$PY_VERSION"

say "Mediul Python (.venv) și dependențele"
cd "$BOT_DIR"
if [ ! -x .venv/bin/python ]; then
    uv venv --seed --python "$PY_VERSION" .venv     # --seed: include pip (pentru actualizări yt-dlp)
fi
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

say "deno (runtime JavaScript recomandat de yt-dlp pentru YouTube)"
if ! command -v deno >/dev/null; then
    curl -fsSL https://deno.land/install.sh | sh -s -- -y --no-modify-path
fi
sudo ln -sf "$HOME/.deno/bin/deno" /usr/local/bin/deno

say "Fișierele botului"
[ -f .env ] || { cp .env.example .env; warn ".env nu exista — l-am creat din .env.example. Completează-l!"; }
if grep -qE '^[A-Z_]+=[A-Za-z]:\\' .env; then
    warn "În .env sunt căi de Windows (ex. C:\\...). Șterge-le sau pune căi de Linux (FFMPEG_PATH, COOKIES_FILE, DB_PATH)."
fi
[ -f songs.db ] || warn "Nu există songs.db — botul pornește cu o bibliotecă goală."
mkdir -p logs backups cache

if [ -n "$DOMAIN" ]; then
    say "WEBAPP_URL=https://$DOMAIN în .env"
    if grep -q '^WEBAPP_URL=' .env; then
        sed -i "s|^WEBAPP_URL=.*|WEBAPP_URL=https://$DOMAIN|" .env
    else
        echo "WEBAPP_URL=https://$DOMAIN" >> .env
    fi

    if [ -n "$DUCKDNS_TOKEN" ]; then
        say "DuckDNS: subdomeniul arată spre IP-ul serverului (actualizare la 5 minute)"
        SUB="${DOMAIN%.duckdns.org}"
        UPDATER=/usr/local/bin/duckdns-update
        sudo tee "$UPDATER" >/dev/null <<EOF
#!/bin/sh
curl -fsS "https://www.duckdns.org/update?domains=$SUB&token=$DUCKDNS_TOKEN&ip=" -o /dev/null
EOF
        sudo chmod 700 "$UPDATER"
        echo "*/5 * * * * root $UPDATER" | sudo tee /etc/cron.d/duckdns >/dev/null
        sudo "$UPDATER" && echo "DuckDNS actualizat."
    fi

    say "Caddy (HTTPS automat cu Let's Encrypt) → 127.0.0.1:WEBAPP_PORT"
    sudo apt-get install -y caddy
    PORT="$(grep -E '^WEBAPP_PORT=[0-9]+' .env | cut -d= -f2)"
    PORT="${PORT:-8080}"
    sudo tee /etc/caddy/Caddyfile >/dev/null <<EOF
$DOMAIN {
    encode gzip
    reverse_proxy 127.0.0.1:$PORT {
        flush_interval -1
    }
}
EOF
    sudo systemctl enable caddy
    sudo systemctl restart caddy

    say "Firewall: deschid porturile 80 și 443"
    # Imaginile Ubuntu de la Oracle au reguli iptables care blochează tot în afară de SSH.
    for p in 80 443; do
        sudo iptables -C INPUT -p tcp --dport "$p" -j ACCEPT 2>/dev/null \
            || sudo iptables -I INPUT 1 -p tcp --dport "$p" -j ACCEPT
    done
    if command -v netfilter-persistent >/dev/null; then sudo netfilter-persistent save; fi
    if command -v ufw >/dev/null && sudo ufw status | grep -q active; then
        sudo ufw allow 80/tcp; sudo ufw allow 443/tcp
    fi
else
    warn "Fără DOMAIN: Mini App va folosi tunelul Cloudflare gratuit (instalez cloudflared)."
    if ! command -v cloudflared >/dev/null; then
        ARCH="$(dpkg --print-architecture)"
        curl -fsSL -o /tmp/cloudflared.deb \
            "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$ARCH.deb"
        sudo dpkg -i /tmp/cloudflared.deb
    fi
fi

say "Teste"
if [ -f requirements-dev.txt ]; then
    .venv/bin/python -m pip install -r requirements-dev.txt
    .venv/bin/python -m pytest -q || warn "Unele teste au eșuat — verifică înainte să te bazezi pe bot."
fi

say "Serviciul systemd $SERVICE"
sed -e "s|@BOT_DIR@|$BOT_DIR|g" -e "s|@BOT_USER@|$BOT_USER|g" deploy/musicbot.service \
    | sudo tee /etc/systemd/system/$SERVICE.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable $SERVICE
sudo systemctl restart $SERVICE
sleep 5
sudo systemctl --no-pager status $SERVICE | head -n 15 || true

say "Gata"
echo "Jurnal live:     journalctl -u $SERVICE -f     (sau: tail -f $BOT_DIR/logs/bot.log)"
echo "Repornire:       sudo systemctl restart $SERVICE"
echo "Actualizare:     bash deploy/update.sh"
[ -n "$DOMAIN" ] && echo "Mini App:        https://$DOMAIN/"
echo "NU uita să oprești botul de pe PC (două copii își fură mesajele)."
