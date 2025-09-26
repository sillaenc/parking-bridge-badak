"""Communication manager for RS485 and BLE transports."""

from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass
from typing import Any, Coroutine, Optional

from loguru import logger

from ..services.command_builder import TransportType
from ..transports.ble import BLESettings, BLETransport, BLETransportError
from ..transports.rs485 import RS485Settings, RS485Transport, RS485Error


@dataclass(slots=True)
class CommandResult:
    """Represents the outcome of a command transmission."""

    transport: TransportType
    sent_bytes: bytes
    received_bytes: bytes


class CommunicationManager:
    """Manage RS485 and BLE transport lifecycles."""

    def __init__(self) -> None:
        self._rs485: Optional[RS485Transport] = None
        self._rs485_settings: Optional[RS485Settings] = None

        self._ble: Optional[BLETransport] = None
        self._ble_settings: Optional[BLESettings] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._loop_thread: Optional[threading.Thread] = None
        self._loop_lock = threading.Lock()

    # ------------------------------------------------------------------
    # RS485 management
    def connect_rs485(self, settings: RS485Settings) -> None:
        """Connect to RS485 using the provided settings."""

        if self._rs485:
            if self._rs485_settings == settings:
                logger.debug("RS485 already connected with identical settings")
                return
            self.disconnect_rs485()

        transport = RS485Transport(settings)
        transport.connect()
        self._rs485 = transport
        self._rs485_settings = settings
        logger.info("RS485 연결 성공: %s", settings.port)

    def disconnect_rs485(self) -> None:
        if self._rs485:
            try:
                self._rs485.disconnect()
            except RS485Error as exc:
                logger.warning("RS485 해제 중 오류: %s", exc)
            finally:
                self._rs485 = None
                self._rs485_settings = None

    @property
    def rs485_connected(self) -> bool:
        return self._rs485 is not None

    def send_rs485(self, payload: bytes, read_size: int = 256) -> bytes:
        if not self._rs485:
            raise RS485Error("RS485 연결이 활성화되어 있지 않습니다.")
        self._rs485.send(payload)
        return self._rs485.read(read_size)

    # ------------------------------------------------------------------
    # BLE management
    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        with self._loop_lock:
            if self._loop and self._loop_thread and self._loop_thread.is_alive():
                return self._loop

            loop = asyncio.new_event_loop()
            thread = threading.Thread(target=self._run_loop, args=(loop,), daemon=True)
            thread.start()
            self._loop = loop
            self._loop_thread = thread
            return loop

    @staticmethod
    def _run_loop(loop: asyncio.AbstractEventLoop) -> None:
        asyncio.set_event_loop(loop)
        loop.run_forever()

    def _run_coroutine(self, coro: Coroutine[Any, Any, Any]) -> Any:
        loop = self._ensure_loop()
        future = asyncio.run_coroutine_threadsafe(coro, loop)
        return future.result()

    def connect_ble(self, settings: BLESettings) -> None:
        if self._ble:
            if self._ble_settings == settings:
                logger.debug("BLE already connected with identical settings")
                return
            self.disconnect_ble()

        transport = BLETransport(settings)
        try:
            self._run_coroutine(transport.connect())
        except BLETransportError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise BLETransportError(str(exc)) from exc
        self._ble = transport
        self._ble_settings = settings
        logger.info("BLE 연결 성공: %s", settings.address)

    def disconnect_ble(self) -> None:
        if self._ble:
            try:
                self._run_coroutine(self._ble.disconnect())
            except BLETransportError as exc:
                logger.warning("BLE 해제 중 오류: %s", exc)
            finally:
                self._ble = None
                self._ble_settings = None

    @property
    def ble_connected(self) -> bool:
        return self._ble is not None

    def send_ble(self, payload: bytes, expect_response: bool = False, timeout: float = 5.0) -> bytes:
        if not self._ble:
            raise BLETransportError("BLE 연결이 활성화되어 있지 않습니다.")
        try:
            self._run_coroutine(self._ble.send(payload))
            if expect_response:
                return self._run_coroutine(self._ble.read(timeout=timeout))
        except BLETransportError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise BLETransportError(str(exc)) from exc
        return b""

    # ------------------------------------------------------------------
    def send_command(
        self,
        transport: TransportType,
        payload: bytes,
        *,
        read_size: int = 256,
        expect_response: bool | None = None,
    ) -> CommandResult:
        """Send a command via the specified transport."""

        if transport is TransportType.RS485:
            response = self.send_rs485(payload, read_size=read_size if read_size > 0 else 256)
            return CommandResult(transport=transport, sent_bytes=payload, received_bytes=response)

        if transport is TransportType.BLE:
            if expect_response is None:
                expect_response = False
            response = self.send_ble(payload, expect_response=expect_response)
            return CommandResult(transport=transport, sent_bytes=payload, received_bytes=response)

        raise ValueError(f"알 수 없는 전송 방식: {transport}")

    def shutdown(self) -> None:
        """Cleanly shut down transports and event loop."""

        self.disconnect_rs485()
        self.disconnect_ble()

        if self._loop and self._loop_thread:
            loop = self._loop
            try:
                loop.call_soon_threadsafe(loop.stop)
            except RuntimeError:
                pass
            self._loop_thread.join(timeout=1.0)
            self._loop = None
            self._loop_thread = None
