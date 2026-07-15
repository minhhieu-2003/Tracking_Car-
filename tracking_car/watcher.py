"""Watchdog-based folder monitoring."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from .path_registry import IgnoredPathRegistry


SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png"}
PROCESSED_IMAGE_PATTERN = re.compile(
    r"^\d{2}[A-Z]\d{4,6}(?:_rear| \(\d+\))?\.jpe?g$",
    re.IGNORECASE,
)
CAPTURE_TIMESTAMP_PATTERN = re.compile(r"^(\d{10,})")


def is_processed_output(path: Path) -> bool:
    """Return whether a filename already follows the application's output format."""

    return bool(PROCESSED_IMAGE_PATTERN.fullmatch(path.name))


class ImageCreatedHandler(FileSystemEventHandler):
    """Forward new image paths from Watchdog's observer thread."""

    def __init__(
        self,
        on_image: Callable[[Path], None],
        ignored_paths: IgnoredPathRegistry,
    ) -> None:
        super().__init__()
        self._on_image = on_image
        self._ignored_paths = ignored_paths

    def _handle_path(self, raw_path: str) -> None:
        path = Path(raw_path)
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            return
        if self._ignored_paths.consume(path):
            return
        if is_processed_output(path):
            return
        self._on_image(path)

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._handle_path(event.src_path)

    def on_moved(self, event: FileSystemEvent) -> None:
        # Cameras sometimes finish a copy by atomically renaming a temporary file.
        if not event.is_directory and hasattr(event, "dest_path"):
            self._handle_path(event.dest_path)


class FolderMonitor:
    """Own and control Watchdog's background observer thread."""

    def __init__(
        self,
        folder: Path,
        on_image: Callable[[Path], None],
        ignored_paths: IgnoredPathRegistry,
    ) -> None:
        self._folder = folder
        self._observer = Observer()
        self._handler = ImageCreatedHandler(on_image, ignored_paths)

    def start(self) -> None:
        self._observer.schedule(self._handler, str(self._folder), recursive=False)
        self._observer.start()

    def existing_images(self) -> list[Path]:
        """Return existing supported images in stable chronological order."""

        images: list[tuple[int, int, str, Path]] = []
        for path in self._folder.iterdir():
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            if is_processed_output(path):
                continue
            try:
                modified_ns = path.stat().st_mtime_ns
            except OSError:
                continue
            timestamp_match = CAPTURE_TIMESTAMP_PATTERN.match(path.name)
            if timestamp_match:
                images.append((0, int(timestamp_match.group(1)), path.name.casefold(), path))
            else:
                images.append((1, modified_ns, path.name.casefold(), path))
        images.sort(key=lambda item: (item[0], item[1], item[2]))
        return [item[3] for item in images]

    def stop(self) -> None:
        if self._observer.is_alive():
            self._observer.stop()
            self._observer.join(timeout=5.0)
