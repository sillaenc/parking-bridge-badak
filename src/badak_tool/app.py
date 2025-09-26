"""Application bootstrap for Badak Tool."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication

from .gui import MainWindow
from .utils.logging import configure_logging


def run() -> None:
    """Launch the Badak Tool GUI."""
    configure_logging(Path.home() / ".badak_tool" / "logs")

    app = QApplication()
    app.setApplicationName("Badak Tool")
    window = MainWindow()
    window.show()
    app.exec()


if __name__ == "__main__":  # pragma: no cover
    run()
