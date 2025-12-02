#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pydantic 스키마 정의
"""

from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from enum import Enum


# ==================== 공통 ====================

class MessageResponse(BaseModel):
    """일반 메시지 응답"""
    message: str


# ==================== 장치 ====================

class DeviceBase(BaseModel):
    """장치 기본 정보"""
    addr8: str = Field(..., description="8자리 HEX 주소 (예: 0033ED4A)")
    alias: Optional[str] = Field(None, description="별칭 (예: A구역-01)")
    group: Optional[str] = Field(None, description="그룹명 (예: A구역)")
    enabled: bool = Field(True, description="활성화 여부")


class DeviceCreate(DeviceBase):
    """장치 생성"""
    pass


class DeviceUpdate(BaseModel):
    """장치 수정"""
    alias: Optional[str] = None
    group: Optional[str] = None
    enabled: Optional[bool] = None


class DeviceStatus(BaseModel):
    """장치 상태"""
    lock_state: Optional[str] = Field(None, description="잠금 상태 (up/down/moving/error)")
    lock_state_raw: Optional[int] = None
    vehicle_present: bool = Field(False, description="차량 감지 여부")
    battery_voltage: Optional[float] = Field(None, description="배터리 전압 (V)")
    battery_percent: Optional[int] = Field(None, description="배터리 잔량 (%)")
    signal_strength: Optional[int] = Field(None, description="신호 강도 (0-31)")
    fault_code: Optional[int] = Field(None, description="고장 코드")
    faults: List[str] = Field(default_factory=list, description="고장 내용")
    up_angle: Optional[int] = Field(None, description="올림 각도 (도)")
    last_update: Optional[datetime] = None


class DeviceStatistics(BaseModel):
    """장치 통계"""
    total_commands: int = 0
    success_count: int = 0
    error_count: int = 0
    success_rate: float = 0.0


class DeviceResponse(DeviceBase):
    """장치 응답"""
    id: str
    connection_state: str = Field("offline", description="연결 상태 (online/offline/error)")
    last_seen: Optional[datetime] = None
    status: Optional[DeviceStatus] = None
    statistics: Optional[DeviceStatistics] = None
    
    class Config:
        from_attributes = True


class DeviceListResponse(BaseModel):
    """장치 목록 응답"""
    total: int
    devices: List[DeviceResponse]


# ==================== 상태 ====================

class StatusResponse(BaseModel):
    """상태 응답"""
    device_id: str
    addr8: str
    alias: Optional[str] = None
    timestamp: datetime
    connection_state: str
    status: DeviceStatus


class StatusListResponse(BaseModel):
    """상태 목록 응답"""
    timestamp: datetime
    total_devices: int
    online: int
    offline: int
    devices: List[StatusResponse]


# ==================== 명령 ====================

class CommandMode(str, Enum):
    """명령 모드"""
    FORCE = "force"      # 강제 (모드3)
    SENSOR = "sensor"    # 센서 (모드2)


class AlarmDuration(str, Enum):
    """경보 지속 시간"""
    SHORT = "short"      # 2초
    LONG = "long"        # 50초


class CommandRequest(BaseModel):
    """명령 요청"""
    device_ids: List[str] = Field(..., description="대상 장치 ID 목록")
    wait_completion: bool = Field(False, description="완료까지 대기 여부")


class RaiseCommandRequest(CommandRequest):
    """올리기 명령"""
    mode: CommandMode = Field(CommandMode.FORCE, description="올리기 모드")


class LowerCommandRequest(CommandRequest):
    """내리기 명령"""
    mode: CommandMode = Field(CommandMode.FORCE, description="내리기 모드")


class AlarmCommandRequest(CommandRequest):
    """경보 명령"""
    duration: AlarmDuration = Field(AlarmDuration.SHORT, description="경보 지속 시간")


class CommandResponse(BaseModel):
    """명령 응답"""
    command_id: str
    status: str = Field("queued", description="상태 (queued/processing/completed/failed)")
    devices: List[str]
    command: str
    created_at: datetime


# ==================== 설정 ====================

class AngleSettingRequest(BaseModel):
    """각도 설정 요청"""
    device_ids: List[str]
    angle: int = Field(..., ge=0, le=255, description="각도 (0-255)")
    wait_completion: bool = False


class HeartbeatSettingRequest(BaseModel):
    """하트비트 설정 요청"""
    device_ids: List[str]
    seconds: int = Field(..., ge=20, description="하트비트 주기 (10초 단위, 최소 20초)")
    wait_completion: bool = False


class BounceSettingRequest(BaseModel):
    """반동각 설정 요청 (0.1도 단위)"""
    device_ids: List[str]
    tenth_deg: int = Field(..., ge=0, le=255, description="반동각 (0.1도 단위, 0=비활성)")
    wait_completion: bool = False


class ShakeSettingRequest(BaseModel):
    """흔들림 감도 설정 요청 (1도 단위, 1 이상)"""
    device_ids: List[str]
    deg: int = Field(..., ge=1, le=255, description="흔들림 감도 (1도 단위, 1~255)")
    wait_completion: bool = False


class FeedbackSettingRequest(BaseModel):
    """명령 피드백 활성화 설정"""
    device_ids: List[str]
    enable: bool
    wait_completion: bool = False


class SolarSettingRequest(BaseModel):
    """태양광 검사 설정"""
    device_ids: List[str]
    enable: bool
    wait_completion: bool = False


# ==================== 시스템 ====================

class SerialConfig(BaseModel):
    """시리얼 설정"""
    port: str
    baudrate: int
    timeout: float
    rx_timeout: float
    auto_refresh_enabled: bool
    auto_refresh_interval: int
    connected: bool


class HealthResponse(BaseModel):
    """헬스체크 응답"""
    status: str = Field("healthy", description="시스템 상태")
    timestamp: datetime
    version: str
    components: dict
    metrics: dict


# ==================== 통계 ====================

class SystemStatistics(BaseModel):
    """시스템 통계"""
    period: str
    timestamp: datetime
    devices: dict
    commands: dict
    status_distribution: dict
    battery: dict
    signal: dict
