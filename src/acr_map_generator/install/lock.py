"""One install at a time on a builder work folder: the app's windows and its remote mode (remote/) are processes of their
own, and an install rewrites the specs, the containers and the menu tables the others read."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Self

BUSY = (
    "another install is running on the PC with the game (the app's window, or its remote mode): wait until it is done"
)


class WorkLock:
    """A lock on the work folder, held by an open file: the system lets it go when the process ends, however it does."""

    def __init__(self, work: Path):
        self.path = Path(work) / "acr" / "install" / "app.lock"
        self._fd: int | None = None

    def acquire(self) -> None:
        """Take the lock, or raise RuntimeError (BUSY) when it is held."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT)
        try:
            _lock(fd)
        except OSError:
            os.close(fd)
            raise RuntimeError(BUSY) from None
        self._fd = fd

    def release(self) -> None:
        if self._fd is not None:
            os.close(self._fd)  # lets the lock go
            self._fd = None

    def __enter__(self) -> Self:
        self.acquire()
        return self

    def __exit__(self, *exc) -> None:
        self.release()


def _lock(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
