"""YOLO plate detection, TonOCR recognition, and sequential file naming."""

from __future__ import annotations

import os
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .config import AppConfig
from .path_registry import IgnoredPathRegistry


VIETNAMESE_PLATE_PATTERN = re.compile(r"^\d{2}[A-Z]\d{4,6}$")
DIGIT_CONFUSIONS = str.maketrans(
    {
        "O": "0",
        "Q": "0",
        "D": "0",
        "I": "1",
        "L": "1",
        "Z": "2",
        "S": "5",
        "G": "6",
        "B": "8",
    }
)
LETTER_CONFUSIONS = {
    "0": "D",
    "1": "I",
    "2": "Z",
    "5": "S",
    "6": "G",
    "8": "B",
}


class ImageNotReadyError(RuntimeError):
    """Raised when an incoming image remains locked, incomplete, or unreadable."""


class OcrFailedError(RuntimeError):
    """Raised when a plate was detected but no usable text was recognized."""


@dataclass(frozen=True, slots=True)
class ProcessOutcome:
    source: Path
    destination: Path
    category: str
    plate_text: str | None = None


class VehicleImageProcessor:
    """Stateful, single-threaded image processor.

    The same instance processes the entire queue, preserving ``current_plate`` and
    ``body_counter`` between images.
    """

    def __init__(
        self,
        config: AppConfig,
        ignored_paths: IgnoredPathRegistry,
        log: Callable[[str], None],
    ) -> None:
        self.config = config
        self._ignored_paths = ignored_paths
        self._log = log
        self.current_plate: str | None = None
        self.body_counter = 1
        self._cv2: Any = None
        self._model: Any = None
        self._ocr_reader: Any = None
        self._device = "cpu"

    def initialize(self) -> None:
        """Load heavyweight AI dependencies and models inside the worker thread."""

        import cv2
        from ultralytics import YOLO

        from .tonocr_cpu import CpuTonOCRPipeline

        if not self.config.model_path.is_file():
            raise FileNotFoundError(f"License-plate model not found: {self.config.model_path}")

        self._cv2 = cv2
        self._log(f"Loading TrafficCam plate detector: {self.config.model_path.name}")
        self._model = YOLO(str(self.config.model_path), task="detect")

        gpu_setting: bool | str = self.config.use_gpu if self.config.use_gpu is not None else "cuda"
        if self.config.use_gpu is None:
            try:
                import torch

                gpu_setting = torch.cuda.is_available()
            except ImportError:
                gpu_setting = False

        self._device = "cuda:0" if gpu_setting else "cpu"
        try:
            self._model.to(self._device)
        except Exception:
            # Ultralytics also accepts the device at prediction time. Some
            # exported model formats do not implement ``to``.
            pass

        self._log("Loading TonOCR for Vietnamese license plates (CPU/ONNX)")
        self._ocr_reader = CpuTonOCRPipeline(
            box_thresh=self.config.ocr_box_confidence,
            unclip_ratio=1.6,
        )
        self._log("AI models are ready")

    @staticmethod
    def clean_plate_text(text: str) -> str:
        """Uppercase OCR output and keep only ASCII letters and digits."""

        return re.sub(r"[^A-Z0-9]", "", text.upper())

    @classmethod
    def normalize_vietnamese_plate(cls, text: str) -> str:
        """Normalize common OCR confusions and validate a Vietnamese plate."""

        cleaned = cls.clean_plate_text(text)
        if not 7 <= len(cleaned) <= 9:
            return ""

        province = cleaned[:2].translate(DIGIT_CONFUSIONS)
        series = cleaned[2]
        if series.isdigit():
            series = LETTER_CONFUSIONS.get(series, "")
        number = cleaned[3:].translate(DIGIT_CONFUSIONS)
        candidate = f"{province}{series}{number}"
        if not VIETNAMESE_PLATE_PATTERN.fullmatch(candidate):
            return ""
        return candidate

    def process(self, path: Path) -> ProcessOutcome:
        """Process one queued image and return its final location."""

        image = self._read_when_ready(path)
        crop = self._detect_best_plate(image)

        if crop is not None:
            detected_text = self._read_plate(image, crop)
            if detected_text:
                if detected_text != self.current_plate:
                    self.current_plate = detected_text
                    self.body_counter = 1
                    filename = f"{detected_text}.jpg"
                    category = "plate"
                else:
                    filename = f"{detected_text}_rear.jpg"
                    category = "repeated plate"

                destination = self._finalize_as_jpeg(path, image, filename)
                return ProcessOutcome(path, destination, category, detected_text)

            self._log(f"Plate detected but unreadable; keeping active vehicle: {self.current_plate or 'none'}")

        if self.current_plate is None:
            raise OcrFailedError("No plate detected and there is no active vehicle")

        filename = f"{self.current_plate} ({self.body_counter}).jpg"
        destination = self._finalize_as_jpeg(path, image, filename)
        self.body_counter += 1
        return ProcessOutcome(path, destination, "body", self.current_plate)

    def move_to_unrecognized(self, path: Path) -> Path | None:
        """Move a failed input into the Unrecognized subfolder without overwriting."""

        if not path.exists():
            return None
        folder = path.parent / "Unrecognized"
        folder.mkdir(parents=True, exist_ok=True)
        destination = self._unique_destination(folder / path.name)
        self._replace_with_retries(path, destination)
        return destination

    def _read_when_ready(self, path: Path) -> Any:
        time.sleep(self.config.initial_read_delay_seconds)
        last_size = -1

        for attempt in range(1, self.config.read_attempts + 1):
            try:
                current_size = path.stat().st_size
                image = self._cv2.imread(str(path)) if current_size > 0 and current_size == last_size else None
                if image is not None:
                    return image
                last_size = current_size
            except (OSError, PermissionError):
                pass

            if attempt < self.config.read_attempts:
                self._log(f"Waiting for file to become readable ({attempt}/{self.config.read_attempts}): {path.name}")
                time.sleep(self.config.read_retry_delay_seconds)

        raise ImageNotReadyError(f"Image stayed locked, incomplete, or unreadable: {path.name}")

    def _detect_best_plate(self, image: Any) -> Any | None:
        results = self._model.predict(
            source=image,
            conf=self.config.detector_confidence,
            imgsz=self.config.detector_image_size,
            device=self._device,
            verbose=False,
        )
        if not results or results[0].boxes is None or len(results[0].boxes) == 0:
            return None

        boxes = results[0].boxes
        best_index = int(boxes.conf.argmax().item())
        x1, y1, x2, y2 = [int(value) for value in boxes.xyxy[best_index].tolist()]
        box_width = x2 - x1
        box_height = y2 - y1
        padding_x = int(round(box_width * self.config.plate_crop_padding))
        padding_y = int(round(box_height * self.config.plate_crop_padding))
        x1 -= padding_x
        x2 += padding_x
        y1 -= padding_y
        y2 += padding_y
        height, width = image.shape[:2]
        x1, x2 = max(0, x1), min(width, x2)
        y1, y2 = max(0, y1), min(height, y2)
        if x2 <= x1 or y2 <= y1:
            return None
        return image[y1:y2, x1:x2]

    def _read_plate(self, image: Any, crop: Any) -> str:
        """Read the strongest valid plate from the scene, then the YOLO crop."""

        candidates: list[tuple[float, str]] = []
        # Full-scene OCR recovers large painted plates that may be clearer than a
        # small two-line physical plate. The crop remains a fallback for scenes
        # with little surrounding text.
        for source_bonus, source in ((0.05, image), (0.0, crop)):
            try:
                readings = self._ocr_reader.predict(
                    source,
                    drop_score=self.config.ocr_confidence,
                    box_thresh=self.config.ocr_box_confidence,
                )
            except Exception as exc:
                self._log(f"OCR attempt failed: {exc}")
                continue

            for reading in readings:
                normalized = self.normalize_vietnamese_plate(str(reading.text))
                if normalized:
                    candidates.append((float(reading.score) + source_bonus, normalized))

        return max(candidates, default=(0.0, ""), key=lambda item: item[0])[1]

    def _finalize_as_jpeg(self, source: Path, image: Any, filename: str) -> Path:
        destination = self._unique_destination(source.parent / filename)

        if source.suffix.lower() in {".jpg", ".jpeg"}:
            self._ignored_paths.mark(destination)
            self._replace_with_retries(source, destination)
            return destination

        # A PNG must be encoded as JPEG rather than merely receiving a .jpg suffix.
        # Write the temporary file below Unrecognized so the non-recursive watcher
        # cannot see it, then atomically move it into place.
        temp_folder = source.parent / "Unrecognized"
        temp_folder.mkdir(parents=True, exist_ok=True)
        temp_path = temp_folder / f".tracking-car-{uuid.uuid4().hex}.jpg"
        if not self._cv2.imwrite(str(temp_path), image, [self._cv2.IMWRITE_JPEG_QUALITY, 95]):
            raise OSError(f"Could not encode JPEG output for {source.name}")

        try:
            self._ignored_paths.mark(destination)
            os.replace(temp_path, destination)
            try:
                self._unlink_with_retries(source)
            except Exception:
                # Roll back the converted output so the worker can move the
                # original input to Unrecognized without leaving two copies.
                destination.unlink(missing_ok=True)
                raise
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise
        return destination

    def _replace_with_retries(self, source: Path, destination: Path) -> None:
        last_error: OSError | None = None
        for attempt in range(1, self.config.read_attempts + 1):
            try:
                os.replace(source, destination)
                return
            except OSError as exc:
                last_error = exc
                if attempt < self.config.read_attempts:
                    time.sleep(self.config.read_retry_delay_seconds)
        raise OSError(f"Could not rename locked file {source.name}: {last_error}") from last_error

    def _unlink_with_retries(self, path: Path) -> None:
        last_error: OSError | None = None
        for attempt in range(1, self.config.read_attempts + 1):
            try:
                path.unlink()
                return
            except OSError as exc:
                last_error = exc
                if attempt < self.config.read_attempts:
                    time.sleep(self.config.read_retry_delay_seconds)
        raise OSError(f"Could not remove locked source {path.name}: {last_error}") from last_error

    @staticmethod
    def _unique_destination(desired: Path) -> Path:
        if not desired.exists():
            return desired
        index = 2
        while True:
            candidate = desired.with_name(f"{desired.stem} ({index}){desired.suffix}")
            if not candidate.exists():
                return candidate
            index += 1
