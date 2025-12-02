#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
장치 정보를 JSON 파일로 저장/로드하는 유틸리티
"""

import json
from pathlib import Path
from typing import Dict, Any


# 프로젝트 루트 기준 parking_lock_webserver/device.json
_BASE_DIR = Path(__file__).resolve().parents[2]  # .../parking_lock_webserver
DEVICES_FILE = _BASE_DIR / "device.json"


def ensure_devices_file() -> Path:
    """device.json이 없으면 생성하고 경로를 반환"""
    DEVICES_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not DEVICES_FILE.exists():
        DEVICES_FILE.write_text(json.dumps({"devices": []}, indent=2, ensure_ascii=False))
    return DEVICES_FILE


def load_devices_from_file() -> Dict[str, dict]:
    """device.json에서 장치 목록을 읽어 dict로 반환 (키: addr8)"""
    ensure_devices_file()
    try:
        data = json.loads(DEVICES_FILE.read_text())
    except Exception:
        data = {"devices": []}

    devices: Dict[str, dict] = {}
    for entry in data.get("devices", []):
        addr = entry.get("addr8") or entry.get("id")
        if not addr:
            continue
        addr8 = addr.upper()
        if len(addr8) == 6:
            addr8 = f"00{addr8}"
        elif len(addr8) != 8:
            continue

        # 기본값 보정
        device_data: Dict[str, Any] = {
            "id": addr8,
            "addr8": addr8,
            "alias": entry.get("alias", ""),
            "group": entry.get("group", ""),
            "enabled": bool(entry.get("enabled", True)),
            "connection_state": entry.get("connection_state", "offline"),
            "last_seen": entry.get("last_seen"),
            "status": entry.get("status"),
            "statistics": entry.get(
                "statistics",
                {
                    "total_commands": 0,
                    "success_count": 0,
                    "error_count": 0,
                    "success_rate": 0.0,
                },
            ),
        }
        devices[addr8] = device_data

    return devices


def save_devices_to_file(devices: Dict[str, dict]) -> None:
    """현재 devices dict를 device.json에 저장"""
    ensure_devices_file()
    payload = {"devices": sorted(devices.values(), key=lambda x: x.get("addr8", ""))}
    DEVICES_FILE.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
