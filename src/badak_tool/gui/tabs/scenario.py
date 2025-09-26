"""Scenario automation tab."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class ScenarioTab(QWidget):
    """Allow the operator to build and execute command sequences."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("시나리오 목록"))
        self.scenario_list = QListWidget(self)
        layout.addWidget(self.scenario_list)

        layout.addWidget(QLabel("시나리오 세부 정보"))
        self.detail_edit = QTextEdit(self)
        self.detail_edit.setPlaceholderText("시나리오 JSON/CSV 내용 또는 주석을 입력")
        layout.addWidget(self.detail_edit)

        button_bar = QHBoxLayout()
        button_bar.addWidget(QPushButton("불러오기"))
        button_bar.addWidget(QPushButton("저장"))
        button_bar.addWidget(QPushButton("실행"))
        button_bar.addStretch(1)
        layout.addLayout(button_bar)
