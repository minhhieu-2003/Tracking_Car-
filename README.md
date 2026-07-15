# Tracking car

A PyQt6 desktop application that watches a camera folder, detects license plates
with a custom YOLO model, reads Vietnamese plate text with TonOCR, and names each vehicle's
front, body, and rear images.

## Setup

1. Use Python 3.10 or newer (64-bit recommended).
2. Create and activate a virtual environment.
3. Install the dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

4. Place the TrafficCam plate detector at
   `models/bien_so_vn.pt`. This project is configured for the
   [`minhhieu-2003/AI-Traffic-Analysis`](https://github.com/minhhieu-2003/AI-Traffic-Analysis)
   checkpoint at `weights/plate/license_plate_detector.pt`. You can still select
   another compatible Ultralytics detector in the application or set
   `TRACKING_CAR_MODEL` to its path.
5. Run the application:

   ```powershell
   python main.py
   ```

## Windows executable (recommended: onedir)

Build the onedir, windowed application with:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build_exe.ps1
```

The exact PyInstaller command used by the build script is:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean TrackingCar.spec
```

The result is `dist\TrackingCar\TrackingCar.exe`. Copy the entire
`dist\TrackingCar` directory to another 64-bit Windows machine; Python, its DLL,
the detector, OCR data, and required Visual C++ runtime files are included.

For a first debugging build, keep a console window visible so startup tracebacks
can be inspected:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build_exe.ps1 -Console
```

The release build uses `console=False`; the debug switch sets it to `True`
without requiring a source edit.

The spec explicitly includes the YOLO detector at
`models\bien_so_vn.pt`, the local EasyOCR cache at
`%USERPROFILE%\.EasyOCR\model`, and TonOCR's ONNX files. The application uses
`sys._MEIPASS` through `tracking_car.config.resource_path()` to locate bundled
data after packaging. If EasyOCR is enabled in a future build, initialize its
reader with `model_storage_directory=resource_path("easyocr_models")` and
`download_enabled=False`.

The TrafficCam detector runs at its native 320-pixel inference size and plate
crops are expanded by 15% before OCR. TonOCR is bundled with ONNX recognition
weights and runs on the CPU. If CUDA and a
compatible PyTorch build are available, the application uses the GPU; otherwise it
uses the CPU.

## Processing behavior

- Existing and newly created `.jpg`, `.jpeg`, and `.png` files are queued and
  processed sequentially. Capture filenames beginning with a timestamp are
  ordered by that timestamp.
- Files already named like `98A59415.jpg`, `98A59415 (1).jpg`, or
  `98A59415_rear.jpg` are not processed again after an application restart.
- A new plate becomes `<PLATE>.jpg` and resets the body counter.
- A repeated active plate becomes `<PLATE>_rear.jpg`.
- Images with no plate become `<PLATE> (1).jpg`, `<PLATE> (2).jpg`, and so on.
- Unreadable images, failed OCR, and body images received before a plate are moved
  into the target folder's `Unrecognized` subfolder.
- Existing filenames are never overwritten; a numeric suffix is added on collision.

The application waits for the incoming file's size to stabilize before reading it,
which avoids processing a file while camera software is still copying it.

## Using the linked Vietnamese plate project

The detector released by
[`mrzaizai2k/License-Plate-Recognition-YOLOv7-and-CNN`](https://github.com/mrzaizai2k/License-Plate-Recognition-YOLOv7-and-CNN)
is an upstream **YOLOv7** checkpoint. Its `LP_detect_yolov7_500img.pt` file is not a
drop-in model for `ultralytics.YOLO`; do not select that `.pt` file in this app.

The repository's annotations use YOLO format, so the recommended route is to train
a YOLOv8 detector from the same data. After correcting the train/validation paths
in its `data.yaml`, run:

```powershell
yolo detect train model=yolov8n.pt data=C:\path\to\data.yaml epochs=100 imgsz=640
```

Then select the generated `runs\detect\train\weights\best.pt` in Tracking car.
The linked project's separate `weight.h5` CNN is not needed because this application
uses the bundled TonOCR ONNX recognizer. EasyOCR and its local language weights are
also included in the packaging configuration for compatibility with an EasyOCR
recognizer if it is enabled later.

Ultralytics can alternatively run a carefully exported and adapted YOLOv7 ONNX or
TensorRT model, but its native YOLOv7 `.pt` inference is not supported. See the
[Ultralytics YOLOv7 compatibility documentation](https://docs.ultralytics.com/models/yolov7/).
