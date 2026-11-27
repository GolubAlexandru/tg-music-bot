"""instance_lock: a doua copie (alt proces) nu poate lua blocarea."""

import os
import subprocess
import sys
from pathlib import Path

import instance_lock

ROOT = Path(__file__).resolve().parent.parent
# Alt proces încearcă blocarea: cod 0 = a obținut-o, 3 = ținută de altcineva.
PROBE = ("import sys, instance_lock; l = instance_lock.InstanceLock(sys.argv[1]); "
         "sys.exit(0 if l.acquire() else 3)")


def _probe(path) -> int:
    return subprocess.run([sys.executable, "-c", PROBE, str(path)], cwd=ROOT, timeout=60).returncode


def test_second_process_is_refused_while_lock_is_held(tmp_path):
    path = tmp_path / "bot.lock"
    lock = instance_lock.InstanceLock(path)
    assert lock.acquire()
    try:
        assert instance_lock.read_owner_pid(path) == os.getpid()
        assert _probe(path) == 3
    finally:
        lock.release()
    assert _probe(path) == 0


def test_read_owner_pid_missing_or_garbage(tmp_path):
    assert instance_lock.read_owner_pid(tmp_path / "none.lock") is None
    bad = tmp_path / "bad.lock"
    bad.write_text("not a pid")
    assert instance_lock.read_owner_pid(bad) is None
