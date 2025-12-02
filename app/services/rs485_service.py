#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
parking_lock_system의 RS485 기능을 웹서버에서 재사용하기 위한 서비스
"""

import asyncio
import logging
from typing import Optional, Dict, Any, List
from datetime import datetime
from pathlib import Path
import sys
from threading import Lock

import serial

# parking_lock_system 모듈 경로 추가
_ROOT = Path(__file__).resolve().parents[2]  # .../parking_lock_webserver
_PARENT = _ROOT.parent  # 프로젝트 루트
if str(_PARENT) not in sys.path:
    sys.path.insert(0, str(_PARENT))

from parking_lock_system.rs485_gate_console_manual import (
    AppConfig,
    send_frame,
    send_with_retry,
    parse_status_v2,
    is_status_line,
    CMDS,
)
from app.core.config import settings
from app.services.port_store import load_port_config

logger = logging.getLogger(__name__)


class RS485Service:
    """
    포트를 한 번 열어두고 공유하며, asyncio 큐 기반 워커가 모든 명령/조회 처리
    """

    def __init__(self):
        cfg = load_port_config()
        self.port = cfg["port"]
        self.baud = cfg["baud"]
        self.term = cfg["term"]
        self.timeout = settings.SERIAL_TIMEOUT
        self.rx_timeout = settings.SERIAL_RX_TIMEOUT
        self._ser: Optional[serial.Serial] = None
        self._lock = Lock()
        self._queue: Optional[asyncio.Queue] = None
        self._worker_task: Optional[asyncio.Task] = None
        self._stop_event: Optional[asyncio.Event] = None

    def _make_cfg(self, addr8: str) -> AppConfig:
        return AppConfig(
            port=self.port,
            baud=self.baud,
            addr8=addr8,
            term=self.term,
            timeout=self.timeout,
            rx_timeout=self.rx_timeout,
        )

    def _get_serial(self) -> Optional[serial.Serial]:
        if self._ser and self._ser.is_open:
            return self._ser
        try:
            self._ser = serial.Serial(self.port, self.baud, timeout=self.timeout)
            logger.info("Serial opened: %s @ %sbps", self.port, self.baud)
            return self._ser
        except serial.SerialException as e:
            logger.warning("Serial open failed: %s", e)
            self._ser = None
            return None

    def close(self):
        """포트 닫기"""
        if self._ser and self._ser.is_open:
            try:
                self._ser.close()
            except Exception:
                pass
        self._ser = None

    async def start_worker(self):
        if self._worker_task and not self._worker_task.done():
            return
        self._queue = asyncio.Queue()
        self._stop_event = asyncio.Event()
        self._worker_task = asyncio.create_task(self._worker_loop())

    async def stop_worker(self):
        if self._stop_event:
            self._stop_event.set()
        if self._queue:
            await self._queue.put(None)
        if self._worker_task:
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        self.close()

    async def _worker_loop(self):
        while True:
            job = await self._queue.get()
            if job is None:
                break
            action = job["action"]
            future: asyncio.Future = job["future"]
            try:
                if action == "query":
                    res = self._do_query(job["addr"])
                    future.set_result(res)
                elif action == "cmd":
                    res = self._do_cmd(job["addr"], job["cmd"])
                    future.set_result(res)
                else:
                    future.set_result(False)
            except Exception as e:
                future.set_exception(e)
        logger.info("RS485 worker stopped")

    def _do_query(self, addr8: str, max_retry: int = 2) -> Optional[Dict[str, Any]]:
        cfg = self._make_cfg(addr8)
        ser = self._get_serial()
        if not ser:
            return None
        with self._lock:
            try:
                lines1 = send_with_retry(
                    ser,
                    cfg,
                    CMDS["extq"],
                    tag="extq",
                    expect_regex=r"(1ACF01FF|CF01FF|FF[0-9A-F]{8}000000000033)",
                    max_retry=max_retry,
                )
                lines2 = send_with_retry(
                    ser,
                    cfg,
                    CMDS["query"],
                    tag="query",
                    expect_regex=r"(FF[0-9A-F]{8}000000000101|0101)",
                    max_retry=max_retry,
                )
                all_lines = lines1 + lines2
                last_stat = None
                for ln in all_lines:
                    if is_status_line(ln):
                        last_stat = parse_status_v2(ln)
                return last_stat
            except serial.SerialException as e:
                logger.warning("Serial error on query %s: %s", addr8, e)
                self.close()
            except Exception as e:
                logger.warning("Query error %s: %s", addr8, e)
            return None

    def _do_cmd(self, addr8: str, cmd_hex: str) -> bool:
        cfg = self._make_cfg(addr8)
        ser = self._get_serial()
        if not ser:
            return False
        with self._lock:
            try:
                send_frame(ser, cfg, cmd_hex, tag=cmd_hex)
                return True
            except serial.SerialException as e:
                logger.warning("Serial error on cmd %s %s: %s", addr8, cmd_hex, e)
                self.close()
                return False
            except Exception as e:
                logger.warning("Cmd error %s %s: %s", addr8, cmd_hex, e)
                return False

    async def query_status(self, addr8: str) -> Optional[Dict[str, Any]]:
        if not self._queue:
            await self.start_worker()
        fut = asyncio.get_event_loop().create_future()
        await self._queue.put({"action": "query", "addr": addr8, "future": fut})
        return await fut

    async def send_simple(self, addr8: str, cmd_hex: str) -> bool:
        if not self._queue:
            await self.start_worker()
        fut = asyncio.get_event_loop().create_future()
        await self._queue.put({"action": "cmd", "addr": addr8, "cmd": cmd_hex, "future": fut})
        return await fut

    # 명령 래퍼들 (async)
    async def cmd_raise(self, addr8: str) -> bool:
        return await self.send_simple(addr8, CMDS["up"])

    async def cmd_lower(self, addr8: str) -> bool:
        return await self.send_simple(addr8, CMDS["down"])

    async def cmd_sensor_raise(self, addr8: str) -> bool:
        return await self.send_simple(addr8, CMDS["up_sensor"])

    async def cmd_sensor_lower(self, addr8: str) -> bool:
        return await self.send_simple(addr8, CMDS["down_sensor"])

    async def cmd_init_mode3(self, addr8: str) -> bool:
        return await self.send_simple(addr8, CMDS["init_mode3"])

    async def cmd_alarm_short(self, addr8: str) -> bool:
        return await self.send_simple(addr8, CMDS["alarm"])

    async def cmd_alarm_long(self, addr8: str) -> bool:
        return await self.send_simple(addr8, CMDS["alarm_long"])

    async def cmd_alarm_cancel(self, addr8: str) -> bool:
        return await self.send_simple(addr8, CMDS["alarm_cancel"])

    async def cmd_reboot(self, addr8: str) -> bool:
        return await self.send_simple(addr8, CMDS["reboot"])

    async def cmd_set_up_angle(self, addr8: str, deg: int) -> bool:
        deg = max(0, min(255, int(deg)))
        return await self.send_simple(addr8, f"{CMDS['set_up_angle']}{deg:02X}")

    async def cmd_set_mid_angle(self, addr8: str, deg: int) -> bool:
        deg = max(0, min(255, int(deg)))
        return await self.send_simple(addr8, f"{CMDS['set_mid_angle']}{deg:02X}")

    async def cmd_set_bounce(self, addr8: str, tenth_deg: int) -> bool:
        v = max(0, min(255, int(tenth_deg)))
        return await self.send_simple(addr8, f"{CMDS['set_bounce']}{v:02X}")

    async def cmd_set_heartbeat(self, addr8: str, hb_10s: int) -> bool:
        v = max(0, min(255, int(hb_10s)))
        return await self.send_simple(addr8, f"{CMDS['set_hb']}{v:02X}")

    async def cmd_set_feedback(self, addr8: str, enabled: int) -> bool:
        v = 1 if enabled else 0
        return await self.send_simple(addr8, f"{CMDS['set_feedback']}{v:02X}")

    async def cmd_set_solar(self, addr8: str, enabled: int) -> bool:
        v = 1 if enabled else 0
        return await self.send_simple(addr8, f"{CMDS['set_solar_check']}{v:02X}")

    async def cmd_set_shake(self, addr8: str, deg: int) -> bool:
        v = max(1, min(255, int(deg)))
        return await self.send_simple(addr8, f"{CMDS['set_shake_alarm']}{v:02X}")


rs485_service = RS485Service()
