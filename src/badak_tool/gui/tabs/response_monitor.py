"""Response monitor tab."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QTextEdit, QVBoxLayout, QWidget


class ResponseMonitorTab(QWidget):
    """Display parsed responses alongside raw hex frames."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("응답 로그"))

        self.hex_view = QTextEdit(self)
        self.hex_view.setReadOnly(True)
        self.hex_view.setPlaceholderText("수신 프레임이 Hex로 표시됩니다.")
        layout.addWidget(self.hex_view)

        self.parsed_view = QTextEdit(self)
        self.parsed_view.setReadOnly(True)
        self.parsed_view.setPlaceholderText("파싱된 상태/오류 정보가 표시됩니다.")
        layout.addWidget(self.parsed_view)

        layout.addStretch(1)

    def append_raw(self, message: str) -> None:
        self.hex_view.append(message)

    def append_parsed(self, message: str) -> None:
        self.parsed_view.append(message)

    def clear_views(self) -> None:
        self.hex_view.clear()
        self.parsed_view.clear()
