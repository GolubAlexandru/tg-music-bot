"""/update: actualizează yt-dlp, rulează testele și cere repornirea — sau revine la versiunea veche.

Două moduri: InPlace (Windows / systemd: pip direct în .venv) și Overlay (Docker: yt-dlp nou pe volum,
vezi ytdlp_overlay.py), ales după variabila YTDLP_OVERLAY.

Pașii rulează ca procese separate (pip, pytest) cu același Python ca botul. Botul pornit nu se
schimbă până la repornire; dacă pip sau testele eșuează, yt-dlp revine la versiunea de dinainte și
botul NU se repornește. Testele primesc un mediu fără secrete (tokenul real nu ajunge la ele).
"""

import asyncio
import html
import json
import logging
import os
import shutil
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

import config
import maintenance
import ytdlp_overlay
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


class InPlace:
    """Windows / systemd: pip actualizează yt-dlp direct în mediul botului; revenire = pip ==<veche>."""

    def install_cmd(self) -> list[str]:
        return pip_upgrade_cmd()

    async def new_version(self) -> str:
        return await _installed()

    def tests_env(self) -> dict:
        return sanitized_env()

    async def discard(self, run: Runner, old: str, report: Report, installed_changed: bool = True) -> None:
        if installed_changed:
            await _rollback(run, old, report)

    async def commit(self) -> None:
        """Nimic: noul yt-dlp e deja instalat, repornirea îl încarcă."""


class Overlay:
    """Docker: yt-dlp nou în <overlay>.new pe volum; revenire = ștergerea lui; aplicat la pornire."""

    def __init__(self, overlay: Path):
        self.overlay = overlay
        self.staging = ytdlp_overlay.staging_dir(overlay)

    def install_cmd(self) -> list[str]:
        shutil.rmtree(self.staging, ignore_errors=True)
        return [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-cache-dir",
                "--target", str(self.staging), "yt-dlp[default]"]

    async def new_version(self) -> str:
        return await asyncio.to_thread(ytdlp_overlay.version_in, self.staging) or ""

    def tests_env(self) -> dict:
        env = sanitized_env()
        env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(self.staging), env.get("PYTHONPATH", "")]))
        return env

    async def discard(self, run: Runner, old: str, report: Report, installed_changed: bool = True) -> None:
        await asyncio.to_thread(shutil.rmtree, self.staging, True)
        log.warning("yt-dlp nou din %s aruncat; rămâne %s", self.staging, old)
        if installed_changed:
            await report("update_rolled_back", {"old": old})

    async def commit(self) -> None:
        (self.staging / ytdlp_overlay.READY_MARK).write_text("ok", encoding="utf-8")
        log.info("yt-dlp nou pregătit în %s; se aplică la pornirea containerului", self.staging)


def _strategy():
    overlay = ytdlp_overlay.overlay_dir()
    return Overlay(overlay) if overlay else InPlace()


async def run_update(report: Report, chat_id: int, run: Runner = run_process) -> UpdateResult:
    """Un singur update odată. `report` primește fiecare pas (pentru mesajul editat al adminului)."""
    if _lock.locked():
        log.info("/update cerut în timp ce rulează deja unul")
        return UpdateResult("busy")
    async with _lock:
        started = time.monotonic()
        how = _strategy()
        old = await _installed()
        log.info("Actualizare yt-dlp pornită (instalat: %s, mod: %s)", old, type(how).__name__)
        await report("update_start", {"current": old})

        code, out = await run(how.install_cmd(), PIP_TIMEOUT, None)
        if code != 0:
            log.warning("pip install yt-dlp a eșuat (cod %s)", code)
            result = UpdateResult("failed", old=old, step="pip", output=_tail(out))
            await report("update_failed", {"step": "pip", "output": result.output})
            # InPlace: pip poate fi lăsat yt-dlp pe jumătate schimbat → revenim; Overlay: doar ștergem .new
            changed = isinstance(how, InPlace) and await _installed() != old
            await how.discard(run, old, report, installed_changed=changed)
            return result

        new = await how.new_version()
        if new == old:
            log.info("yt-dlp e deja la zi (%s)", old)
            await how.discard(run, old, report, installed_changed=False)
            await report("update_uptodate", {"current": old})
            return UpdateResult("uptodate", old=old, new=new)

        await report("update_step_tests", {"old": old, "new": new})
        code, out = await run(tests_cmd(), TESTS_TIMEOUT, how.tests_env())
        if code != 0 and "No module named pytest" in out:
            log.warning("pytest lipsește; testele au fost sărite")
            await report("update_no_tests", {})
        elif code != 0:
            log.warning("Testele au eșuat cu yt-dlp %s (cod %s)", new, code)
            result = UpdateResult("failed", old=old, new=new, step="tests", output=_tail(out))
            await report("update_failed", {"step": "tests", "output": result.output})
            await how.discard(run, old, report)
            return result

        await how.commit()

        db.set_meta(RESTART_NOTICE_KEY, json.dumps({"chat_id": chat_id, "old": old, "new": new}))
        log.info("Actualizare reușită %s → %s în %.0f s; cer repornirea", old, new, time.monotonic() - started)
        await report("update_restarting", {"new": new})
        return UpdateResult("restart", old=old, new=new)
