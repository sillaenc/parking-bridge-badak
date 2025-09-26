"""Command catalog tab providing one-click execution of predefined commands."""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ...services import CommandBuilder, CommandTemplate, TransportType


class CommandCatalogTab(QWidget):
    """Expose every command template as a one-click button for operators."""

    command_requested = Signal(str, object, dict)

    def __init__(self, parent: QWidget | None = None, builder: CommandBuilder | None = None) -> None:
        super().__init__(parent)
        self.builder = builder or CommandBuilder()
        self._last_rs485_address = ""

        self.transport_combo = QComboBox(self)
        self.channel_spin = QSpinBox(self)
        self.address_edit = QLineEdit(self)
        self.port_edit = QLineEdit(self)
        self.ble_identifier_edit = QLineEdit(self)
        self.service_uuid_edit = QLineEdit(self)
        self.notify_uuid_edit = QLineEdit(self)
        self.write_uuid_edit = QLineEdit(self)

        self._stack = QStackedWidget(self)

        layout = QVBoxLayout(self)
        layout.addWidget(self._build_transport_box())
        layout.addWidget(self._build_catalog_panel())
        layout.addWidget(self._build_help_panel())
        layout.addStretch(1)

        self.transport_combo.currentIndexChanged.connect(self._update_transport_stack)
        self._update_transport_stack()

    def _build_transport_box(self) -> QWidget:
        box = QGroupBox("전송 설정")
        layout = QVBoxLayout(box)

        top_row = QFormLayout()
        self.transport_combo.addItems(["RS485", "BLE"])
        top_row.addRow("전송 방식", self.transport_combo)

        self.channel_spin.setRange(0, 255)
        self.channel_spin.setValue(0)
        top_row.addRow("채널", self.channel_spin)

        layout.addLayout(top_row)

        self._stack.addWidget(self._build_rs485_panel())
        self._stack.addWidget(self._build_ble_panel())
        layout.addWidget(self._stack)

        return box

    def _build_rs485_panel(self) -> QWidget:
        widget = QWidget(self)
        form = QFormLayout(widget)

        self.address_edit.setPlaceholderText("예: 33ED4A")
        if self._last_rs485_address:
            self.address_edit.setText(self._last_rs485_address)
        form.addRow("장치 주소", self.address_edit)

        self.port_edit.setPlaceholderText("예: /dev/tty.usbmodem594C0442951")
        form.addRow("포트", self.port_edit)

        baud_combo = QComboBox(widget)
        baud_combo.addItems(["9600", "19200", "38400", "57600", "115200"])
        baud_combo.setCurrentText("9600")
        form.addRow("보드레이트", baud_combo)

        parity_combo = QComboBox(widget)
        parity_combo.addItems(["None", "Even", "Odd"])
        form.addRow("패리티", parity_combo)

        # Store widgets for future integration if needed
        self._rs485_controls = {
            "baud": baud_combo,
            "parity": parity_combo,
        }

        return widget

    def _build_ble_panel(self) -> QWidget:
        widget = QWidget(self)
        form = QFormLayout(widget)

        self.ble_identifier_edit = QLineEdit(widget)
        self.ble_identifier_edit.setPlaceholderText("장치 식별자 (예: 5C23DF76-07FF-5DAE-082C-1E182D4FF1C1)")
        form.addRow("장치 식별자", self.ble_identifier_edit)

        self.service_uuid_edit.setPlaceholderText("Service UUID (예: 0000FFF0-0000-1000-8000-00805F9B34FB)")
        form.addRow("Service UUID", self.service_uuid_edit)

        self.notify_uuid_edit.setPlaceholderText("Notify UUID (예: 0000FFF1-0000-1000-8000-00805F9B34FB)")
        form.addRow("Notify UUID", self.notify_uuid_edit)

        self.write_uuid_edit.setPlaceholderText("Write UUID (예: 0000FFF2-0000-1000-8000-00805F9B34FB)")
        form.addRow("Write UUID", self.write_uuid_edit)

        return widget

    def _build_catalog_panel(self) -> QWidget:
        container = QGroupBox("명령 카탈로그")
        layout = QGridLayout(container)

        templates = self.builder.template_names()
        for row, name in enumerate(templates):
            template = self.builder.get_template(name)
            if not template:
                continue
            label = QLabel(name)
            label.setToolTip(template.description or name)
            button = QPushButton("실행")
            button.clicked.connect(partial(self._emit_command, name))

            layout.addWidget(label, row, 0)
            layout.addWidget(button, row, 1)

        if not templates:
            layout.addWidget(QLabel("등록된 명령 템플릿이 없습니다."), 0, 0, 1, 2)

        layout.setColumnStretch(0, 3)
        layout.setColumnStretch(1, 1)
        layout.setHorizontalSpacing(12)
        layout.setVerticalSpacing(8)

        return container

    def _build_help_panel(self) -> QWidget:
        panel = QGroupBox("명령 설명")
        layout = QVBoxLayout(panel)

        browser = QTextBrowser(panel)
        browser.setFrameShape(QFrame.NoFrame)
        browser.setOpenExternalLinks(False)

        text_lines = [
            "• 버튼을 누르면 선택된 전송 방식과 설정을 바탕으로 명령을 전송합니다.",
            "• RS485: 장치 주소(3바이트 HEX)와 포트/보드레이트를 확인하세요.",
            "• BLE: 웨이크업 코드가 자동으로 추가되며 UUID 정보를 설정해야 합니다.",
            "• 하트비트/파라미터 명령은 추가 payload 입력 기능이 추후 제공될 예정입니다.",
        ]
        browser.setText("\n".join(text_lines))
        layout.addWidget(browser)

        return panel

    def _emit_command(self, template_name: str) -> None:
        transport = TransportType.RS485 if self.transport_combo.currentIndex() == 0 else TransportType.BLE
        params = {
            "channel": self.channel_spin.value(),
            "address": self.address_edit.text().strip() or "FFFFFF",
            "rs485": {
                "port": self.port_edit.text().strip(),
                "baud": self._rs485_controls["baud"].currentText(),
                "parity": self._rs485_controls["parity"].currentText(),
            },
            "ble": {
                "device_identifier": self.ble_identifier_edit.text().strip(),
                "service_uuid": self.service_uuid_edit.text().strip(),
                "notify_uuid": self.notify_uuid_edit.text().strip(),
                "write_uuid": self.write_uuid_edit.text().strip(),
            },
        }
        self.command_requested.emit(template_name, transport, params)

    def _update_transport_stack(self) -> None:
        index = self.transport_combo.currentIndex()
        self._stack.setCurrentIndex(index)
        is_rs485 = index == 0
        if is_rs485:
            if self.address_edit.text().strip() in {"FFFFFF", ""}:
                self.address_edit.setText(self._last_rs485_address)
        else:
            self._last_rs485_address = self.address_edit.text().strip() or self._last_rs485_address
