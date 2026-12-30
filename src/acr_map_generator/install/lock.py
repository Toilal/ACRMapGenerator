"""One install at a time on this PC: ACRMG and ACRMG Hub share the builder's work folder and the record of what is in the
game. Held by the system for as long as the job runs, so an app that crashes does not leave it."""

from __future__ import annotations

import contextlib
import os
import sys
from collections.abc import Iterator
from pathlib import Path

TAKEN = "another app (ACR Map Generator or ACRMG Hub) is installing: try again once it is done"


@contextlib.contextmanager
def held(work: Path) -> Iterator[None]:
    """RuntimeError when another job has it."""
    path = Path(work) / "acr" / "install" / "running.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT)
    try:
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError(TAKEN) from None
        yield
    finally:
        os.close(fd)  # and with it the lock
