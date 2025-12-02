#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
등록된 장치들을 주기적으로 상태 조회하는 폴러 (스텁)
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional

from app.core.config import settings
from app.api.v1 import devices
from app.services.device_store import save_devices_to_file
from app.services.rs485_service import rs485_service
from app.services.status_mapper import map_status

logger = logging.getLogger(__name__)

_poller_task: Optional[asyncio.Task] = None
_stop_event = asyncio.Event()


async def _poll_once():
    """등록된 장치를 한 번씩 순회하며 RS485 상태를 조회"""
    changed = False
    now = datetime.utcnow().isoformat()
    for dev in devices.devices_db.values():
        if not dev.get("enabled", True):
            continue

        prev_state = dev.get("connection_state", "offline")
        status_raw = await rs485_service.query_status(dev["addr8"])
        status = map_status(status_raw) if status_raw else None
        success = status is not None

        stats = dev.get("statistics") or {}
        stats["total_commands"] = stats.get("total_commands", 0) + 1
        if success:
            dev["connection_state"] = "online"
            dev["last_seen"] = now
            stats["success_count"] = stats.get("success_count", 0) + 1
            dev["status"] = status
        else:
            dev["connection_state"] = "offline"
            stats["error_count"] = stats.get("error_count", 0) + 1
        # 성공률 계산
        total = max(stats.get("total_commands", 0), 1)
        stats["success_rate"] = round(
            (stats.get("success_count", 0) / total) * 100, 1
        )
        dev["statistics"] = stats

        if dev.get("connection_state") != prev_state:
            changed = True
        if success:
            changed = True

    if changed:
        save_devices_to_file(devices.devices_db)


async def _poll_loop():
    """주기적으로 상태 조회를 실행"""
    interval = max(settings.TIMECOUNT_MS, 500) / 1000.0  # 최소 0.5초
    logger.info("Starting poller loop (interval %.3fs)", interval)
    while not _stop_event.is_set():
        try:
            await _poll_once()
        except Exception as e:
            logger.exception("Poller error: %s", e)
        await asyncio.wait_for(_stop_event.wait(), timeout=interval)
    logger.info("Poller loop stopped")


def start_poller():
    """폴러 태스크 시작"""
    global _poller_task
    if _poller_task and not _poller_task.done():
        return _poller_task
    _stop_event.clear()
    _poller_task = asyncio.create_task(_poll_loop())
    return _poller_task


async def stop_poller():
    """폴러 태스크 정지"""
    _stop_event.set()
    if _poller_task:
        try:
            await _poller_task
        except asyncio.CancelledError:
            pass
