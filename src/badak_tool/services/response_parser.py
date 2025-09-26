"""Response parser for RS485/BLE frames."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


FAULT_FLAGS: Dict[int, str] = {
    7: "차단판 고착",
    6: "차단판 승강 시간 초과",
    5: "차단판 흔들림",
    4: "차단판 장애물",
    3: "탐침 통신 고장",
    2: "각도 센서 고장",
    1: "마이크로웨이브 레이더 고장",
    0: "지자기 센서 고장",
}


@dataclass(slots=True)
class ParsedResponse:
    """Structured representation of a device response."""

    address: str
    command_type: int
    command_code: int
    payload_hex: str
    faults: List[str]
    notes: List[str]


class ResponseParser:
    """Decode device responses into domain objects."""

    HEADER = bytes.fromhex("EB90")

    def parse(self, frame: bytes) -> ParsedResponse:
        if len(frame) < 8:
            raise ValueError("프레임 길이가 너무 짧습니다.")
        if not frame.startswith(self.HEADER):
            raise ValueError("프레임 헤더가 일치하지 않습니다.")

        channel = frame[2]
        address_hex = frame[3:6].hex().upper()
        command_type = frame[6]
        command_code = frame[7]
        payload = frame[8:]

        faults = self._extract_faults(payload)
        notes: List[str] = []
        if payload:
            notes.append(f"Payload length: {len(payload)} bytes")
        notes.append(f"Channel: {channel}")

        return ParsedResponse(
            address=address_hex,
            command_type=command_type,
            command_code=command_code,
            payload_hex=payload.hex().upper(),
            faults=faults,
            notes=notes,
        )

    def _extract_faults(self, payload: bytes) -> List[str]:
        if not payload:
            return []
        fault_byte = payload[-1]
        active = []
        for bit, description in FAULT_FLAGS.items():
            if fault_byte & (1 << bit):
                active.append(description)
        return active
