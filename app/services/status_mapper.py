#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
parse_status_v2 결과를 DeviceStatus 형태로 매핑
"""

from datetime import datetime
from typing import Optional, Dict, Any


def map_status(raw: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    try:
        fault_raw = raw.get("fault_raw")
        fault_code = None
        if isinstance(fault_raw, str) and fault_raw.lower().startswith("0x"):
            fault_code = int(fault_raw, 16)
        elif isinstance(fault_raw, int):
            fault_code = fault_raw

        return {
            "lock_state": raw.get("lock_state"),
            "lock_state_raw": raw.get("lock_state_raw"),
            "vehicle_present": bool(raw.get("vehicle_present", False)),
            "battery_voltage": raw.get("vbat_value"),
            "battery_percent": raw.get("battery_percent"),
            "signal_strength": raw.get("signal"),
            "fault_code": fault_code,
            "faults": raw.get("faults", []),
            "up_angle": raw.get("up_deg"),
            "last_update": datetime.utcnow().isoformat(),
        }
    except Exception:
        return None
