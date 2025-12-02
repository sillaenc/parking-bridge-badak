#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
제어 명령 API
"""

from fastapi import APIRouter, HTTPException, status
from datetime import datetime
import uuid
from app.models.schemas import (
    CommandRequest,
    RaiseCommandRequest,
    LowerCommandRequest,
    AlarmCommandRequest,
    CommandResponse,
    AngleSettingRequest,
    HeartbeatSettingRequest,
    BounceSettingRequest,
    ShakeSettingRequest,
    FeedbackSettingRequest,
    SolarSettingRequest,
)
from app.services.rs485_service import rs485_service
from app.api.v1 import devices
from app.services.device_store import save_devices_to_file

router = APIRouter()

def _result(dev_ids, ok_map):
    all_ok = all(ok_map.values()) if ok_map else False
    status_str = "completed" if all_ok else "partial" if any(ok_map.values()) else "failed"
    return CommandResponse(
        command_id=str(uuid.uuid4()),
        status=status_str,
        devices=dev_ids,
        command="",
        created_at=datetime.now()
    )


@router.post("/query", response_model=CommandResponse, summary="상태 조회 명령")
async def query_command(cmd: CommandRequest):
    """
    장치 상태를 조회합니다 (확장 상태 0033 + 기본 상태 0101).
    
    - **device_ids**: 대상 장치 ID 목록
    - **wait_completion**: 완료까지 대기 여부 (기본 false)
    """
    ok_map = {}
    for d in cmd.device_ids:
        status_raw = await rs485_service.query_status(d)
        ok_map[d] = status_raw is not None
        if status_raw and d in devices.devices_db:
            from app.services.status_mapper import map_status
            devices.devices_db[d]["status"] = map_status(status_raw)
            devices.devices_db[d]["connection_state"] = "online"
            devices.devices_db[d]["last_seen"] = datetime.utcnow().isoformat()
    save_devices_to_file(devices.devices_db)
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "query"
    return resp


@router.post("/raise", response_model=CommandResponse, summary="올리기 명령")
async def raise_command(cmd: RaiseCommandRequest):
    """
    차단판을 올립니다.
    
    - **device_ids**: 대상 장치 ID 목록
    - **mode**: 올리기 모드
        - `force`: 강제 올림 (모드3, 차량 감지 무시) - 기본값
        - `sensor`: 센서 올림 (모드2, 차량 감지 시만)
    - **wait_completion**: 완료까지 대기 여부
    
    ## 참고
    - 강제 모드(force)는 차량 유무와 관계없이 즉시 올립니다.
    - 센서 모드(sensor)는 차량이 감지된 경우에만 올립니다.
    """
    ok_map = {}
    for d in cmd.device_ids:
        ok_map[d] = await (rs485_service.cmd_raise(d) if cmd.mode == "force" else rs485_service.cmd_sensor_raise(d))
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "up" if cmd.mode == "force" else "up_sensor"
    return resp


@router.post("/lower", response_model=CommandResponse, summary="내리기 명령")
async def lower_command(cmd: LowerCommandRequest):
    """
    차단판을 내립니다.
    
    - **device_ids**: 대상 장치 ID 목록
    - **mode**: 내리기 모드
        - `force`: 강제 내림 (모드3, 자동 올림 비활성화) - 기본값
        - `sensor`: 센서 내림 (모드2)
    - **wait_completion**: 완료까지 대기 여부
    
    ## 참고
    - 강제 모드(force)는 내린 후 자동으로 올라가지 않습니다.
    """
    ok_map = {}
    for d in cmd.device_ids:
        ok_map[d] = await (rs485_service.cmd_lower(d) if cmd.mode == "force" else rs485_service.cmd_sensor_lower(d))
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "down" if cmd.mode == "force" else "down_sensor"
    return resp


@router.post("/reset", response_model=CommandResponse, summary="초기화 명령 (모드3 전환)")
async def reset_command(cmd: CommandRequest):
    """
    장치를 초기화합니다 (모드3로 전환, 내리고 휴면).
    
    - **device_ids**: 대상 장치 ID 목록
    - **wait_completion**: 완료까지 대기 여부
    
    ## 참고
    - 초기화 후 차단판이 내려가고 백엔드 제어 모드로 전환됩니다.
    - 차량이 감지되어도 자동으로 올라가지 않습니다.
    - 수동으로 "올리기" 명령을 보내야 합니다.
    """
    ok_map = {d: await rs485_service.cmd_init_mode3(d) for d in cmd.device_ids}
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "init_mode3"
    return resp


@router.post("/alarm", response_model=CommandResponse, summary="경보 명령")
async def alarm_command(cmd: AlarmCommandRequest):
    """
    경보를 발생시킵니다.
    
    - **device_ids**: 대상 장치 ID 목록
    - **duration**: 경보 지속 시간
        - `short`: 짧은 경보 (2초) - 기본값
        - `long`: 긴 경보 (약 50초)
    - **wait_completion**: 완료까지 대기 여부
    """
    ok_map = {}
    for d in cmd.device_ids:
        if cmd.duration == "short":
            ok_map[d] = await rs485_service.cmd_alarm_short(d)
        else:
            ok_map[d] = await rs485_service.cmd_alarm_long(d)
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "alarm" if cmd.duration == "short" else "alarm_long"
    return resp


@router.post("/alarm/cancel", response_model=CommandResponse, summary="경보 취소")
async def alarm_cancel_command(cmd: CommandRequest):
    """
    경보를 즉시 취소합니다.
    
    - **device_ids**: 대상 장치 ID 목록
    """
    ok_map = {d: await rs485_service.cmd_alarm_cancel(d) for d in cmd.device_ids}
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "alarm_cancel"
    return resp


@router.post("/angle/up", response_model=CommandResponse, summary="상승각(C7) 설정")
async def set_up_angle(cmd: AngleSettingRequest):
    ok_map = {d: await rs485_service.cmd_set_up_angle(d, cmd.angle) for d in cmd.device_ids}
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "set_angle_top"
    return resp


@router.post("/angle/mid", response_model=CommandResponse, summary="중간각(C8) 설정")
async def set_mid_angle(cmd: AngleSettingRequest):
    ok_map = {d: await rs485_service.cmd_set_mid_angle(d, cmd.angle) for d in cmd.device_ids}
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "set_angle_mid"
    return resp


@router.post("/bounce", response_model=CommandResponse, summary="반동각(F8) 설정 (0.1도 단위)")
async def set_bounce(cmd: BounceSettingRequest):
    ok_map = {d: await rs485_service.cmd_set_bounce(d, cmd.tenth_deg) for d in cmd.device_ids}
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "set_bounce"
    return resp


@router.post("/heartbeat", response_model=CommandResponse, summary="하트비트(F5) 설정 (10초 단위)")
async def set_heartbeat(cmd: HeartbeatSettingRequest):
    hb_10s = max(2, int(cmd.seconds / 10))
    ok_map = {d: await rs485_service.cmd_set_heartbeat(d, hb_10s) for d in cmd.device_ids}
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "set_heartbeat"
    return resp


@router.post("/shake", response_model=CommandResponse, summary="흔들림 감도(F9) 설정")
async def set_shake(cmd: ShakeSettingRequest):
    ok_map = {d: await rs485_service.cmd_set_shake(d, cmd.deg) for d in cmd.device_ids}
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "set_shake"
    return resp


@router.post("/feedback", response_model=CommandResponse, summary="명령 피드백(C5) 설정")
async def set_feedback(cmd: FeedbackSettingRequest):
    ok_map = {d: await rs485_service.cmd_set_feedback(d, int(cmd.enable)) for d in cmd.device_ids}
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "set_feedback"
    return resp


@router.post("/solar", response_model=CommandResponse, summary="태양광 검사(C6) 설정")
async def set_solar(cmd: SolarSettingRequest):
    ok_map = {d: await rs485_service.cmd_set_solar(d, int(cmd.enable)) for d in cmd.device_ids}
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "set_solar"
    return resp


@router.post("/reboot", response_model=CommandResponse, summary="재부팅(0312)")
async def reboot(cmd: CommandRequest):
    ok_map = {d: await rs485_service.cmd_reboot(d) for d in cmd.device_ids}
    resp = _result(cmd.device_ids, ok_map)
    resp.command = "reboot"
    return resp


@router.post("/broadcast", response_model=CommandResponse, summary="전체 장치 일괄 제어")
async def broadcast_command(
    command: str,
    group: str = None,
    exclude_device_ids: list = [],
    confirm: bool = False
):
    """
    전체 장치 또는 특정 그룹에 일괄 명령을 전송합니다.
    
    - **command**: 명령 (raise/lower/reset/alarm 등)
    - **group**: 특정 그룹만 (선택)
    - **exclude_device_ids**: 제외할 장치 ID (선택)
    - **confirm**: 안전 확인 (필수, true여야 함)
    
    ## ⚠️ 주의
    - 이 명령은 여러 장치에 동시에 영향을 줍니다.
    - confirm=true를 반드시 포함해야 합니다.
    """
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Broadcast command requires confirm=true"
        )
    
    # TODO: 대상 장치 목록 필터링 로직 필요
    return CommandResponse(
        command_id=str(uuid.uuid4()),
        status="queued",
        devices=[],  # TODO: 실제 대상 장치 목록
        command=command,
        created_at=datetime.now()
    )
