"""Command builder for RS485 and BLE frames."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable


class TransportType(str, Enum):
    RS485 = "rs485"
    BLE = "ble"


@dataclass(slots=True)
class CommandTemplate:
    """Describe a command template derived from the specification."""

    name: str
    command_type: int
    command_code: int
    description: str = ""
    address: str = "FFFFFF"
    channel: int = 0x00
    payload: bytes = b""


class CommandBuilder:
    """Construct frames for RS485 and BLE transports."""

    RS485_HEADER = bytes.fromhex("EB90")
    BLE_WAKEUP = b"12345678"

    def __init__(self) -> None:
        self._templates: dict[str, CommandTemplate] = {}

    def register_templates(self, templates: Iterable[CommandTemplate]) -> None:
        for template in templates:
            self._templates[template.name] = template

    def template_names(self) -> list[str]:
        return sorted(self._templates.keys())

    def get_template(self, name: str) -> CommandTemplate | None:
        return self._templates.get(name)

    def build_from_template(
        self,
        name: str,
        transport: TransportType,
        *,
        address: str | None = None,
        payload: bytes | None = None,
        channel: int | None = None,
    ) -> bytes:
        template = self._templates.get(name)
        if not template:
            raise ValueError(f"등록되지 않은 템플릿: {name}")
        return self.build(
            template,
            transport,
            address=address or template.address,
            payload=payload or template.payload,
            channel=channel if channel is not None else template.channel,
        )

    def build(
        self,
        template: CommandTemplate,
        transport: TransportType,
        *,
        address: str | None = None,
        payload: bytes | None = None,
        channel: int | None = None,
    ) -> bytes:
        frame = bytearray()
        frame.extend(self.RS485_HEADER)
        frame.append(self._normalize_byte(channel if channel is not None else template.channel))
        frame.extend(self._parse_hex_address(address or template.address))
        frame.append(self._normalize_byte(template.command_type))
        frame.append(self._normalize_byte(template.command_code))
        if payload:
            frame.extend(payload)

        if transport is TransportType.RS485:
            return bytes(frame)
        if transport is TransportType.BLE:
            return self.BLE_WAKEUP + bytes(frame)
        raise ValueError(f"지원하지 않는 전송 방식: {transport}")

    def build_manual(self, raw: str) -> bytes:
        """Convert manual hex/ASCII input into bytes."""
        raw = raw.strip()
        if not raw:
            raise ValueError("명령 문자열이 비어 있습니다.")
        if all(ch in " 0123456789ABCDEFabcdef" for ch in raw):
            cleaned = raw.replace(" ", "").replace("\n", "")
            if len(cleaned) % 2 != 0:
                cleaned = "0" + cleaned
            return bytes.fromhex(cleaned)
        return raw.encode("utf-8")

    def build_controller_config(
        self,
        *,
        target_address: str,
        transport: TransportType,
        command: str,
        new_address: str | None = None,
        ip: str | None = None,
        port: int | None = None,
    ) -> bytes:
        target = self._parse_hex_address(target_address).hex().upper()
        prefix = ""
        if transport is TransportType.BLE:
            prefix = self.BLE_WAKEUP.decode("ascii")

        command = command.upper()
        body = f"EB90{target}{command}"

        if command == "1DLK":
            if not new_address:
                raise ValueError("새로운 장치 주소가 필요합니다.")
            payload = new_address.replace(" ", "").upper()
            self._parse_hex_address(payload)  # validation for 3 bytes
            data = payload + "##"
        elif command == "1DIP":
            if not ip or port is None:
                raise ValueError("IP와 포트가 필요합니다.")
            data = f'"{ip}",{int(port)}##'
        else:
            raise ValueError("지원하지 않는 설정 명령입니다.")

        ascii_command = prefix + body + data
        return ascii_command.encode("ascii")

    @staticmethod
    def to_hex(data: bytes) -> str:
        return data.hex().upper()

    @staticmethod
    def _parse_hex_address(address: str) -> bytes:
        cleaned = address.replace(" ", "").replace("0x", "").upper()
        if len(cleaned) != 6:
            raise ValueError("주소는 3바이트(6 HEX) 여야 합니다.")
        return bytes.fromhex(cleaned)

    @staticmethod
    def _normalize_byte(value: int) -> int:
        if not 0 <= value <= 0xFF:
            raise ValueError("1바이트 범위를 벗어난 값입니다.")
        return value
