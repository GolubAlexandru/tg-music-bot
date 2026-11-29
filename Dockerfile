# syntax=docker/dockerfile:1
# Botul de muzică într-o singură imagine: Python 3.14 + ffmpeg + deno (yt-dlp / YouTube) + cloudflared
# (tunelul gratuit pentru Mini App). Datele stau în volumul /data; yt-dlp actualizat de /update stă tot
# acolo (/data/ytdlp, vezi ytdlp_overlay.py), deci imaginea poate fi reconstruită fără pierderi.

FROM denoland/deno:bin-2.9.8 AS deno
FROM cloudflare/cloudflared:2026.11.2 AS cloudflared

FROM python:3.14.10-slim-trixie AS production

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
 && rm -rf /var/lib/apt/lists/*

COPY --from=deno /deno /usr/local/bin/deno
COPY --from=cloudflared /usr/local/bin/cloudflared /usr/local/bin/cloudflared

WORKDIR /app

# Dependențele întâi (strat refolosit cât timp requirements nu se schimbă). pytest e inclus:
# /update rulează testele în container înainte să accepte un yt-dlp nou.
COPY requirements.txt requirements-dev.txt ./
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements-dev.txt

COPY . .
RUN chmod 755 docker/entrypoint.sh

# Tot ce se scrie ajunge în /data (volum); rădăcina containerului e read-only (compose.yml).
ENV DATA_DIR=/data \
    YTDLP_OVERLAY=/data/ytdlp \
    PYTHONPATH=/data/ytdlp \
    TMPDIR=/data/tmp \
    XDG_CACHE_HOME=/data/.cache \
    DENO_DIR=/data/.cache/deno \
    HOME=/tmp

USER 1000:1000

# Serverul Mini App din container răspunde pe 127.0.0.1:WEBAPP_PORT (pagina nu cere autentificare).
HEALTHCHECK --interval=60s --timeout=10s --start-period=90s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/' % (os.environ.get('WEBAPP_PORT') or 8080), timeout=5)" || exit 1

ENTRYPOINT ["/app/docker/entrypoint.sh"]
