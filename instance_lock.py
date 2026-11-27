"""O singură copie a botului: blocare exclusivă pe fișierul bot.lock.

Două copii care fac polling în același timp primesc de la Telegram „TelegramConflictError”
și își fură mesajele una alteia. A doua copie trebuie deci să se oprească imediat.

Blocarea ține cât trăiește procesul (sistemul o eliberează și dacă procesul e omorât).
Pe Windows se blochează un octet departe de început (LOCK_OFFSET), ca PID-ul scris la începutul
fișierului să poată fi citit de a doua copie, pentru mesajul de eroare.
"""

import logging
import os
from pathlib import Path

log = logging.getLogger("music_bot.lock")

LOCK_OFFSET = 4096


class InstanceLock:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._fd: int | None = None

    def acquire(self) -> bool:
        """True dacă blocarea a fost obținută; False dacă altă copie o ține deja."""
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, LOCK_OFFSET, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        os.write(fd, str(os.getpid()).encode())
        self._fd = fd
        return True

    def release(self) -> None:
        if self._fd is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(self._fd, LOCK_OFFSET, os.SEEK_SET)
                msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            log.warning("Nu pot elibera blocarea %s", self.path, exc_info=True)
        finally:
            os.close(self._fd)
            self._fd = None


def read_owner_pid(path: Path | str) -> int | None:
    """PID-ul copiei care ține blocarea (scris în fișier), sau None dacă nu se poate citi."""
    try:
        return int(Path(path).read_bytes()[:20].decode().strip() or "x")
    except (OSError, ValueError):
        return None
