"""Settings tab for connection and application preferences."""

from __future__ import annotations

from PySide6.QtCore import Signal
from typing import TYPE_CHECKING, Optional

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..dialogs import BLEDevicePicker

if TYPE_CHECKING:
    from ...transports.ble import BLESettings


class SettingsTab(QWidget):
    """Application configuration screen."""

    rs485_connect_requested = Signal(dict)
    rs485_disconnect_requested = Signal()
    ble_connect_requested = Signal(dict)
    ble_disconnect_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)

        connection_tabs = QTabWidget(self)
        self._rs485_tab = self._build_rs485_tab()
        self._ble_tab = self._build_ble_tab()
        connection_tabs.addTab(self._rs485_tab, "RS485")
        connection_tabs.addTab(self._ble_tab, "BLE")
        layout.addWidget(connection_tabs)

        layout.addWidget(self._build_general_box())
        layout.addStretch(1)

    def _build_rs485_tab(self) -> QWidget:
        widget = QWidget(self)
        form = QFormLayout(widget)

        self.rs485_port_field = QLineEdit(widget)
        self.rs485_port_field.setPlaceholderText("예: /dev/tty.usbmodem594C0442951")
        form.addRow(QLabel("포트"), self.rs485_port_field)

        self.rs485_address_field = QLineEdit(widget)
        self.rs485_address_field.setPlaceholderText("장치 주소 (예: 33ED4A)")
        form.addRow(QLabel("장치 주소"), self.rs485_address_field)

        self.rs485_baud_box = QComboBox(widget)
        self.rs485_baud_box.addItems(["9600", "19200", "38400", "57600", "115200"])
        self.rs485_baud_box.setCurrentText("9600")
        form.addRow(QLabel("보드레이트"), self.rs485_baud_box)

        self.rs485_parity_box = QComboBox(widget)
        self.rs485_parity_box.addItems(["None", "Even", "Odd"])
        form.addRow(QLabel("패리티"), self.rs485_parity_box)

        buttons = QHBoxLayout()
        connect_btn = QPushButton("연결")
        disconnect_btn = QPushButton("해제")
        buttons.addWidget(connect_btn)
        buttons.addWidget(disconnect_btn)
        form.addRow(buttons)

        self.rs485_status_label = QLabel("미연결")
        form.addRow(QLabel("상태"), self.rs485_status_label)

        connect_btn.clicked.connect(self._emit_rs485_connect)
        disconnect_btn.clicked.connect(self.rs485_disconnect_requested)

        return widget

    def _build_ble_tab(self) -> QWidget:
        widget = QWidget(self)
        form = QFormLayout(widget)

        self.ble_device_name_field = QLineEdit(widget)
        self.ble_device_name_field.setPlaceholderText("광고 이름 (예: 33ED4A)")
        form.addRow(QLabel("광고 이름"), self.ble_device_name_field)

        self.ble_device_identifier_field = QLineEdit(widget)
        self.ble_device_identifier_field.setPlaceholderText(
            "장치 식별자 (예: 5C23DF76-07FF-5DAE-082C-1E182D4FF1C1)"
        )
        form.addRow(QLabel("장치 식별자"), self.ble_device_identifier_field)

        self.ble_service_uuid_field = QLineEdit(widget)
        self.ble_service_uuid_field.setPlaceholderText("Service UUID (예: 0000FFF0-...)")
        form.addRow(QLabel("Service UUID"), self.ble_service_uuid_field)

        self.ble_notify_uuid_field = QLineEdit(widget)
        self.ble_notify_uuid_field.setPlaceholderText("Notify/Read/Write UUID (예: 0000FFF1-...)")
        form.addRow(QLabel("Notify UUID"), self.ble_notify_uuid_field)

        self.ble_write_uuid_field = QLineEdit(widget)
        self.ble_write_uuid_field.setPlaceholderText("Write UUID (예: 0000FFF2-...)")
        form.addRow(QLabel("Write UUID"), self.ble_write_uuid_field)

        self.ble_cccd_uuid_field = QLineEdit(widget)
        self.ble_cccd_uuid_field.setPlaceholderText("CCCD UUID (예: 00002902-...)")
        form.addRow(QLabel("CCCD UUID"), self.ble_cccd_uuid_field)

        self.ble_protocol_address_field = QLineEdit(widget)
        self.ble_protocol_address_field.setPlaceholderText("프로토콜 주소 (예: 33ED4A 또는 FFFFFF)")
        form.addRow(QLabel("프로토콜 주소"), self.ble_protocol_address_field)

        self.ble_scan_timeout_field = QDoubleSpinBox(widget)
        self.ble_scan_timeout_field.setRange(1.0, 30.0)
        self.ble_scan_timeout_field.setSingleStep(0.5)
        self.ble_scan_timeout_field.setSuffix(" 초")
        self.ble_scan_timeout_field.setValue(8.0)
        form.addRow(QLabel("스캔 시간"), self.ble_scan_timeout_field)

        self.ble_write_response_check = QCheckBox("Write 시 응답 요청 (write-with-response)", widget)
        self.ble_write_response_check.setChecked(True)
        form.addRow(self.ble_write_response_check)

        picker_row = QHBoxLayout()
        self.ble_scan_button = QPushButton("BLE 스캔/선택", widget)
        picker_row.addWidget(self.ble_scan_button)
        picker_row.addStretch(1)
        form.addRow(picker_row)

        buttons = QHBoxLayout()
        connect_btn = QPushButton("연결")
        disconnect_btn = QPushButton("해제")
        buttons.addWidget(connect_btn)
        buttons.addWidget(disconnect_btn)
        form.addRow(buttons)

        self.ble_status_label = QLabel("미연결")
        form.addRow(QLabel("상태"), self.ble_status_label)

        self.ble_scan_button.clicked.connect(self._open_ble_picker)
        connect_btn.clicked.connect(self._emit_ble_connect)
        disconnect_btn.clicked.connect(self.ble_disconnect_requested)

        return widget

    def _build_general_box(self) -> QWidget:
        box = QGroupBox("일반 설정")
        form = QFormLayout(box)

        language_combo = QComboBox(box)
        language_combo.addItems(["한국어", "English"])
        form.addRow(QLabel("언어"), language_combo)

        log_retention = QSpinBox(box)
        log_retention.setRange(1, 365)
        log_retention.setValue(30)
        form.addRow(QLabel("로그 보관 일수"), log_retention)

        return box

    # ------------------------------------------------------------------
    # public helpers
    def _emit_rs485_connect(self) -> None:
        self.rs485_connect_requested.emit(self.get_rs485_config())

    def _emit_ble_connect(self) -> None:
        self.ble_connect_requested.emit(self.get_ble_config())

    def get_rs485_config(self) -> dict:
        port = self.rs485_port_field.text().strip()
        address = self.rs485_address_field.text().strip()
        return {
            "port": port,
            "baudrate": int(self.rs485_baud_box.currentText()),
            "parity": self.rs485_parity_box.currentText(),
            "timeout": 1.0,
            "device_address": address or None,
        }

    def get_ble_config(self) -> dict:
        name = self.ble_device_name_field.text().strip()
        identifier = self.ble_device_identifier_field.text().strip()
        proto_addr = self.ble_protocol_address_field.text().strip()
        return {
            "device_name": name or None,
            "device_identifier": identifier or None,
            "service_uuid": self.ble_service_uuid_field.text().strip() or None,
            "notify_uuid": self.ble_notify_uuid_field.text().strip() or None,
            "write_uuid": self.ble_write_uuid_field.text().strip() or None,
            "cccd_uuid": self.ble_cccd_uuid_field.text().strip() or None,
            "protocol_address": proto_addr or None,
            "scan_timeout": float(self.ble_scan_timeout_field.value()),
            "write_with_response": self.ble_write_response_check.isChecked(),
        }

    def set_rs485_status(self, text: str, *, ok: bool) -> None:
        self.rs485_status_label.setText(text)
        self.rs485_status_label.setProperty("state", "ok" if ok else "error")
        self.rs485_status_label.style().unpolish(self.rs485_status_label)
        self.rs485_status_label.style().polish(self.rs485_status_label)

    def set_ble_status(self, text: str, *, ok: bool) -> None:
        self.ble_status_label.setText(text)
        self.ble_status_label.setProperty("state", "ok" if ok else "error")
        self.ble_status_label.style().unpolish(self.ble_status_label)
        self.ble_status_label.style().polish(self.ble_status_label)
        if not ok:
            self.clear_ble_session_fields()

    def _open_ble_picker(self) -> None:
        dialog = BLEDevicePicker(self, timeout=float(self.ble_scan_timeout_field.value()))
        result = dialog.exec()
        entry = dialog.selected_device
        if entry:
            if entry.name:
                self.ble_device_name_field.setText(entry.name)
            self.ble_device_identifier_field.setText(entry.address)
            self._populate_ble_fields_from_scan(entry.service_uuids)
            if result == QDialog.Accepted:
                self._emit_ble_connect()

    def _populate_ble_fields_from_scan(self, uuids: list[str]) -> None:
        if not uuids:
            return
        # heuristic: try to assign based on known suffixes
        def match(target: str) -> str | None:
            for uuid in uuids:
                if uuid.endswith(target.lower()):
                    return uuid
            return None

        service = match("fff0")
        notify = match("fff1")
        write = match("fff2")
        cccd = match("2902")

        if service:
            self.ble_service_uuid_field.setText(service.upper())
        if notify:
            self.ble_notify_uuid_field.setText(notify.upper())
        if write:
            self.ble_write_uuid_field.setText(write.upper())
        if cccd:
            self.ble_cccd_uuid_field.setText(cccd.upper())

    def apply_ble_settings(self, settings: "BLESettings") -> None:
        self._set_field_if_empty(self.ble_device_name_field, settings.device_name)
        self._set_field_if_empty(self.ble_device_identifier_field, settings.address)
        self._set_field_if_empty(self.ble_service_uuid_field, settings.service_uuid)
        self._set_field_if_empty(self.ble_notify_uuid_field, settings.notify_uuid)
        self._set_field_if_empty(self.ble_write_uuid_field, settings.write_uuid)
        self._set_field_if_empty(self.ble_cccd_uuid_field, settings.cccd_uuid)

    def _set_field_if_empty(self, field: QLineEdit, value: Optional[str]) -> None:
        if not value:
            return
        if not field.text().strip():
            field.setText(value)

    def clear_ble_session_fields(self) -> None:
        # Keep advertising name as hint but clear identifiers/uuids
        self.ble_device_identifier_field.clear()
        self.ble_service_uuid_field.clear()
        self.ble_notify_uuid_field.clear()
        self.ble_write_uuid_field.clear()
        self.ble_cccd_uuid_field.clear()
