#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
시스템 관리 API
"""

from fastapi import APIRouter
from datetime import datetime
from app.core.config import settings
from app.models.schemas import SerialConfig, HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse, summary="헬스체크")
async def health_check():
    """
    시스템 상태를 확인합니다.
    
    - 시스템 전반적인 상태
    - 각 구성 요소 상태
    - 주요 메트릭
    """
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now(),
        version=settings.VERSION,
        components={
            "serial_port": "connected",  # TODO: 실제 상태
            "worker_thread": "running",
        },
        metrics={
            "total_devices": 0,  # TODO: 실제 값
            "online_devices": 0,
            "commands_per_minute": 0,
            "avg_response_time_ms": 0
        }
    )


@router.get("/serial-config", response_model=SerialConfig, summary="시리얼 설정 조회")
async def get_serial_config():
    """
    현재 시리얼 포트 설정을 조회합니다.
    """
    return SerialConfig(
        port=settings.SERIAL_PORT,
        baudrate=settings.SERIAL_BAUDRATE,
        timeout=settings.SERIAL_TIMEOUT,
        rx_timeout=settings.SERIAL_RX_TIMEOUT,
        auto_refresh_enabled=settings.AUTO_REFRESH_ENABLED,
        auto_refresh_interval=settings.AUTO_REFRESH_INTERVAL,
        connected=True  # TODO: 실제 연결 상태
    )


@router.put("/serial-config", response_model=SerialConfig, summary="시리얼 설정 변경")
async def update_serial_config(config: SerialConfig):
    """
    시리얼 포트 설정을 변경합니다.
    
    ## ⚠️ 주의
    - 포트 변경 시 연결이 재시작됩니다.
    - 진행 중인 명령이 취소될 수 있습니다.
    """
    # TODO: SerialCommWorker 재시작
    
    return config

