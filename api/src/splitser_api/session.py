"""Session cookie file I/O."""

from __future__ import annotations

import contextlib
import os
from http.cookiejar import MozillaCookieJar
from pathlib import Path


class CookieStore:
    """Read and write a Mozilla-format cookie jar."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> MozillaCookieJar:
        jar = MozillaCookieJar(str(self.path))
        with contextlib.suppress(FileNotFoundError):
            jar.load(ignore_discard=True, ignore_expires=True)
        return jar

    def save(self, jar: MozillaCookieJar) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # Create with restrictive permissions before the cookie contents are written.
        fd = os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(fd)
        self.path.chmod(0o600)
        jar.save(ignore_discard=True, ignore_expires=True)
