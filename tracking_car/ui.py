"""Modern PyQt6 user interface and application lifecycle coordination."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QSettings, Qt, QTimer, QUrl
from PyQt6.QtGui import QCloseEvent, QDesktopServices, QPixmap
from PyQt6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .config import AppConfig, default_model_path
from .path_registry import IgnoredPathRegistry
from .watcher import FolderMonitor
from .worker import ProcessingWorker


APP_STYLESHEET = """
QMainWindow, QWidget#appRoot {
    background: #f3f6fb;
    color: #243047;
    font-family: "Segoe UI";
    font-size: 13px;
}
QFrame#headerCard, QFrame#card, QFrame#statCard {
    background: #ffffff;
    border: 1px solid #dfe6f0;
    border-radius: 14px;
}
QLabel#eyebrow {
    color: #2784e6;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 2px;
}
QLabel#pageTitle {
    color: #172033;
    font-size: 25px;
    font-weight: 700;
}
QLabel#subtitle, QLabel#muted, QLabel#fieldHint {
    color: #77849a;
}
QLabel#sectionTitle {
    color: #202b40;
    font-size: 15px;
    font-weight: 650;
}
QLabel#fieldLabel {
    color: #59677d;
    font-size: 12px;
    font-weight: 600;
}
QLabel#statusPill {
    border-radius: 11px;
    font-size: 11px;
    font-weight: 700;
    padding: 5px 12px;
}
QLabel#statusPill[state="stopped"] {
    color: #66758b;
    background: #eef2f7;
    border: 1px solid #d6dee9;
}
QLabel#statusPill[state="initializing"] {
    color: #a16207;
    background: #fff8df;
    border: 1px solid #f1d98b;
}
QLabel#statusPill[state="running"] {
    color: #16834b;
    background: #eaf8f0;
    border: 1px solid #b9e7ca;
}
QLineEdit#pathInput {
    color: #263248;
    background: #f9fbfd;
    border: 1px solid #ced8e6;
    border-radius: 9px;
    padding: 10px 12px;
    selection-background-color: #8bc7ff;
}
QLineEdit#pathInput:focus {
    border: 1px solid #2784e6;
}
QLineEdit#pathInput:disabled {
    color: #8b97a8;
    background: #f0f3f7;
}
QPushButton {
    min-height: 20px;
    padding: 9px 15px;
    border-radius: 9px;
    font-weight: 600;
}
QPushButton#browseButton, QPushButton#ghostButton {
    color: #42516a;
    background: #f5f7fa;
    border: 1px solid #d3dce8;
}
QPushButton#browseButton:hover, QPushButton#ghostButton:hover {
    color: #176bc1;
    background: #eaf4ff;
    border-color: #98c7f4;
}
QPushButton#primaryButton {
    color: #ffffff;
    background: #2784e6;
    border: 1px solid #2784e6;
    font-size: 14px;
}
QPushButton#primaryButton:hover { background: #1976d2; }
QPushButton#primaryButton:pressed { background: #125fae; }
QPushButton#dangerButton {
    color: #b53a4a;
    background: #fff1f3;
    border: 1px solid #f0b6be;
}
QPushButton#dangerButton:hover { background: #ffe2e6; }
QPushButton:disabled {
    color: #a4afbd;
    background: #f0f2f5;
    border-color: #e0e5ec;
}
QLabel#preview {
    color: #8995a7;
    background: #f8fafc;
    border: 1px dashed #c5d0df;
    border-radius: 11px;
    padding: 12px;
}
QLabel#previewName {
    color: #758399;
    font-size: 12px;
}
QLabel#statValue {
    color: #1c2940;
    font-size: 24px;
    font-weight: 700;
}
QLabel#statLabel {
    color: #7a879a;
    font-size: 11px;
    font-weight: 600;
}
QTextEdit#console {
    color: #4f5d72;
    background: #f8fafc;
    border: 1px solid #dce3ec;
    border-radius: 10px;
    padding: 9px;
    font-family: "Segoe UI";
    font-size: 12px;
    selection-background-color: #b7dcff;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 4px 2px;
}
QScrollBar::handle:vertical {
    background: #c3ccda;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
"""


class StatCard(QFrame):
    """Small reusable metric card."""

    def __init__(self, label: str, accent: str) -> None:
        super().__init__()
        self.setObjectName("statCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(2)

        self.value_label = QLabel("0")
        self.value_label.setObjectName("statValue")
        self.value_label.setStyleSheet(f"color: {accent};")
        title = QLabel(label.upper())
        title.setObjectName("statLabel")
        layout.addWidget(self.value_label)
        layout.addWidget(title)

    def set_value(self, value: int) -> None:
        self.value_label.setText(str(value))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Quản lý ảnh xe")
        self.resize(1180, 760)
        self.setMinimumSize(980, 650)
        self.setStyleSheet(APP_STYLESHEET)

        self._settings = QSettings("TrackingCar", "TrackingCar")
        self._ignored_paths = IgnoredPathRegistry()
        self._monitor: FolderMonitor | None = None
        self._worker: ProcessingWorker | None = None
        self._preview_pixmap: QPixmap | None = None
        self._processed_count = 0
        self._error_count = 0

        self._build_ui()
        self._restore_settings()
        self._set_running(False)
        self._append_log("Sẵn sàng. Hãy chọn thư mục ảnh và bắt đầu.")

    @staticmethod
    def _card() -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        return card

    @staticmethod
    def _section_heading(title: str, subtitle: str) -> tuple[QVBoxLayout, QLabel]:
        layout = QVBoxLayout()
        layout.setSpacing(3)
        heading = QLabel(title)
        heading.setObjectName("sectionTitle")
        hint = QLabel(subtitle)
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(heading)
        layout.addWidget(hint)
        return layout, heading

    def _build_ui(self) -> None:
        root = QWidget(self)
        root.setObjectName("appRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(22, 20, 22, 22)
        root_layout.setSpacing(16)

        header = QFrame()
        header.setObjectName("headerCard")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 15, 20, 15)

        brand = QVBoxLayout()
        brand.setSpacing(1)
        eyebrow = QLabel("QUẢN LÝ ẢNH")
        eyebrow.setObjectName("eyebrow")
        title = QLabel("Theo dõi xe")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Tự động sắp xếp và đổi tên ảnh theo biển số")
        subtitle.setObjectName("subtitle")
        brand.addWidget(eyebrow)
        brand.addWidget(title)
        brand.addWidget(subtitle)
        header_layout.addLayout(brand)
        header_layout.addStretch(1)

        self.status_label = QLabel()
        self.status_label.setObjectName("statusPill")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(self.status_label)
        root_layout.addWidget(header)

        body = QHBoxLayout()
        body.setSpacing(16)

        left_column = QVBoxLayout()
        left_column.setSpacing(16)

        setup_card = self._card()
        setup_layout = QVBoxLayout(setup_card)
        setup_layout.setContentsMargins(18, 17, 18, 18)
        setup_layout.setSpacing(13)
        heading, _ = self._section_heading("Thư mục ảnh", "Chọn thư mục nhận ảnh từ camera.")
        setup_layout.addLayout(heading)

        target_label = QLabel("THƯ MỤC CẦN THEO DÕI")
        target_label.setObjectName("fieldLabel")
        setup_layout.addWidget(target_label)
        target_row = QHBoxLayout()
        target_row.setSpacing(8)
        self.folder_edit = QLineEdit()
        self.folder_edit.setObjectName("pathInput")
        self.folder_edit.setPlaceholderText("Chọn thư mục chứa ảnh")
        self.folder_button = QPushButton("Chọn")
        self.folder_button.setObjectName("browseButton")
        self.folder_button.clicked.connect(self._select_folder)
        target_row.addWidget(self.folder_edit, 1)
        target_row.addWidget(self.folder_button)
        setup_layout.addLayout(target_row)

        left_column.addWidget(setup_card)

        controls_card = self._card()
        controls_layout = QVBoxLayout(controls_card)
        controls_layout.setContentsMargins(18, 17, 18, 18)
        controls_layout.setSpacing(13)
        heading, _ = self._section_heading("Xử lý ảnh", "Ảnh có sẵn và ảnh mới sẽ được xử lý tự động.")
        controls_layout.addLayout(heading)

        self.start_button = QPushButton("Bắt đầu")
        self.start_button.setObjectName("primaryButton")
        self.start_button.clicked.connect(self._start)
        self.stop_button = QPushButton("Dừng")
        self.stop_button.setObjectName("dangerButton")
        self.stop_button.clicked.connect(self._stop)
        controls_layout.addWidget(self.start_button)

        secondary_row = QHBoxLayout()
        secondary_row.setSpacing(8)
        secondary_row.addWidget(self.stop_button, 1)
        self.open_folder_button = QPushButton("Mở thư mục")
        self.open_folder_button.setObjectName("ghostButton")
        self.open_folder_button.clicked.connect(self._open_folder)
        secondary_row.addWidget(self.open_folder_button, 1)
        controls_layout.addLayout(secondary_row)
        left_column.addWidget(controls_card)
        left_column.addStretch(1)

        left_widget = QWidget()
        left_widget.setLayout(left_column)
        left_widget.setFixedWidth(390)
        body.addWidget(left_widget)

        right_column = QVBoxLayout()
        right_column.setSpacing(14)

        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.queue_stat = StatCard("Đang chờ", "#2784e6")
        self.processed_stat = StatCard("Hoàn tất", "#1f9d61")
        self.error_stat = StatCard("Cần kiểm tra", "#dc5263")
        stats.addWidget(self.queue_stat)
        stats.addWidget(self.processed_stat)
        stats.addWidget(self.error_stat)
        right_column.addLayout(stats)

        preview_card = self._card()
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(16, 15, 16, 16)
        preview_layout.setSpacing(9)
        preview_header = QHBoxLayout()
        preview_title = QLabel("Ảnh vừa xử lý")
        preview_title.setObjectName("sectionTitle")
        self.preview_name = QLabel("Chưa có ảnh")
        self.preview_name.setObjectName("previewName")
        self.preview_name.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        preview_header.addWidget(preview_title)
        preview_header.addStretch(1)
        preview_header.addWidget(self.preview_name, 1)
        preview_layout.addLayout(preview_header)
        self.preview_label = QLabel("Ảnh sau khi xử lý sẽ hiển thị tại đây")
        self.preview_label.setObjectName("preview")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumHeight(235)
        self.preview_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        preview_layout.addWidget(self.preview_label, 1)
        right_column.addWidget(preview_card, 3)

        console_card = self._card()
        console_layout = QVBoxLayout(console_card)
        console_layout.setContentsMargins(16, 15, 16, 16)
        console_layout.setSpacing(9)
        console_header = QHBoxLayout()
        console_title = QLabel("Hoạt động gần đây")
        console_title.setObjectName("sectionTitle")
        clear_button = QPushButton("Xóa")
        clear_button.setObjectName("ghostButton")
        clear_button.clicked.connect(self.console_clear)
        console_header.addWidget(console_title)
        console_header.addStretch(1)
        console_header.addWidget(clear_button)
        console_layout.addLayout(console_header)
        self.console = QTextEdit()
        self.console.setObjectName("console")
        self.console.setReadOnly(True)
        self.console.setPlaceholderText("Thông tin xử lý ảnh sẽ hiển thị tại đây.")
        console_layout.addWidget(self.console)
        right_column.addWidget(console_card, 2)

        right_widget = QWidget()
        right_widget.setLayout(right_column)
        body.addWidget(right_widget, 1)
        root_layout.addLayout(body, 1)
        self.setCentralWidget(root)

    def console_clear(self) -> None:
        self.console.clear()
        self._append_log("Đã xóa hoạt động")

    def _restore_settings(self) -> None:
        self.folder_edit.setText(str(self._settings.value("folder", "")))

    def _select_folder(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Chọn thư mục ảnh", self.folder_edit.text())
        if selected:
            self.folder_edit.setText(selected)

    def _open_folder(self) -> None:
        folder = Path(self.folder_edit.text().strip()).expanduser()
        if not folder.is_dir():
            QMessageBox.warning(self, "Chưa chọn thư mục", "Hãy chọn một thư mục ảnh có sẵn.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve())))

    def _start(self) -> None:
        folder = Path(self.folder_edit.text().strip()).expanduser()
        model_path = default_model_path()

        if not folder.is_dir():
            QMessageBox.warning(self, "Chưa chọn thư mục", "Hãy chọn một thư mục ảnh có sẵn.")
            return
        if not model_path.is_file():
            QMessageBox.warning(
                self,
                "Không thể bắt đầu",
                "Dữ liệu nhận diện chưa sẵn sàng. Vui lòng kiểm tra lại cài đặt ứng dụng.",
            )
            return

        self._settings.setValue("folder", str(folder.resolve()))
        self._reset_session_metrics()
        self._set_running(True, initializing=True)

        config = AppConfig(model_path=model_path.resolve())
        self._worker = ProcessingWorker(config, self._ignored_paths)
        self._worker.log.connect(self._append_worker_log)
        self._worker.ready.connect(self._on_worker_ready)
        self._worker.fatal_error.connect(self._on_worker_fatal_error)
        self._worker.finished.connect(self._on_worker_finished)
        self._worker.processed.connect(self._on_processed)
        self._worker.failed.connect(self._on_failed)
        self._worker.queue_changed.connect(self.queue_stat.set_value)

        try:
            self._worker.start()
            self._monitor = FolderMonitor(folder.resolve(), self._worker.enqueue, self._ignored_paths)
            self._monitor.start()
            self._append_log(f"Đang theo dõi: {folder.resolve()}")
            existing_images = self._monitor.existing_images()
            for image_path in existing_images:
                self._worker.enqueue(image_path)
            if existing_images:
                self._append_log(f"Đã nhận {len(existing_images)} ảnh có sẵn")
        except Exception as exc:
            self._append_log("Không thể bắt đầu xử lý")
            self._stop()
            QMessageBox.critical(self, "Không thể bắt đầu", "Ứng dụng chưa thể bắt đầu. Vui lòng thử lại.")

    def _reset_session_metrics(self) -> None:
        self._processed_count = 0
        self._error_count = 0
        self.queue_stat.set_value(0)
        self.processed_stat.set_value(0)
        self.error_stat.set_value(0)
        self._preview_pixmap = None
        self.preview_label.clear()
        self.preview_label.setText("Ảnh sau khi xử lý sẽ hiển thị tại đây")
        self.preview_name.setText("Chưa có ảnh")

    def _on_worker_ready(self) -> None:
        self._set_status("running", "ĐANG CHẠY")
        self._append_log("Đã sẵn sàng nhận ảnh")

    def _on_processed(self, raw_path: str) -> None:
        self._processed_count += 1
        self.processed_stat.set_value(self._processed_count)
        path = Path(raw_path)
        pixmap = QPixmap(str(path))
        if not pixmap.isNull():
            self._preview_pixmap = pixmap
            self.preview_name.setText(path.name)
            self._render_preview()

    def _on_failed(self, raw_path: str) -> None:
        self._error_count += 1
        self.error_stat.set_value(self._error_count)
        self._append_log(f"Cần kiểm tra: {Path(raw_path).name}")

    def _on_worker_fatal_error(self, message: str) -> None:
        self._append_log("Không thể khởi động xử lý ảnh")
        self._stop()
        QMessageBox.critical(self, "Không thể khởi động", "Ứng dụng chưa sẵn sàng. Vui lòng thử mở lại.")

    def _on_worker_finished(self) -> None:
        if self._worker is not None and not self._worker.isRunning():
            self._worker = None
        if self._monitor is None:
            self._set_running(False)

    def _stop(self) -> None:
        was_active = self._monitor is not None or self._worker is not None
        if self._monitor is not None:
            self._monitor.stop()
            self._monitor = None

        if self._worker is not None:
            self._worker.request_stop()
            if not self._worker.wait(10_000):
                self._append_log("Đang hoàn tất ảnh hiện tại, vui lòng chờ")
                self.start_button.setEnabled(False)
                self.stop_button.setEnabled(False)
                self._set_status("initializing", "ĐANG DỪNG")
            else:
                self._worker = None

        if self._worker is None:
            self._set_running(False)
        if was_active:
            self._append_log("Đã dừng")

    def _set_status(self, state: str, text: str) -> None:
        self.status_label.setProperty("state", state)
        self.status_label.setText(text)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def _set_running(self, running: bool, initializing: bool = False) -> None:
        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)
        self.folder_edit.setEnabled(not running)
        self.folder_button.setEnabled(not running)
        if initializing:
            self._set_status("initializing", "ĐANG KHỞI ĐỘNG")
        elif running:
            self._set_status("running", "ĐANG CHẠY")
        else:
            self._set_status("stopped", "ĐÃ DỪNG")

    def _append_worker_log(self, message: str) -> None:
        """Show only short, user-facing worker activity messages."""

        if message.startswith("Queued: "):
            self._append_log(f"Đã nhận ảnh: {message.removeprefix('Queued: ')}")
        elif message.startswith("Processing: "):
            self._append_log(f"Đang xử lý: {message.removeprefix('Processing: ')}")
        elif message.startswith("Saved "):
            self._append_log(f"Đã lưu: {message.rsplit(': ', 1)[-1]}")
        elif message.startswith("Waiting for file to become readable"):
            self._append_log(f"Đang chờ ảnh sao chép xong: {message.rsplit(': ', 1)[-1]}")
        elif message.startswith("Moved to Unrecognized: "):
            self._append_log(f"Đã chuyển sang mục cần kiểm tra: {message.rsplit(': ', 1)[-1]}")
        elif message.startswith("Plate detected but unreadable"):
            self._append_log("Không đọc rõ biển số, ảnh được xếp theo xe hiện tại")

    def _append_log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.console.append(f"[{timestamp}]  {message}")
        scrollbar = self.console.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _render_preview(self) -> None:
        if self._preview_pixmap is None or self._preview_pixmap.isNull():
            return
        available = self.preview_label.size()
        scaled = self._preview_pixmap.scaled(
            max(1, available.width() - 24),
            max(1, available.height() - 24),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.preview_label.setPixmap(scaled)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if self._preview_pixmap is not None:
            QTimer.singleShot(0, self._render_preview)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._stop()
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.information(
                self,
                "Đang xử lý ảnh",
                "Ảnh hiện tại vẫn đang được xử lý. Vui lòng thử đóng lại sau ít giây.",
            )
            event.ignore()
            return
        event.accept()
