# -*- mode: python ; coding: utf-8 -*-

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, get_package_paths


project_root = Path(SPECPATH)
easyocr_cache = Path.home() / ".EasyOCR" / "model"
pyqt_package = Path(get_package_paths("PyQt6")[1])
qt_bin = pyqt_package / "Qt6" / "bin"

datas = (
    collect_data_files("ultralytics")
    + collect_data_files("easyocr")
    + collect_data_files("ton_ocr")
    + [(str(project_root / "models" / "bien_so_vn.pt"), "models")]
)

if easyocr_cache.is_dir():
    datas.append((str(easyocr_cache), "easyocr_models"))

hiddenimports = [
    # Qt window modules
    "PyQt6.QtCore",
    "PyQt6.QtGui",
    "PyQt6.QtWidgets",
    # Ultralytics model deserialization and prediction
    "ultralytics",
    "ultralytics.nn.tasks",
    "ultralytics.models",
    "ultralytics.models.yolo",
    "ultralytics.models.yolo.detect",
    "dill",
    # EasyOCR dynamic imports and optional bundled language models
    "easyocr",
    "easyocr.easyocr",
    "easyocr.detection",
    "easyocr.recognition",
    # File watcher and ONNX OCR runtime
    "watchdog.events",
    "watchdog.observers",
    "watchdog.observers.winapi",
    "ton_ocr",
    "onnxruntime.capi.onnxruntime_pybind11_state",
]

# Set by build_exe.ps1 -Console. The normal release is a windowed application.
show_console = os.environ.get("TRACKINGCAR_CONSOLE") == "1"

a = Analysis(
    [str(project_root / "main.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["paddleocr"],
    noarchive=False,
    optimize=0,
)

# This application explicitly uses CPUExecutionProvider. Avoid distributing
# CUDA/TensorRT DLLs that require GPU drivers and are not used by the app.
excluded_binary_names = {
    "onnxruntime_providers_cuda.dll",
    "onnxruntime_providers_tensorrt.dll",
    # PyInstaller can find these old Anaconda ICU 73 DLLs while resolving
    # Qt6Core. Bundling them next to the application shadows Qt's compatible
    # runtime and makes `from PyQt6 import QtWidgets` fail at startup.
    "icuuc.dll",
    "icudt73.dll",
}
qt_runtime_names = {
    "concrt140.dll",
    "msvcp140.dll",
    "msvcp140_1.dll",
    "msvcp140_2.dll",
    "msvcp140_atomic_wait.dll",
    "msvcp140_codecvt_ids.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
    "vcruntime140_threads.dll",
}
a.binaries = [
    entry
    for entry in a.binaries
    if Path(entry[0]).name.lower() not in excluded_binary_names | qt_runtime_names
]

# Force one consistent Microsoft runtime at the onedir root. Torch and Qt can
# otherwise contribute different patch releases and Windows may load the older
# one before QtWidgets.
for runtime_name in sorted(qt_runtime_names):
    runtime_path = qt_bin / runtime_name
    if runtime_path.is_file():
        a.binaries.append((runtime_name, str(runtime_path), "BINARY"))

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TrackingCar",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=show_console,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="TrackingCar",
)
