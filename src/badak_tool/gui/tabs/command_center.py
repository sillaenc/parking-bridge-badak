"""Command center tab for manual and automated operations."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...services import CommandBuilder, TransportType


class CommandCenterTab(QWidget):
    """Provide manual and automated command execution controls."""

    manual_command_requested = Signal(str, object)
    template_command_requested = Signal(str, object, dict)
    config_command_requested = Signal(str, object, dict)

    def __init__(self, parent: QWidget | None = None, builder: CommandBuilder | None = None) -> None:
        super().__init__(parent)
        self.builder = builder
        layout = QVBoxLayout(self)

        layout.addWidget(self._build_mode_selector())
        layout.addWidget(self._build_manual_box())
        layout.addWidget(self._build_automated_box())
        layout.addWidget(self._build_config_box())
        layout.addStretch(1)

    def _build_mode_selector(self) -> QWidget:
        box = QGroupBox("명령 전송 모드")
        form = QFormLayout(box)

        mode_combo = QComboBox(box)
        mode_combo.addItems(["자동", "수동"])
        form.addRow(QLabel("모드 선택"), mode_combo)

        return box

    def _build_manual_box(self) -> QWidget:
        box = QGroupBox("수동 명령 입력")
        form = QFormLayout(box)

        self.manual_transport_combo = QComboBox(box)
        self.manual_transport_combo.addItems(["RS485", "BLE"])
        form.addRow(QLabel("전송 방식"), self.manual_transport_combo)

        self.manual_command_edit = QTextEdit(box)
        self.manual_command_edit.setPlaceholderText("Hex 또는 ASCII 명령을 입력하세요 (예: EB90...)")
        form.addRow(QLabel("명령"), self.manual_command_edit)

        buttons = QHBoxLayout()
        send_button = QPushButton("전송")
        clear_button = QPushButton("초기화")
        buttons.addWidget(send_button)
        buttons.addWidget(clear_button)
        buttons.addStretch(1)
        form.addRow(buttons)

        send_button.clicked.connect(self._emit_manual_command)
        clear_button.clicked.connect(self.manual_command_edit.clear)

        return box

    def _build_automated_box(self) -> QWidget:
        box = QGroupBox("자동 명령 템플릿")
        form = QFormLayout(box)

        self.template_combo = QComboBox(box)
        self.template_combo.setEditable(True)
        self.template_combo.setInsertPolicy(QComboBox.InsertAtBottom)
        if self.builder:
            self.template_combo.addItems(self.builder.template_names())
        else:
            self.template_combo.addItems(
                [
                    "잠금 상태 조회 (0x01 0x01)",
                    "잠금 올리기 (0x02 0x34)",
                    "잠금 내리기 (0x02 0x35)",
                    "하트비트 주기 설정 (0xF5)",
                ]
            )
        form.addRow(QLabel("템플릿"), self.template_combo)

        self.template_transport_combo = QComboBox(box)
        self.template_transport_combo.addItems(["RS485", "BLE"])
        form.addRow(QLabel("전송 방식"), self.template_transport_combo)

        self.template_address_edit = QLineEdit(box)
        self.template_address_edit.setPlaceholderText("주소 (예: 33ED4A 또는 FFFFFF)")
        self.template_address_edit.setText("33ED4A")
        form.addRow(QLabel("주소"), self.template_address_edit)

        self.template_channel_spin = QSpinBox(box)
        self.template_channel_spin.setRange(0, 255)
        self.template_channel_spin.setValue(0)
        form.addRow(QLabel("채널"), self.template_channel_spin)

        run_button = QPushButton("실행")
        run_button.setProperty("class", "primary")
        form.addRow(run_button)

        run_button.clicked.connect(self._emit_template_command)

        return box

    def _build_config_box(self) -> QWidget:
        box = QGroupBox("컨트롤러 설정 명령")
        form = QFormLayout(box)

        self.config_transport_combo = QComboBox(box)
        self.config_transport_combo.addItems(["RS485", "BLE"])
        form.addRow(QLabel("전송 방식"), self.config_transport_combo)

        self.config_target_address = QLineEdit(box)
        self.config_target_address.setPlaceholderText("대상 주소 (예: FFFFFF)")
        self.config_target_address.setText("FFFFFF")
        form.addRow(QLabel("대상 주소"), self.config_target_address)

        # 주소 변경
        self.new_address_field = QLineEdit(box)
        self.new_address_field.setPlaceholderText("새 장치 주소 (6HEX)")
        address_btn = QPushButton("주소 변경")
        address_btn.clicked.connect(self._emit_address_change)
        form.addRow(self.new_address_field, address_btn)

        # IP/포트 설정
        ip_container = QWidget(box)
        ip_layout = QHBoxLayout(ip_container)
        ip_layout.setContentsMargins(0, 0, 0, 0)
        self.ip_field = QLineEdit(ip_container)
        self.ip_field.setPlaceholderText("IP (예: 60.12.194.4)")
        self.port_field = QSpinBox(ip_container)
        self.port_field.setRange(1, 65535)
        self.port_field.setValue(65084)
        ip_layout.addWidget(self.ip_field)
        ip_layout.addWidget(self.port_field)
        ip_btn = QPushButton("IP/포트 설정")
        ip_btn.clicked.connect(self._emit_ip_update)
        form.addRow(QLabel("IP/포트"), ip_container)
        form.addRow(ip_btn)

        return box

    # ------------------------------------------------------------------
    def _emit_manual_command(self) -> None:
        raw = self.manual_command_edit.toPlainText().strip()
        transport = self._parse_transport(self.manual_transport_combo.currentText())
        if raw:
            self.manual_command_requested.emit(raw, transport)

    def _emit_template_command(self) -> None:
        name = self.template_combo.currentText().strip()
        if not name:
            return
        transport = self._parse_transport(self.template_transport_combo.currentText())
        params = {
            "address": self.template_address_edit.text().strip() or "FFFFFF",
            "channel": self.template_channel_spin.value(),
            "rs485": {},
            "ble": {},
        }
        self.template_command_requested.emit(name, transport, params)

    def _emit_address_change(self) -> None:
        target = self.config_target_address.text().strip() or "FFFFFF"
        new_addr = self.new_address_field.text().strip()
        if not new_addr:
            return
        transport = self._parse_transport(self.config_transport_combo.currentText())
        payload = {
            "target": target,
            "new_address": new_addr,
            "command": "1DLK",
        }
        self.config_command_requested.emit("주소 변경", transport, payload)

    def _emit_ip_update(self) -> None:
        target = self.config_target_address.text().strip() or "FFFFFF"
        ip = self.ip_field.text().strip()
        port = int(self.port_field.value())
        transport = self._parse_transport(self.config_transport_combo.currentText())
        payload = {
            "target": target,
            "ip": ip,
            "port": port,
            "command": "1DIP",
        }
        self.config_command_requested.emit("IP/포트 설정", transport, payload)

    @staticmethod
    def _parse_transport(value: str) -> TransportType:
        if value.upper() == "BLE":
            return TransportType.BLE
        return TransportType.RS485
