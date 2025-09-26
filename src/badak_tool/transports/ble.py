"""BLE transport implementation using bleak."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Optional

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError


class BLETransportError(RuntimeError):
    """Raised when BLE transport operations fail."""


@dataclass(slots=True)
class BLESettings:
    """Configuration for BLE connections."""

    address: Optional[str] = None
    device_name: Optional[str] = None
    service_uuid: Optional[str] = None
    write_uuid: Optional[str] = None
    notify_uuid: Optional[str] = None
    cccd_uuid: Optional[str] = None
    mtu: Optional[int] = None
    write_with_response: bool = True
    scan_timeout: float = 6.0


class BLETransport:
    """Asynchronous BLE transport wrapper around BleakClient."""

    def __init__(self, settings: BLESettings) -> None:
        self.settings = settings
        self._client: Optional[BleakClient] = None
        self._notify_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._logger = logging.getLogger(__name__)

    async def connect(self) -> None:
        if self._client and self._client.is_connected:
            return
        address = await self._resolve_address()
        self._client = BleakClient(address)
        try:
            await self._client.connect()
            if self.settings.mtu:
                await self._client.exchange_mtu(self.settings.mtu)

            discovered = await self._discover_characteristics()
            if discovered.get("service_uuid") and not self.settings.service_uuid:
                self.settings.service_uuid = discovered["service_uuid"]
            if discovered.get("notify_uuid") and not self.settings.notify_uuid:
                self.settings.notify_uuid = discovered["notify_uuid"]
            if discovered.get("write_uuid") and not self.settings.write_uuid:
                self.settings.write_uuid = discovered["write_uuid"]
            if discovered.get("cccd_uuid") and not self.settings.cccd_uuid:
                self.settings.cccd_uuid = discovered["cccd_uuid"]

            if self.settings.notify_uuid:
                await self._client.start_notify(self.settings.notify_uuid, self._handle_notification)
            if self.settings.cccd_uuid:
                await self._enable_cccd()
        except BleakError as exc:  # pragma: no cover - hardware dependent
            raise BLETransportError(str(exc)) from exc

    async def disconnect(self) -> None:
        if not self._client:
            return
        try:
            if self.settings.notify_uuid:
                await self._client.stop_notify(self.settings.notify_uuid)
            await self._client.disconnect()
        except BleakError as exc:  # pragma: no cover - hardware dependent
            raise BLETransportError(str(exc)) from exc
        finally:
            self._client = None

    async def send(self, payload: bytes, response: Optional[bool] = None) -> None:
        client = self._ensure_connected()
        if not self.settings.write_uuid:
            raise BLETransportError("쓰기 특성 UUID가 설정되어 있지 않습니다.")
        wants_response = self.settings.write_with_response if response is None else response
        try:
            try:
                await client.write_gatt_char(self.settings.write_uuid, payload, response=wants_response)
            except BleakError:
                if wants_response:
                    await client.write_gatt_char(self.settings.write_uuid, payload, response=False)
                else:
                    raise
        except BleakError as exc:  # pragma: no cover - hardware dependent
            raise BLETransportError(str(exc)) from exc

    async def read(self, timeout: float = 5.0) -> bytes:
        try:
            return await asyncio.wait_for(self._notify_queue.get(), timeout)
        except asyncio.TimeoutError as exc:
            raise BLETransportError("BLE 알림 수신 시간이 초과되었습니다.") from exc

    def _handle_notification(self, _handle: int, data: bytearray) -> None:
        self._notify_queue.put_nowait(bytes(data))

    def _ensure_connected(self) -> BleakClient:
        if not self._client or not self._client.is_connected:
            raise BLETransportError("BLE 연결이 활성화되어 있지 않습니다.")
        return self._client

    async def _resolve_address(self) -> str:
        if self.settings.address:
            return self.settings.address
        if not self.settings.device_name:
            raise BLETransportError("BLE 장치 식별자 또는 광고 이름이 필요합니다.")
        candidates = await BleakScanner.discover(timeout=self.settings.scan_timeout)
        name_lower = self.settings.device_name.lower()
        for device in candidates:
            if device.address and name_lower in (device.name or "").lower():
                self.settings.address = device.address
                return device.address
        raise BLETransportError("지정한 이름과 일치하는 BLE 장치를 찾지 못했습니다.")

    async def _enable_cccd(self) -> None:
        client = self._ensure_connected()
        if not self.settings.cccd_uuid:
            return
        try:
            await client.write_gatt_descriptor(self.settings.cccd_uuid, b"\x01\x00")
        except BleakError as exc:  # pragma: no cover - hardware dependent
            self._logger.warning("CCCD 활성화 실패(%s): %s", self.settings.cccd_uuid, exc)

    async def _discover_characteristics(self) -> dict[str, str]:
        client = self._ensure_connected()
        services = None
        try:
            if hasattr(client, "get_services"):
                services = await client.get_services()  # type: ignore[call-arg]
        except AttributeError:
            services = None
        except BleakError as exc:  # pragma: no cover
            self._logger.debug("BLE 서비스 조회 실패: %s", exc)
            services = None

        if services is None:
            services = getattr(client, "services", None)
        if not services:
            return {}

        found: dict[str, str] = {}
        for service in services:
            suuid = service.uuid.lower()
            if suuid.endswith("fff0") and "service_uuid" not in found:
                found["service_uuid"] = service.uuid

            for char in service.characteristics:
                cuuid = char.uuid.lower()
                props = {p.lower() for p in getattr(char, "properties", [])}

                if cuuid.endswith("fff1") and "notify_uuid" not in found:
                    found["notify_uuid"] = char.uuid
                if cuuid.endswith("fff2") and "write_uuid" not in found:
                    found["write_uuid"] = char.uuid

                if "notify" in props and "notify_uuid" not in found:
                    found["notify_uuid"] = char.uuid
                if ("write" in props or "write-without-response" in props) and "write_uuid" not in found:
                    found["write_uuid"] = char.uuid

                for desc in getattr(char, "descriptors", []):
                    duuid = desc.uuid.lower()
                    if duuid.endswith("2902") and "cccd_uuid" not in found:
                        found["cccd_uuid"] = desc.uuid

        return found
