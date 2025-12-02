#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RS485 포트 설정을 JSON 파일로 관리
"""

import json
from pathlib import Path
from typing import Dict

_BASE_DIR = Path(__file__).resolve().parents[2]  # .../parking_lock_webserver
PORT_FILE = _BASE_DIR / "port.json"


def ensure_port_file() -> Path:
    """port.json이 없으면 기본값으로 생성"""
    if not PORT_FILE.exists():
        PORT_FILE.write_text(
            json.dumps(
                {
                    "port": "/dev/ttyUSB0",
                    "baud": 9600,
                    "term": "\r\n"
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    return PORT_FILE


def load_port_config() -> Dict[str, str]:
    """port.json을 읽어 포트 설정 반환"""
    ensure_port_file()
    try:
        data = json.loads(PORT_FILE.read_text())
    except Exception:
        data = {}
    return {
        "port": data.get("port", "/dev/ttyUSB0"),
        "baud": int(data.get("baud", 9600)),
        "term": data.get("term", "\r\n"),
    }


def save_port_config(port: str, baud: int = 9600, term: str = "\r\n"):
    """포트 설정 저장"""
    payload = {"port": port, "baud": baud, "term": term}
    PORT_FILE.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
