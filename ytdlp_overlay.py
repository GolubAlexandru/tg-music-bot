"""yt-dlp actualizat de /update când botul rulează în Docker: un folder pe volum, înaintea imaginii.

Imaginea Docker vine cu un yt-dlp fix; ce instalează /update trebuie să supraviețuiască recreării
containerului. De aceea /update pune yt-dlp nou în YTDLP_OVERLAY (ex. /data/ytdlp), care e primul
în PYTHONPATH, deci are prioritate față de cel din imagine.

Pași (vezi services/updater.py):
1. /update instalează în <overlay>.new, rulează testele cu el; la eșec îl șterge (revenire instantanee);
2. la succes scrie <overlay>.new/.ready și cere repornirea;
3. la pornirea containerului, `python -m ytdlp_overlay` (docker/entrypoint.sh) mută .new → overlay
   (vechiul rămâne în <overlay>.old) — înlocuirea nu se face cu botul pornit, ca să nu amestece versiuni;
4. dacă imaginea are între timp un yt-dlp mai nou decât cel din overlay, overlay-ul e șters.

Fără YTDLP_OVERLAY (Windows / systemd) modulul nu face nimic.
"""

import importlib.metadata
import logging
import os
import re
import shutil
import sys
from pathlib import Path

log = logging.getLogger("music_bot.ytdlp_overlay")

READY_MARK = ".ready"


def overlay_dir() -> Path | None:
    raw = os.getenv("YTDLP_OVERLAY", "").strip()
    return Path(raw) if raw else None


def staging_dir(overlay: Path) -> Path:
    return overlay.with_name(overlay.name + ".new")


def backup_dir(overlay: Path) -> Path:
    return overlay.with_name(overlay.name + ".old")


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", version))


def version_in(path: Path) -> str | None:
    """Versiunea yt-dlp instalată (cu pip --target) în folderul dat, sau None."""
    dist = next(iter(importlib.metadata.distributions(name="yt-dlp", path=[str(path)])), None)
    return dist.version if dist else None


def base_version(overlay: Path) -> str | None:
    """Versiunea yt-dlp din imagine (sys.path fără folderele overlay)."""
    skip = {str(p) for p in (overlay, staging_dir(overlay), backup_dir(overlay))}
    path = [p for p in sys.path if p and p not in skip]
    dist = next(iter(importlib.metadata.distributions(name="yt-dlp", path=path)), None)
    return dist.version if dist else None


def prepare(overlay: Path | None = None) -> str:
    """La pornire: aplică un update pregătit, curăță unul neterminat, renunță la un overlay depășit."""
    overlay = overlay or overlay_dir()
    if overlay is None:
        return "fără overlay"
    staging, backup = staging_dir(overlay), backup_dir(overlay)
    if (staging / READY_MARK).exists():
        shutil.rmtree(backup, ignore_errors=True)
        if overlay.exists():
            overlay.rename(backup)
        (staging / READY_MARK).unlink()
        staging.rename(overlay)
        log.info("yt-dlp actualizat aplicat: %s", version_in(overlay))
    elif staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
        log.info("Update yt-dlp neterminat șters: %s", staging)

    if overlay.exists():
        mine, image = version_in(overlay), base_version(overlay)
        if mine is None or (image and _key(image) >= _key(mine)):
            shutil.rmtree(overlay, ignore_errors=True)
            log.info("Overlay yt-dlp %s șters: imaginea are %s", mine, image)
            return f"imagine ({image})"
        return f"overlay ({mine})"
    return f"imagine ({base_version(overlay)})"


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    print(f"yt-dlp: {prepare()}")
