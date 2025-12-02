#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
장치 관리 API
"""

from fastapi import APIRouter, HTTPException, status
from typing import List
from app.models.schemas import (
    DeviceCreate,
    DeviceUpdate,
    DeviceResponse,
    DeviceListResponse,
    MessageResponse
)
from app.services.device_store import (
    ensure_devices_file,
    load_devices_from_file,
    save_devices_to_file,
)

router = APIRouter()

# JSON 기반 저장소 (parking_lock_webserver/device.json)
devices_db = load_devices_from_file()


def reload_devices_from_disk():
    """device.json을 다시 읽어 메모리 저장소를 갱신"""
    global devices_db
    devices_db = load_devices_from_file()
    return devices_db


@router.get("", response_model=DeviceListResponse, summary="전체 장치 목록 조회")
async def get_devices(
    group: str = None,
    enabled: bool = None,
    limit: int = 100,
    offset: int = 0
):
    """
    등록된 전체 장치 목록을 조회합니다.
    
    - **group**: 그룹별 필터링 (선택)
    - **enabled**: 활성화 상태별 필터링 (선택)
    - **limit**: 최대 반환 개수 (기본 100)
    - **offset**: 시작 오프셋 (기본 0)
    """
    devices = list(devices_db.values())
    
    # 필터링
    if group:
        devices = [d for d in devices if d.get("group") == group]
    if enabled is not None:
        devices = [d for d in devices if d.get("enabled") == enabled]
    
    # 페이지네이션
    total = len(devices)
    devices = devices[offset:offset + limit]
    
    return DeviceListResponse(
        total=total,
        devices=devices
    )


@router.get("/{device_id}", response_model=DeviceResponse, summary="특정 장치 상세 조회")
async def get_device(device_id: str):
    """
    특정 장치의 상세 정보를 조회합니다.
    
    - **device_id**: 장치 ID (addr8)
    """
    if device_id not in devices_db:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device not found: {device_id}"
        )
    
    return devices_db[device_id]


@router.post("", response_model=DeviceResponse, status_code=status.HTTP_201_CREATED, summary="장치 등록")
async def create_device(device: DeviceCreate):
    """
    새로운 장치를 등록합니다.
    
    - **addr8**: 8자리 HEX 주소 (예: 0033ED4A)
    - **alias**: 별칭 (선택)
    - **group**: 그룹명 (선택)
    - **enabled**: 활성화 여부 (기본 true)
    """
    # 주소 정규화 (6자리면 00 prefix)
    addr8 = device.addr8.upper()
    if len(addr8) == 6:
        addr8 = "00" + addr8
    elif len(addr8) != 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Address must be 6 or 8 hex characters"
        )
    
    # 중복 체크
    if addr8 in devices_db:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Device already exists: {addr8}"
        )
    
    # 장치 생성
    device_data = {
        "id": addr8,
        "addr8": addr8,
        "alias": device.alias or "",
        "group": device.group or "",
        "enabled": device.enabled,
        "connection_state": "offline",
        "last_seen": None,
        "status": None,
        "statistics": {
            "total_commands": 0,
            "success_count": 0,
            "error_count": 0,
            "success_rate": 0.0
        }
    }
    
    devices_db[addr8] = device_data
    save_devices_to_file(devices_db)
    
    return device_data


@router.patch("/{device_id}", response_model=DeviceResponse, summary="장치 정보 수정")
async def update_device(device_id: str, device: DeviceUpdate):
    """
    장치 정보를 수정합니다.
    
    - **alias**: 별칭 (선택)
    - **group**: 그룹명 (선택)
    - **enabled**: 활성화 여부 (선택)
    """
    if device_id not in devices_db:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device not found: {device_id}"
        )
    
    device_data = devices_db[device_id]
    
    # 업데이트
    if device.alias is not None:
        device_data["alias"] = device.alias
    if device.group is not None:
        device_data["group"] = device.group
    if device.enabled is not None:
        device_data["enabled"] = device.enabled
    
    save_devices_to_file(devices_db)
    return device_data


@router.delete("/{device_id}", response_model=MessageResponse, summary="장치 삭제")
async def delete_device(device_id: str):
    """
    장치를 삭제합니다.
    
    - **device_id**: 장치 ID (addr8)
    """
    if device_id not in devices_db:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device not found: {device_id}"
        )
    
    del devices_db[device_id]
    save_devices_to_file(devices_db)
    
    return MessageResponse(
        message=f"Device deleted successfully: {device_id}"
    )
