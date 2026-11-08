from __future__ import annotations

import sys
import time
from contextlib import contextmanager
from pathlib import Path

from scripts.personal_memory.constants import (
    MEMORY_LOCK_POLL_SECONDS,
    MEMORY_LOCK_TIMEOUT_SECONDS,
)


class MemoryLockError(Exception):
    pass


def _acquire_lock(fh, *, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    if sys.platform == "win32":
        import msvcrt

        while True:
            fh.seek(0)
            fh.write(b"0")
            fh.flush()
            fh.seek(0)
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                if time.monotonic() >= deadline:
                    raise MemoryLockError(
                        "verrou profil indisponible (délai dépassé)"
                    ) from None
                time.sleep(MEMORY_LOCK_POLL_SECONDS)
    else:
        import fcntl

        while True:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise MemoryLockError(
                        "verrou profil indisponible (délai dépassé)"
                    ) from None
                time.sleep(MEMORY_LOCK_POLL_SECONDS)


def _release_lock(fh) -> None:
    if sys.platform == "win32":
        import msvcrt

        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
    else:
        import fcntl

        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


@contextmanager
def profile_lock(lock_path: Path, *, timeout: float | None = None):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    wait = MEMORY_LOCK_TIMEOUT_SECONDS if timeout is None else timeout
    fh = open(lock_path, "a+b")
    try:
        _acquire_lock(fh, timeout=wait)
        yield
    finally:
        _release_lock(fh)
        fh.close()
