#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
상태 조회 API
"""

from fastapi import APIRouter, HTTPException, status
from datetime import datetime
from app.models.schemas import StatusResponse, StatusListResponse, DeviceStatus
from app.api.v1 import devices

router = APIRouter()


def _to_status_response(dev: dict) -> StatusResponse:
    """devices_db의 엔트리를 StatusResponse로 변환"""
    ts = datetime.now()
    status_obj = dev.get("status")
    if status_obj:
        status_payload = DeviceStatus(**status_obj)
    else:
        status_payload = None

    return StatusResponse(
        device_id=dev["addr8"],
        addr8=dev["addr8"],
        alias=dev.get("alias", ""),
        timestamp=ts,
        connection_state=dev.get("connection_state", "offline"),
        status=status_payload,
    )


@router.get("", response_model=StatusListResponse, summary="전체 장치 상태 조회")
async def get_all_status(refresh: bool = False):
    """
    전체 장치의 상태를 조회합니다.
    
    - **refresh**: true면 RS485로 즉시 조회, false면 캐시 반환 (현재는 캐시/저장 값 사용)
    """
    devices_list = [_to_status_response(d) for d in devices.devices_db.values()]
    return StatusListResponse(
        timestamp=datetime.now(),
        total_devices=len(devices_list),
        online=len([d for d in devices_list if d.connection_state == "online"]),
        offline=len([d for d in devices_list if d.connection_state == "offline"]),
        devices=devices_list,
    )


@router.get("/{device_id}", response_model=StatusResponse, summary="특정 장치 상태 조회")
async def get_device_status(device_id: str, refresh: bool = False):
    """
    특정 장치의 상태를 조회합니다.
    
    - **device_id**: 장치 ID (addr8)
    - **refresh**: true면 RS485로 즉시 조회, false면 캐시 반환 (현재는 저장 값 사용)
    """
    dev = devices.devices_db.get(device_id)
    if not dev:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device not found: {device_id}",
        )
    return _to_status_response(dev)


@router.get("/group/{group_name}", response_model=StatusListResponse, summary="그룹별 상태 조회")
async def get_group_status(group_name: str):
    """
    특정 그룹의 모든 장치 상태를 조회합니다.
    
    - **group_name**: 그룹명 (예: A구역)
    """
    filtered = [
        d for d in devices.devices_db.values() if d.get("group", "") == group_name
    ]
    devices_list = [_to_status_response(d) for d in filtered]
    return StatusListResponse(
        timestamp=datetime.now(),
        total_devices=len(devices_list),
        online=len([d for d in devices_list if d.connection_state == "online"]),
        offline=len([d for d in devices_list if d.connection_state == "offline"]),
        devices=devices_list,
    )
