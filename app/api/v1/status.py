#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
상태 조회 API
"""

from fastapi import APIRouter, HTTPException, status
from datetime import datetime
from app.models.schemas import StatusResponse, StatusListResponse, DeviceStatus

router = APIRouter()


@router.get("", response_model=StatusListResponse, summary="전체 장치 상태 조회")
async def get_all_status(refresh: bool = False):
    """
    전체 장치의 상태를 조회합니다.
    
    - **refresh**: true면 RS485로 즉시 조회, false면 캐시 반환 (기본 false)
    
    ## 참고
    - 자동 갱신이 활성화되어 있으면 주기적으로 상태가 업데이트됩니다.
    - refresh=true 시 응답 시간이 길어질 수 있습니다 (60대 기준 약 2-3초).
    """
    # TODO: 실제 SerialCommWorker에서 상태 가져오기
    
    devices = [
        StatusResponse(
            device_id="0033ED4A",
            addr8="0033ED4A",
            alias="A구역-01",
            timestamp=datetime.now(),
            connection_state="online",
            status=DeviceStatus(
                lock_state="up",
                lock_state_raw=16,
                vehicle_present=False,
                battery_voltage=12.6,
                battery_percent=95,
                signal_strength=18,
                fault_code=0,
                faults=[],
                up_angle=79,
                last_update=datetime.now()
            )
        )
    ]
    
    return StatusListResponse(
        timestamp=datetime.now(),
        total_devices=len(devices),
        online=len([d for d in devices if d.connection_state == "online"]),
        offline=len([d for d in devices if d.connection_state == "offline"]),
        devices=devices
    )


@router.get("/{device_id}", response_model=StatusResponse, summary="특정 장치 상태 조회")
async def get_device_status(device_id: str, refresh: bool = False):
    """
    특정 장치의 상태를 조회합니다.
    
    - **device_id**: 장치 ID (addr8)
    - **refresh**: true면 RS485로 즉시 조회, false면 캐시 반환
    """
    # TODO: 실제 SerialCommWorker에서 상태 가져오기
    
    return StatusResponse(
        device_id=device_id,
        addr8=device_id,
        alias="A구역-01",
        timestamp=datetime.now(),
        connection_state="online",
        status=DeviceStatus(
            lock_state="up",
            lock_state_raw=16,
            vehicle_present=False,
            battery_voltage=12.6,
            battery_percent=95,
            signal_strength=18,
            fault_code=0,
            faults=[],
            up_angle=79,
            last_update=datetime.now()
        )
    )


@router.get("/group/{group_name}", response_model=StatusListResponse, summary="그룹별 상태 조회")
async def get_group_status(group_name: str):
    """
    특정 그룹의 모든 장치 상태를 조회합니다.
    
    - **group_name**: 그룹명 (예: A구역)
    """
    # TODO: 그룹별 필터링 구현
    
    return StatusListResponse(
        timestamp=datetime.now(),
        total_devices=0,
        online=0,
        offline=0,
        devices=[]
    )

