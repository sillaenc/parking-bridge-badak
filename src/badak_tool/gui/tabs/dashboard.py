"""Dashboard tab implementation."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class DashboardTab(QWidget):
    """Overview of connection state and recent activity."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("RS485/BLE 연결 상태 요약이 여기에 표시됩니다."))
        layout.addWidget(QLabel("최근 이벤트 로그도 요약 영역에서 확인 가능합니다."))
        layout.addStretch(1)
