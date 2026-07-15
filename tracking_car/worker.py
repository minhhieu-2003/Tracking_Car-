"""Sequential queue worker that keeps AI inference off the UI thread."""

from __future__ import annotations

import queue
import threading
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

from .config import AppConfig
from .path_registry import IgnoredPathRegistry
from .vision import VehicleImageProcessor


class ProcessingWorker(QThread):
    log = pyqtSignal(str)
    ready = pyqtSignal()
    fatal_error = pyqtSignal(str)
    processed = pyqtSignal(str)
    failed = pyqtSignal(str)
    queue_changed = pyqtSignal(int)

    def __init__(self, config: AppConfig, ignored_paths: IgnoredPathRegistry) -> None:
        super().__init__()
        self._config = config
        self._ignored_paths = ignored_paths
        self._queue: queue.Queue[Path | None] = queue.Queue()
        self._queued_paths: set[str] = set()
        self._queue_lock = threading.Lock()
        self._stop_event = threading.Event()

    def enqueue(self, path: Path) -> None:
        key = str(path.resolve()).casefold()
        with self._queue_lock:
            if key in self._queued_paths or self._stop_event.is_set():
                return
            self._queued_paths.add(key)
        self._queue.put(path)
        self.queue_changed.emit(self._queue.qsize())
        self.log.emit(f"Queued: {path.name}")

    def request_stop(self) -> None:
        self._stop_event.set()
        self._queue.put(None)
        self.queue_changed.emit(0)

    def run(self) -> None:
        processor = VehicleImageProcessor(self._config, self._ignored_paths, self.log.emit)
        try:
            processor.initialize()
        except Exception as exc:
            self.fatal_error.emit(f"Could not initialize AI models: {exc}")
            return

        self.ready.emit()
        while not self._stop_event.is_set():
            path = self._queue.get()
            if path is None:
                self.queue_changed.emit(0)
                break
            self.queue_changed.emit(self._queue.qsize())

            key = str(path.resolve()).casefold()
            try:
                self.log.emit(f"Processing: {path.name}")
                outcome = processor.process(path)
                message = f"Saved {outcome.category}: {outcome.destination.name}"
                self.log.emit(message)
                self.processed.emit(str(outcome.destination))
            except Exception as exc:
                self.log.emit(f"Failed {path.name}: {exc}")
                self.failed.emit(str(path))
                try:
                    destination = processor.move_to_unrecognized(path)
                    if destination is not None:
                        self.log.emit(f"Moved to Unrecognized: {destination.name}")
                except Exception as move_exc:
                    self.log.emit(f"Could not move {path.name} to Unrecognized: {move_exc}")
            finally:
                with self._queue_lock:
                    self._queued_paths.discard(key)

        self.log.emit("Processing worker stopped")
