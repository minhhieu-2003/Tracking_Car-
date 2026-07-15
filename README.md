# Tracking Car

Tracking Car là ứng dụng desktop viết bằng PyQt6, dùng để theo dõi thư mục ảnh từ camera, nhận diện biển số xe bằng model YOLO, đọc biển số Việt Nam bằng TonOCR và tự động đổi tên ảnh theo từng xe.

Ứng dụng phù hợp với luồng ảnh gồm ảnh đầu xe, ảnh thân xe và ảnh đuôi xe. Khi phát hiện được biển số, chương trình sẽ dùng biển số đó để đặt tên cho các ảnh liên quan, giúp việc quản lý và tra cứu dễ hơn.

## Cài đặt

1. Cài Python 3.10 trở lên. Nên dùng bản 64-bit.
2. Tạo và kích hoạt môi trường ảo cho dự án.
3. Cài các thư viện cần thiết:

   ```powershell
   python -m pip install -r requirements.txt
   ```

4. Đặt file model nhận diện biển số vào đường dẫn:

   ```text
   models/bien_so_vn.pt
   ```

   Dự án đang được cấu hình để dùng checkpoint từ repository [`minhhieu-2003/AI-Traffic-Analysis`](https://github.com/minhhieu-2003/AI-Traffic-Analysis), cụ thể là file `weights/plate/license_plate_detector.pt`.

   Nếu muốn dùng model khác, bạn có thể chọn trực tiếp trong ứng dụng, miễn là model đó tương thích với Ultralytics YOLO. Ngoài ra cũng có thể đặt biến môi trường `TRACKING_CAR_MODEL` trỏ tới đường dẫn model cần dùng.

5. Chạy ứng dụng:

   ```powershell
   python main.py
   ```

## Đóng gói thành file exe trên Windows

Cách khuyến nghị là đóng gói theo dạng `onedir`, tức là tạo một thư mục chứa file chạy và toàn bộ dữ liệu cần thiết.

Chạy lệnh sau:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build_exe.ps1
```

Script trên sẽ gọi PyInstaller bằng lệnh:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean TrackingCar.spec
```

Sau khi build xong, file chạy sẽ nằm tại:

```text
dist\TrackingCar\TrackingCar.exe
```

Khi muốn chuyển sang máy Windows khác, hãy copy cả thư mục `dist\TrackingCar`, không chỉ copy riêng file `.exe`. Thư mục này đã bao gồm Python, các file DLL, model nhận diện biển số, dữ liệu OCR và các thành phần Visual C++ runtime cần thiết.

Nếu build lần đầu và muốn xem lỗi khởi động rõ hơn, có thể bật cửa sổ console:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build_exe.ps1 -Console
```

Bản release mặc định sẽ ẩn console. Tùy chọn `-Console` chỉ dùng để debug, không cần sửa mã nguồn.

File `TrackingCar.spec` đã khai báo sẵn các dữ liệu cần đóng gói, gồm:

- Model YOLO tại `models\bien_so_vn.pt`
- Cache EasyOCR cục bộ tại `%USERPROFILE%\.EasyOCR\model`
- Các file ONNX của TonOCR

Sau khi đóng gói, ứng dụng dùng `tracking_car.config.resource_path()` để tìm đúng vị trí dữ liệu bên trong thư mục build. Nếu sau này bật lại EasyOCR, hãy khởi tạo reader với `model_storage_directory=resource_path("easyocr_models")` và `download_enabled=False` để ứng dụng không tải model từ mạng khi đang chạy.

Model TrafficCam đang chạy với kích thước suy luận gốc là 320 pixel. Vùng biển số được cắt rộng thêm 15% trước khi đưa vào OCR để tăng khả năng đọc đúng. TonOCR dùng weight ONNX và chạy được trên CPU. Nếu máy có CUDA và bản PyTorch phù hợp, ứng dụng sẽ ưu tiên GPU; nếu không, chương trình tự động chạy bằng CPU.

## Cách ứng dụng xử lý ảnh

Ứng dụng theo dõi các file ảnh `.jpg`, `.jpeg` và `.png` trong thư mục được chọn. Ảnh có sẵn và ảnh mới tạo đều được đưa vào hàng đợi rồi xử lý lần lượt. Nếu tên file ảnh có chứa timestamp ở đầu, chương trình sẽ ưu tiên xử lý theo thứ tự thời gian đó.

Các ảnh đã được đặt tên theo dạng kết quả, ví dụ `98A59415.jpg`, `98A59415 (1).jpg` hoặc `98A59415_rear.jpg`, sẽ không bị xử lý lại sau khi mở lại ứng dụng.

Quy tắc đặt tên như sau:

- Biển số mới sẽ được lưu thành `<BIEN_SO>.jpg`.
- Nếu biển số hiện tại xuất hiện lại, ảnh đó được xem là ảnh đuôi xe và lưu thành `<BIEN_SO>_rear.jpg`.
- Ảnh không có biển số nhưng thuộc xe đang theo dõi sẽ được lưu thành `<BIEN_SO> (1).jpg`, `<BIEN_SO> (2).jpg` và tiếp tục tăng số.
- Ảnh bị lỗi, ảnh không đọc được biển số hoặc ảnh thân xe xuất hiện trước khi có biển số sẽ được chuyển vào thư mục `Unrecognized`.
- Nếu tên file đã tồn tại, chương trình sẽ tự thêm hậu tố số để không ghi đè ảnh cũ.

Trước khi đọc ảnh, ứng dụng sẽ chờ đến khi dung lượng file ổn định. Việc này giúp tránh lỗi khi phần mềm camera vẫn đang copy ảnh vào thư mục.

## Lưu ý khi dùng model từ dự án biển số khác

Repository [`mrzaizai2k/License-Plate-Recognition-YOLOv7-and-CNN`](https://github.com/mrzaizai2k/License-Plate-Recognition-YOLOv7-and-CNN) có phát hành checkpoint YOLOv7. Tuy nhiên file `LP_detect_yolov7_500img.pt` không thể dùng trực tiếp với `ultralytics.YOLO`, vì vậy không nên chọn file `.pt` đó trong ứng dụng này.

Dữ liệu annotation của repository đó dùng định dạng YOLO, nên cách phù hợp hơn là train lại một model YOLOv8 từ cùng bộ dữ liệu. Sau khi sửa đúng đường dẫn train và validation trong `data.yaml`, có thể train bằng lệnh:

```powershell
yolo detect train model=yolov8n.pt data=C:\path\to\data.yaml epochs=100 imgsz=640
```

Sau khi train xong, chọn file:

```text
runs\detect\train\weights\best.pt
```

trong Tracking Car.

File `weight.h5` CNN của dự án gốc không cần dùng ở đây, vì ứng dụng này đã dùng TonOCR ONNX để nhận dạng ký tự biển số. EasyOCR và các weight ngôn ngữ cục bộ vẫn được giữ trong cấu hình đóng gói để tiện mở rộng nếu sau này cần bật lại EasyOCR.

Ultralytics có thể chạy model YOLOv7 đã export và chuyển đổi cẩn thận sang ONNX hoặc TensorRT, nhưng không hỗ trợ chạy trực tiếp file `.pt` YOLOv7 gốc theo cách ứng dụng này đang dùng. Có thể xem thêm tài liệu tương thích YOLOv7 của Ultralytics tại: https://docs.ultralytics.com/models/yolov7/
