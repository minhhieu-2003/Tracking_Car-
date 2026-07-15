"""CPU-only TonOCR pipeline without CUDA provider initialization warnings."""

from __future__ import annotations

from pathlib import Path

import onnxruntime as ort
import ton_ocr
from ton_ocr import TextRecognizer, TonOCRPipeline
from ton_ocr.det.postprocess import DBPostProcess
from ton_ocr.det.predict_det import OperatorGroup, TextDetector
from ton_ocr.det.preprocess import HWCToCHW, Normalize, PickKeys, Resize


class CpuTextDetector(TextDetector):
    """TonOCR text detector configured explicitly for CPU execution."""

    def __init__(self, model_path: str, box_thresh: float, unclip_ratio: float) -> None:
        self.box_thresh = box_thresh
        self.unclip_ratio = unclip_ratio
        self.preprocess_op = OperatorGroup(
            Resize(limit_side_len=960),
            Normalize(std=[0.229, 0.224, 0.225], mean=[0.485, 0.456, 0.406]),
            HWCToCHW(),
            PickKeys("image", "shape"),
        )
        self.postprocess_op = DBPostProcess(thresh=0.3)
        session_options = ort.SessionOptions()
        session_options.log_severity_level = 3
        session = ort.InferenceSession(
            model_path,
            session_options,
            providers=["CPUExecutionProvider"],
        )
        self.output_tensors = None
        self.predictor = session
        self.input_tensor = session.get_inputs()[0]


class CpuTonOCRPipeline(TonOCRPipeline):
    """TonOCR pipeline whose detector and recognizer both use the CPU."""

    def __init__(self, box_thresh: float = 0.25, unclip_ratio: float = 1.6) -> None:
        package_dir = Path(ton_ocr.__file__).resolve().parent
        self.text_detector = CpuTextDetector(
            str(package_dir / "models" / "text_detection.onnx"),
            box_thresh=box_thresh,
            unclip_ratio=unclip_ratio,
        )
        self.text_recognizer = TextRecognizer(
            str(package_dir / "models" / "text_recognition.onnx"),
            "vocabs.txt",
        )
