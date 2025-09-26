"""RS485 transport implementation using pyserial."""

from __future__ import annotations

from dataclasses import dataclass

import serial


class RS485Error(RuntimeError):
    """Raised when RS485 operations fail."""


@dataclass(slots=True)
class RS485Settings:
    """Configuration for RS485 connections."""

    port: str
    baudrate: int = 9600
    parity: str = "N"
    timeout: float = 1.0


class RS485Transport:
    """Provide synchronous read/write access to an RS485 serial port."""

    def __init__(self, settings: RS485Settings) -> None:
        self.settings = settings
        self._serial: serial.Serial | None = None

    def connect(self) -> None:
        """Open the underlying serial port."""
        if self._serial and self._serial.is_open:
            return
        try:
            self._serial = serial.Serial(
                port=self.settings.port,
                baudrate=self.settings.baudrate,
                parity=self._resolve_parity(self.settings.parity),
                timeout=self.settings.timeout,
                stopbits=serial.STOPBITS_ONE,
                bytesize=serial.EIGHTBITS,
            )
        except serial.SerialException as exc:  # pragma: no cover - hardware dependent
            raise RS485Error(str(exc)) from exc

    def disconnect(self) -> None:
        """Close the serial port if open."""
        if self._serial and self._serial.is_open:
            self._serial.close()
        self._serial = None

    def send(self, payload: bytes) -> int:
        """Send bytes over RS485."""
        ser = self._ensure_open()
        try:
            return ser.write(payload)
        except serial.SerialException as exc:  # pragma: no cover - hardware dependent
            raise RS485Error(str(exc)) from exc

    def read(self, size: int = 256) -> bytes:
        """Read bytes from RS485."""
        ser = self._ensure_open()
        try:
            return ser.read(size)
        except serial.SerialException as exc:  # pragma: no cover - hardware dependent
            raise RS485Error(str(exc)) from exc

    def _ensure_open(self) -> serial.Serial:
        if not self._serial or not self._serial.is_open:
            raise RS485Error("RS485 연결이 활성화되어 있지 않습니다.")
        return self._serial

    @staticmethod
    def _resolve_parity(parity: str) -> str:
        mapping = {
            "N": serial.PARITY_NONE,
            "E": serial.PARITY_EVEN,
            "O": serial.PARITY_ODD,
        }
        return mapping.get(parity.upper(), serial.PARITY_NONE)
