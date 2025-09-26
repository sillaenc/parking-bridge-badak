"""Main window for the Badak Tool application."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDockWidget,
    QMainWindow,
    QScrollArea,
    QTabWidget,
    QTextEdit,
    QWidget,
)

from .tabs import (
    CommandCatalogTab,
    CommandCenterTab,
    ResponseMonitorTab,
    SettingsTab,
)
from ..controllers import CommunicationManager
from ..controllers.communication import CommandResult
from ..services import CommandBuilder, DEFAULT_TEMPLATES, ResponseParser, TransportType
from ..transports.ble import BLESettings, BLETransportError
from ..transports.rs485 import RS485Settings, RS485Error


class MainWindow(QMainWindow):
    """Primary GUI surface containing all tool tabs."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Badak RS485/BLE Tool")
        self.resize(1200, 800)

        self.command_builder = CommandBuilder()
        self.command_builder.register_templates(DEFAULT_TEMPLATES)
        self.response_parser = ResponseParser()
        self.comm_manager = CommunicationManager()

        self.tabs = QTabWidget(self)
        self.command_center_tab = CommandCenterTab(self, self.command_builder)
        self.command_center_tab.manual_command_requested.connect(self._handle_manual_command)
        self.command_center_tab.template_command_requested.connect(self._handle_catalog_command)
        self.command_center_tab.config_command_requested.connect(self._handle_config_command)
        self._add_tab(self.command_center_tab, "명령 센터")
        self.response_monitor_tab = ResponseMonitorTab(self)
        self._add_tab(self.response_monitor_tab, "응답 모니터")
        self.catalog_tab = CommandCatalogTab(self, self.command_builder)
        self.catalog_tab.command_requested.connect(self._handle_catalog_command)
        self._add_tab(self.catalog_tab, "명령 카탈로그")
        self.settings_tab = SettingsTab(self)
        self.settings_tab.rs485_connect_requested.connect(self._on_rs485_connect)
        self.settings_tab.rs485_disconnect_requested.connect(self._on_rs485_disconnect)
        self.settings_tab.ble_connect_requested.connect(self._on_ble_connect)
        self.settings_tab.ble_disconnect_requested.connect(self._on_ble_disconnect)
        self._add_tab(self.settings_tab, "설정")
        self.setCentralWidget(self.tabs)

        self._init_log_dock()
        self.statusBar().showMessage("준비 완료")

    def _init_log_dock(self) -> None:
        log_dock = QDockWidget("실시간 로그", self)
        self.log_view = QTextEdit(log_dock)
        self.log_view.setReadOnly(True)
        self.log_view.setPlaceholderText("전송/수신 기록과 이벤트 로그가 이 영역에 표시됩니다.")
        log_dock.setWidget(self.log_view)
        self.addDockWidget(Qt.BottomDockWidgetArea, log_dock)

    def _add_tab(self, widget: QWidget, title: str) -> None:
        scroll = QScrollArea(self)
        scroll.setWidget(widget)
        scroll.setWidgetResizable(True)
        self.tabs.addTab(scroll, title)

    def _append_log(self, message: str) -> None:
        if hasattr(self, "log_view"):
            self.log_view.append(message)

    def _handle_catalog_command(self, template_name: str, transport: TransportType | object, params: dict) -> None:
        transport_enum = self._normalize_transport(transport)
        if not transport_enum:
            return
        template = self.command_builder.get_template(template_name)
        if not template:
            self._append_log(f"[오류] 등록되지 않은 템플릿: {template_name}")
            return

        resolved_params = dict(params)
        resolved_params["address"] = self._resolve_address(transport_enum, resolved_params)
        try:
            payload = self.command_builder.build(
                template,
                transport_enum,
                address=resolved_params.get("address"),
                channel=resolved_params.get("channel"),
            )
        except Exception as exc:  # pragma: no cover - UI level feedback
            self._append_log(f"[오류] 명령 생성 실패: {exc}")
            self.statusBar().showMessage("명령 생성 실패", 5000)
            return

        self._send_payload(template_name, transport_enum, payload, resolved_params)

    def _handle_manual_command(self, raw: str, transport: TransportType | object) -> None:
        transport_enum = self._normalize_transport(transport)
        if not transport_enum:
            return
        try:
            payload = self.command_builder.build_manual(raw)
        except Exception as exc:
            self._append_log(f"[오류] 수동 명령 변환 실패: {exc}")
            self.statusBar().showMessage("수동 명령 오류", 5000)
            return
        self._send_payload("수동 명령", transport_enum, payload, {})

    def _handle_config_command(self, label: str, transport: TransportType | object, params: dict) -> None:
        transport_enum = self._normalize_transport(transport)
        if not transport_enum:
            return
        try:
            payload = self.command_builder.build_controller_config(
                target_address=params.get("target", "FFFFFF"),
                transport=transport_enum,
                command=params.get("command", ""),
                new_address=params.get("new_address"),
                ip=params.get("ip"),
                port=params.get("port"),
            )
        except Exception as exc:
            self._append_log(f"[오류] 설정 명령 생성 실패: {exc}")
            self.statusBar().showMessage("설정 명령 오류", 5000)
            return
        self._send_payload(label, transport_enum, payload, params)

    def _send_payload(
        self,
        label: str,
        transport: TransportType,
        payload: bytes,
        params: dict | None,
    ) -> None:
        params = params or {}
        if transport is TransportType.RS485 and not params.get("address"):
            params["address"] = self._resolve_address(transport, params)
        if transport is TransportType.BLE and not params.get("address"):
            params["address"] = self._resolve_address(transport, params)

        if not self._ensure_transport_ready(transport, params):
            return

        hex_repr = payload.hex().upper()
        self._append_log(f"[{transport.value.upper()}] {label} 전송: {hex_repr}")
        expect_response = transport is TransportType.BLE
        try:
            result = self.comm_manager.send_command(transport, payload, expect_response=expect_response)
        except RS485Error as exc:
            self._append_log(f"[오류][RS485] 전송 실패: {exc}")
            self.statusBar().showMessage("RS485 전송 실패", 5000)
            return
        except BLETransportError as exc:
            message = str(exc)
            if "시간이 초과" in message:
                self._append_log(f"[BLE] 응답 없음 (타임아웃)")
                self.statusBar().showMessage("BLE 응답 없음", 3000)
                return
            self._append_log(f"[오류][BLE] 전송 실패: {message}")
            self.statusBar().showMessage("BLE 전송 실패", 5000)
            return
        except Exception as exc:  # pragma: no cover - defensive
            self._append_log(f"[오류] 전송 실패: {exc}")
            self.statusBar().showMessage("전송 실패", 5000)
            return

        self._handle_command_result(label, result)

    def _normalize_transport(self, transport: TransportType | object) -> TransportType | None:
        if isinstance(transport, TransportType):
            return transport
        try:
            return TransportType(str(getattr(transport, "value", transport)).lower())
        except Exception:  # pragma: no cover - defensive
            self._append_log(f"[오류] 전송 방식 해석 실패: {transport}")
            return None

    def _resolve_address(self, transport: TransportType, params: dict) -> str:
        address = params.get("address")
        if address:
            return address
        if transport is TransportType.RS485:
            rs_config = self.settings_tab.get_rs485_config()
            if rs_config.get("device_address"):
                return rs_config["device_address"]
        if transport is TransportType.BLE:
            ble_config = self.settings_tab.get_ble_config()
            if ble_config.get("protocol_address"):
                return ble_config["protocol_address"]
        return "FFFFFF"

    def _handle_command_result(self, template_name: str, result: CommandResult) -> None:
        transport_name = result.transport.value.upper()
        self.statusBar().showMessage(f"{template_name} 명령 전송 완료", 3000)
        if result.received_bytes:
            hex_resp = result.received_bytes.hex().upper()
            self._append_log(f"[{transport_name}] 응답: {hex_resp}")
            if self.response_monitor_tab:
                self.response_monitor_tab.append_raw(hex_resp)
            try:
                parsed = self.response_parser.parse(result.received_bytes)
            except Exception as exc:
                if self.response_monitor_tab:
                    self.response_monitor_tab.append_parsed(f"파싱 실패: {exc}")
                return

            lines = [
                f"주소: {parsed.address}",
                f"명령 유형: 0x{parsed.command_type:02X}",
                f"명령 코드: 0x{parsed.command_code:02X}",
                f"Payload: {parsed.payload_hex}",
            ]
            if parsed.faults:
                lines.append("이상: " + ", ".join(parsed.faults))
            if parsed.notes:
                lines.extend(parsed.notes)
            if self.response_monitor_tab:
                self.response_monitor_tab.append_parsed("\n".join(lines))
        else:
            self._append_log(f"[{transport_name}] 응답 없음 (전송 완료)")

    def _ensure_transport_ready(self, transport: TransportType, params: dict) -> bool:
        if transport is TransportType.RS485:
            if self.comm_manager.rs485_connected:
                return True
            config = self.settings_tab.get_rs485_config()
            rs_params = params.setdefault("rs485", {})
            fallback = rs_params.get("port")
            if not config.get("port") and fallback:
                self.settings_tab.rs485_port_field.setText(fallback)
                config["port"] = fallback
            if not config.get("port"):
                self._append_log("[오류] RS485 포트가 설정되지 않았습니다.")
                self.statusBar().showMessage("RS485 포트 미설정", 5000)
                return False
            if not params.get("address") and config.get("device_address"):
                params["address"] = config.get("device_address")
            rs_params.setdefault("port", config.get("port"))
            rs_params.setdefault("baud", str(config.get("baudrate", 9600)))
            rs_params.setdefault("parity", config.get("parity", "N"))
            try:
                settings = RS485Settings(
                    port=config["port"],
                    baudrate=int(config.get("baudrate", 9600)),
                    parity=config.get("parity", "N")[0].upper(),
                    timeout=float(config.get("timeout", 1.0)),
                )
                self.comm_manager.connect_rs485(settings)
                self.settings_tab.set_rs485_status("연결됨", ok=True)
                self._append_log(f"[RS485] 자동 연결 완료 ({settings.port})")
                return True
            except RS485Error as exc:
                self.settings_tab.set_rs485_status(str(exc), ok=False)
                self._append_log(f"[오류][RS485] 연결 실패: {exc}")
                return False

        if transport is TransportType.BLE:
            if self.comm_manager.ble_connected:
                return True
            config = self.settings_tab.get_ble_config()
            ble_params = params.setdefault("ble", {})
            fallback = ble_params.get("device_identifier")
            if not config.get("device_identifier") and fallback:
                self.settings_tab.ble_device_identifier_field.setText(fallback)
                config["device_identifier"] = fallback
            if not config.get("device_identifier"):
                self._append_log("[오류] BLE 장치 식별자가 설정되지 않았습니다.")
                self.statusBar().showMessage("BLE 식별자 미설정", 5000)
                return False
            try:
                settings = BLESettings(
                    address=config.get("device_identifier") or None,
                    device_name=config.get("device_name") or None,
                    service_uuid=config.get("service_uuid") or None,
                    write_uuid=config.get("write_uuid") or None,
                    notify_uuid=config.get("notify_uuid") or None,
                    cccd_uuid=config.get("cccd_uuid") or None,
                    write_with_response=bool(config.get("write_with_response", True)),
                    scan_timeout=float(config.get("scan_timeout", 6.0)),
                )
                self.comm_manager.connect_ble(settings)
                self.settings_tab.set_ble_status("연결됨", ok=True)
                self.settings_tab.apply_ble_settings(settings)
                self._append_log(f"[BLE] 자동 연결 완료 ({settings.address})")
                if not params.get("address") and config.get("protocol_address"):
                    params["address"] = config.get("protocol_address")
                ble_params.setdefault("device_identifier", config.get("device_identifier"))
                if config.get("device_name"):
                    ble_params.setdefault("device_name", config.get("device_name"))
                if settings.service_uuid:
                    ble_params.setdefault("service_uuid", settings.service_uuid)
                if settings.notify_uuid:
                    ble_params.setdefault("notify_uuid", settings.notify_uuid)
                if settings.write_uuid:
                    ble_params.setdefault("write_uuid", settings.write_uuid)
                if settings.cccd_uuid:
                    ble_params.setdefault("cccd_uuid", settings.cccd_uuid)
                if config.get("protocol_address"):
                    ble_params.setdefault("protocol_address", config.get("protocol_address"))
                return True
            except BLETransportError as exc:
                self.settings_tab.set_ble_status(str(exc), ok=False)
                self._append_log(f"[오류][BLE] 연결 실패: {exc}")
                return False

        return False

    def _on_rs485_connect(self, config: dict) -> None:
        try:
            settings = RS485Settings(
                port=config.get("port"),
                baudrate=int(config.get("baudrate", 9600)),
                parity=config.get("parity", "N")[0].upper(),
                timeout=float(config.get("timeout", 1.0)),
            )
            if not settings.port:
                raise RS485Error("포트가 비어 있습니다.")
            self.comm_manager.connect_rs485(settings)
        except RS485Error as exc:
            self.settings_tab.set_rs485_status(str(exc), ok=False)
            self._append_log(f"[오류][RS485] 연결 실패: {exc}")
            return
        self.settings_tab.set_rs485_status("연결됨", ok=True)
        self._append_log(f"[RS485] 연결 완료 ({settings.port})")

    def _on_rs485_disconnect(self) -> None:
        self.comm_manager.disconnect_rs485()
        self.settings_tab.set_rs485_status("미연결", ok=False)
        self._append_log("[RS485] 연결 해제")

    def _on_ble_connect(self, config: dict) -> None:
        try:
            if not config.get("device_identifier") and not config.get("device_name"):
                raise BLETransportError("BLE 장치 식별자가 비어 있습니다.")
            settings = BLESettings(
                address=config.get("device_identifier") or None,
                device_name=config.get("device_name") or None,
                service_uuid=config.get("service_uuid"),
                write_uuid=config.get("write_uuid"),
                notify_uuid=config.get("notify_uuid"),
                cccd_uuid=config.get("cccd_uuid"),
                write_with_response=bool(config.get("write_with_response", True)),
                scan_timeout=float(config.get("scan_timeout", 6.0)),
            )
            self.comm_manager.connect_ble(settings)
        except BLETransportError as exc:
            self.settings_tab.set_ble_status(str(exc), ok=False)
            self._append_log(f"[오류][BLE] 연결 실패: {exc}")
            return
        self.settings_tab.set_ble_status("연결됨", ok=True)
        self.settings_tab.apply_ble_settings(settings)
        ident = config.get("device_identifier") or config.get("device_name")
        self._append_log(f"[BLE] 연결 완료 ({ident})")

    def _on_ble_disconnect(self) -> None:
        self.comm_manager.disconnect_ble()
        self.settings_tab.set_ble_status("미연결", ok=False)
        self._append_log("[BLE] 연결 해제")

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self.comm_manager.shutdown()
        super().closeEvent(event)
