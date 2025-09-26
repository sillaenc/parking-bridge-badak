"""Dialog for scanning and selecting BLE devices."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import List

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from bleak import BleakScanner


@dataclass(slots=True)
class BLEDeviceEntry:
    name: str
    address: str
    rssi: int | None
    service_uuids: List[str]

    def display_text(self) -> str:
        rssi_text = f"RSSI: {self.rssi} dBm" if self.rssi is not None else "RSSI: ?"
        name_text = self.name or "(이름 없음)"
        return f"{name_text} — {self.address} ({rssi_text})"


class ScanWorker(QThread):
    """Background worker that scans for BLE devices."""

    found = Signal(list)
    error = Signal(str)
    started_scan = Signal()

    def __init__(self, timeout: float = 6.0) -> None:
        super().__init__()
        self.timeout = timeout

    def run(self) -> None:  # pragma: no cover - interacts with hardware
        self.started_scan.emit()
        try:
            devices = asyncio.run(self._scan())
        except RuntimeError:
            loop = asyncio.new_event_loop()
            try:
                asyncio.set_event_loop(loop)
                devices = loop.run_until_complete(self._scan())
            finally:
                asyncio.set_event_loop(None)
                loop.close()
        except Exception as exc:
            self.error.emit(str(exc))
            return
        entries = []
        for device in devices:
            if not device.address:
                continue
            entries.append(
                BLEDeviceEntry(
                    name=device.name or "",
                    address=device.address,
                    rssi=getattr(device, "rssi", None),
                    service_uuids=[uuid.lower() for uuid in getattr(device, "metadata", {}).get("uuids", [])],
                )
            )
        self.found.emit(entries)

    async def _scan(self) -> List:
        return await BleakScanner.discover(timeout=self.timeout)


class BLEDevicePicker(QDialog):
    """Modal dialog to select a BLE device from nearby scan results."""

    def __init__(self, parent: QWidget | None = None, *, timeout: float = 6.0) -> None:
        super().__init__(parent)
        self.setWindowTitle("BLE 장치 선택")
        self.resize(480, 320)
        self._timeout = timeout
        self.selected_device: BLEDeviceEntry | None = None

        self.status_label = QLabel("스캔 준비 중", self)
        self.list_widget = QListWidget(self)
        self.list_widget.itemDoubleClicked.connect(self._accept_and_close)

        self.refresh_button = QPushButton("다시 스캔", self)
        self.refresh_button.clicked.connect(self.start_scan)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        buttons.accepted.connect(self._accept_selection)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.status_label)
        layout.addWidget(self.list_widget)
        layout.addWidget(self.refresh_button)
        layout.addWidget(buttons)

        self._worker: ScanWorker | None = None
        self.start_scan()

    def start_scan(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        self.list_widget.clear()
        self.status_label.setText("BLE 스캔 중…")
        self.refresh_button.setEnabled(False)

        worker = ScanWorker(timeout=self._timeout)
        worker.found.connect(self._on_found)
        worker.error.connect(self._on_error)
        worker.finished.connect(self._on_finished)
        worker.start()
        self._worker = worker

    def _on_found(self, entries: List[BLEDeviceEntry]) -> None:
        self.list_widget.clear()
        if not entries:
            self.status_label.setText("장치를 찾지 못했습니다. 다시 시도하세요.")
            return
        for entry in entries:
            item = QListWidgetItem(entry.display_text())
            item.setData(Qt.UserRole, entry)
            self.list_widget.addItem(item)
        self.status_label.setText(f"{len(entries)}개 장치를 발견했습니다.")

    def _on_error(self, message: str) -> None:
        self.status_label.setText(f"스캔 실패: {message}")

    def _on_finished(self) -> None:
        self.refresh_button.setEnabled(True)

    def _accept_and_close(self) -> None:
        self._accept_selection(close=True)

    def _accept_selection(self, close: bool = False) -> None:
        item = self.list_widget.currentItem()
        if not item:
            self.status_label.setText("장치를 선택하세요.")
            return
        entry = item.data(Qt.UserRole)
        if not isinstance(entry, BLEDeviceEntry):
            self.status_label.setText("선택 항목을 읽을 수 없습니다.")
            return
        self.selected_device = entry
        if close:
            self.accept()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self._worker and self._worker.isRunning():
            self._worker.quit()
            self._worker.wait(1000)
        super().closeEvent(event)
