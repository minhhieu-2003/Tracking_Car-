"""Application entry point for Tracking car."""

from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from tracking_car.ui import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Tracking car")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
