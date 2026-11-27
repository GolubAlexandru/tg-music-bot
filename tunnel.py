"""Tunel Cloudflare rapid (trycloudflare.com): dă un link HTTPS public către serverul local.

Linkul se schimbă la fiecare pornire; botul actualizează singur butonul din Telegram.
"""

import asyncio
import contextlib
import logging
import os
import re
import subprocess

log = logging.getLogger("music_bot.tunnel")

_URL_RE = re.compile(rb"https://[a-z0-9-]+\.trycloudflare\.com")


async def _drain(stream: asyncio.StreamReader) -> None:
    with contextlib.suppress(Exception):
        while await stream.readline():
            pass


async def start_quick_tunnel(cloudflared: str, port: int, timeout: float = 60) -> tuple[asyncio.subprocess.Process, str]:
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    proc = await asyncio.create_subprocess_exec(
        cloudflared, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}",
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
        **kwargs,
    )

    async def wait_for_url() -> str:
        while line := await proc.stderr.readline():
            if match := _URL_RE.search(line):
                return match.group(0).decode()
        raise RuntimeError("cloudflared s-a oprit fără să dea un link")

    try:
        url = await asyncio.wait_for(wait_for_url(), timeout)
    except BaseException:
        proc.kill()
        raise
    # cloudflared scrie continuu în stderr; îl golim ca să nu se blocheze.
    asyncio.get_running_loop().create_task(_drain(proc.stderr))
    log.info("Tunel pornit: %s", url)
    return proc, url
