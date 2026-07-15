"""Thread-safe registry used to ignore files created by this application."""

from __future__ import annotations

import threading
import time
from pathlib import Path


class IgnoredPathRegistry:
    """Prevent Watchdog from re-queueing files that the processor renamed.

    Entries expire so a missed filesystem event cannot grow this registry forever.
    """

    def __init__(self, ttl_seconds: float = 120.0) -> None:
        self._ttl_seconds = ttl_seconds
        self._paths: dict[str, float] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(path: str | Path) -> str:
        return str(Path(path).resolve()).casefold()

    def mark(self, path: str | Path) -> None:
        now = time.monotonic()
        with self._lock:
            self._purge(now)
            self._paths[self._key(path)] = now

    def consume(self, path: str | Path) -> bool:
        now = time.monotonic()
        with self._lock:
            self._purge(now)
            return self._paths.pop(self._key(path), None) is not None

    def _purge(self, now: float) -> None:
        expired = [key for key, created in self._paths.items() if now - created > self._ttl_seconds]
        for key in expired:
            self._paths.pop(key, None)
