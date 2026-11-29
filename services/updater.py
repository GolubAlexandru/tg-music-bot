"""/update: actualizează yt-dlp, rulează testele și cere repornirea — sau revine la versiunea veche.

Pașii rulează ca procese separate (pip, pytest) cu același Python ca botul. Botul pornit nu se
schimbă până la repornire; dacă pip sau testele eșuează, yt-dlp revine la versiunea de dinainte și
botul NU se repornește. Testele primesc un mediu fără secrete (tokenul real nu ajunge la ele).
"""

import asyncio
import html
import json
import logging
import os
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import config
import maintenance
from runtime import db

log = logging.getLogger("music_bot.updater")

PIP_TIMEOUT = 300           # secunde
TESTS_TIMEOUT = 300
OUTPUT_TAIL = 15            # câte linii din ieșirea unui pas eșuat arătăm adminului
OUTPUT_CHARS = 2500
SECRET_ENV = ("BOT_TOKEN", "SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET")
RESTART_NOTICE_KEY = "restart_notice"

_lock = asyncio.Lock()

# run(cmd, timeout, env) → (cod de ieșire, ieșire text). Înlocuibil în teste.
Runner = Callable[[list[str], float, dict | None], Awaitable[tuple[int, str]]]
Report = Callable[[str, dict], Awaitable[None]]      # (cheie i18n, parametri)


@dataclass
class UpdateResult:
    status: str                  # busy | uptodate | failed | restart
    old: str = ""
    new: str = ""
    step: str = ""
    output: str = ""


async def run_process(cmd: list[str], timeout: float, env: dict | None = None) -> tuple[int, str]:
    proc = await asyncio.create_subprocess_exec(
        *cmd, cwd=config.BASE_DIR, env=env,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return -1, f"timeout după {int(timeout)} s"
    return proc.returncode, out.decode("utf-8", "replace")


def sanitized_env() -> dict:
    """Mediul pentru pytest: fără secrete (conftest pune oricum un token fals)."""
    env = {k: v for k, v in os.environ.items() if k not in SECRET_ENV}
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _tail(text: str) -> str:
    """Ultimele linii, scăpate pentru HTML și scurtate (un mesaj Telegram are max. 4096 de caractere)."""
    return html.escape("\n".join(text.strip().splitlines()[-OUTPUT_TAIL:])[-OUTPUT_CHARS:])


def pip_upgrade_cmd() -> list[str]:
    # only-if-needed: se actualizează doar yt-dlp, nu și dependențele lui deja instalate
    # (pe Windows un .pyd încărcat de bot ar putea fi blocat).
    return [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-U",
            "--upgrade-strategy", "only-if-needed", "yt-dlp[default]"]


def pip_pin_cmd(version: str) -> list[str]:
    return [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", f"yt-dlp[default]=={version}"]


def tests_cmd() -> list[str]:
    return [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]


async def _installed() -> str:
    return await asyncio.to_thread(maintenance.installed_ytdlp_version)


async def _rollback(run: Runner, old: str, report: Report) -> None:
    code, out = await run(pip_pin_cmd(old), PIP_TIMEOUT, None)
    if code == 0:
        log.warning("yt-dlp readus la %s", old)
        await report("update_rolled_back", {"old": old})
    else:
        log.error("Revenirea la yt-dlp %s a eșuat:\n%s", old, _tail(out))
        await report("update_rollback_failed", {"old": old})


async def run_update(report: Report, chat_id: int, run: Runner = run_process) -> UpdateResult:
    """Un singur update odată. `report` primește fiecare pas (pentru mesajul editat al adminului)."""
    if _lock.locked():
        log.info("/update cerut în timp ce rulează deja unul")
        return UpdateResult("busy")
    async with _lock:
        started = time.monotonic()
        old = await _installed()
        log.info("Actualizare yt-dlp pornită (instalat: %s)", old)
        await report("update_start", {"current": old})

        code, out = await run(pip_upgrade_cmd(), PIP_TIMEOUT, None)
        if code != 0:
            log.warning("pip install -U yt-dlp a eșuat (cod %s)", code)
            result = UpdateResult("failed", old=old, step="pip", output=_tail(out))
            await report("update_failed", {"step": "pip", "output": result.output})
            if await _installed() != old:
                await _rollback(run, old, report)
            return result

        new = await _installed()
        if new == old:
            log.info("yt-dlp e deja la zi (%s)", old)
            await report("update_uptodate", {"current": old})
            return UpdateResult("uptodate", old=old, new=new)

        await report("update_step_tests", {"old": old, "new": new})
        code, out = await run(tests_cmd(), TESTS_TIMEOUT, sanitized_env())
        if code != 0 and "No module named pytest" in out:
            log.warning("pytest lipsește; testele au fost sărite")
            await report("update_no_tests", {})
        elif code != 0:
            log.warning("Testele au eșuat cu yt-dlp %s (cod %s)", new, code)
            result = UpdateResult("failed", old=old, new=new, step="tests", output=_tail(out))
            await report("update_failed", {"step": "tests", "output": result.output})
            await _rollback(run, old, report)
            return result

        db.set_meta(RESTART_NOTICE_KEY, json.dumps({"chat_id": chat_id, "old": old, "new": new}))
        log.info("Actualizare reușită %s → %s în %.0f s; cer repornirea", old, new, time.monotonic() - started)
        await report("update_restarting", {"new": new})
        return UpdateResult("restart", old=old, new=new)
