"""Central application configuration."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def resource_path(*parts: str) -> Path:
    """Resolve bundled data in PyInstaller and source-checkout modes."""

    bundle_root = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT))
    return bundle_root.joinpath(*parts)


@dataclass(frozen=True, slots=True)
class AppConfig:
    """Tunable values for file handling and inference."""

    model_path: Path
    detector_confidence: float = 0.25
    detector_image_size: int = 320
    plate_crop_padding: float = 0.15
    ocr_confidence: float = 0.50
    ocr_box_confidence: float = 0.25
    initial_read_delay_seconds: float = 0.5
    read_retry_delay_seconds: float = 0.5
    read_attempts: int = 8
    use_gpu: bool | None = None


def default_model_path() -> Path:
    """Return the detector path, optionally overridden by an environment variable."""

    configured = os.getenv("TRACKING_CAR_MODEL")
    return Path(configured).expanduser() if configured else resource_path("models", "bien_so_vn.pt")
