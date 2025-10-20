#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
장치 데이터 모델

RS485 주차 차단기 장치의 상태 및 정보를 관리하는 데이터 모델
"""

from dataclasses import dataclass, field
from typing import Optional, List
from datetime import datetime
from enum import Enum


class LockState(Enum):
    """잠금 상태 열거형"""
    MOVING = 0x00           # 승강 중
    UP = 0x10              # 정상 올림
    DOWN = 0x20            # 정상 내림
    DOWN_SLEEP = 0x22      # 잠금 내리고 휴면
    TEMP_SLEEP = 0x23      # 임시 휴면
    UP_OBSTACLE = 0x1F     # 장애물 후 올림
    DOWN_OBSTACLE = 0x2F   # 장애물 후 내림
    ERROR = 0xFF           # 이상

    def to_korean(self) -> str:
        """한글 표현 반환"""
        mapping = {
            self.MOVING: "승강 중",
            self.UP: "정상 올림",
            self.DOWN: "정상 내림",
            self.DOWN_SLEEP: "내림(휴면)",
            self.TEMP_SLEEP: "임시 휴면",
            self.UP_OBSTACLE: "장애물 후 올림",
            self.DOWN_OBSTACLE: "장애물 후 내림",
            self.ERROR: "이상",
        }
        return mapping.get(self, "알 수 없음")


class ConnectionState(Enum):
    """통신 상태"""
    ONLINE = "online"       # 정상 통신
    OFFLINE = "offline"     # 통신 끊김
    ERROR = "error"         # 통신 오류


@dataclass
class DeviceStatus:
    """
    장치 상태 정보
    
    RS485 프로토콜에서 수신한 상태 데이터를 저장
    """
    # 기본 상태
    lock_state: Optional[LockState] = None
    lock_state_raw: Optional[int] = None
    
    # 차량 감지
    vehicle_present: bool = False
    vehicle_type: Optional[str] = None
    vehicle_state: Optional[str] = None
    
    # 배터리 정보
    battery_voltage: Optional[float] = None      # V
    battery_percent: Optional[int] = None        # %
    
    # 신호 및 통신
    signal_strength: Optional[int] = None
    
    # 고장 정보
    fault_code: Optional[int] = None
    faults: List[str] = field(default_factory=list)
    
    # 각도 정보
    up_angle: Optional[int] = None               # 현재 올림 각도
    
    # 시퀀스 정보
    parking_seq: Optional[int] = None
    packet_seq: Optional[int] = None
    
    # 타임스탬프
    last_update: Optional[datetime] = None
    
    # 원시 데이터
    raw_data: Optional[dict] = None

    def is_healthy(self) -> bool:
        """장치가 정상 상태인지 확인"""
        return (
            self.fault_code == 0 or self.fault_code is None
        ) and (
            self.battery_voltage is None or self.battery_voltage > 11.0
        ) and (
            self.signal_strength is None or self.signal_strength >= 10
        )

    def has_warning(self) -> bool:
        """주의 상태 확인 (배터리 약함, 신호 약함)"""
        battery_low = (
            self.battery_voltage is not None and 
            11.0 <= self.battery_voltage < 11.8
        )
        signal_weak = (
            self.signal_strength is not None and 
            8 <= self.signal_strength < 12
        )
        return battery_low or signal_weak

    def has_error(self) -> bool:
        """오류 상태 확인"""
        has_fault = self.fault_code is not None and self.fault_code > 0
        battery_critical = (
            self.battery_voltage is not None and 
            self.battery_voltage < 11.0
        )
        signal_critical = (
            self.signal_strength is not None and 
            self.signal_strength < 8
        )
        return has_fault or battery_critical or signal_critical


@dataclass
class Device:
    """
    RS485 주차 차단기 장치 모델
    
    장치의 고유 정보와 현재 상태를 관리
    """
    # 고유 정보
    addr8: str                          # 8자리 HEX 주소 (예: 0033ED4A)
    alias: str = ""                     # 사용자 지정 별칭 (예: "A구역-01")
    group: str = ""                     # 그룹명 (예: "A구역")
    
    # 현재 상태
    status: DeviceStatus = field(default_factory=DeviceStatus)
    connection_state: ConnectionState = ConnectionState.OFFLINE
    
    # 통신 설정
    enabled: bool = True                # 모니터링 활성화 여부
    
    # 통계
    total_commands: int = 0             # 총 명령 수
    success_count: int = 0              # 성공 횟수
    error_count: int = 0                # 오류 횟수
    last_error: Optional[str] = None    # 마지막 오류 메시지

    def get_display_name(self) -> str:
        """표시용 이름 반환 (별칭 우선, 없으면 주소)"""
        return self.alias if self.alias else self.addr8

    def get_success_rate(self) -> float:
        """통신 성공률 반환 (0.0 ~ 1.0)"""
        if self.total_commands == 0:
            return 0.0
        return self.success_count / self.total_commands

    def increment_success(self):
        """성공 카운트 증가"""
        self.total_commands += 1
        self.success_count += 1
        self.connection_state = ConnectionState.ONLINE

    def increment_error(self, error_msg: str = ""):
        """오류 카운트 증가"""
        self.total_commands += 1
        self.error_count += 1
        self.last_error = error_msg
        if self.error_count >= 3:
            self.connection_state = ConnectionState.OFFLINE

    def update_status(self, status_data: dict):
        """
        상태 데이터로 장치 상태 업데이트
        
        Args:
            status_data: parse_status_v2() 함수의 반환값
        """
        # 잠금 상태
        lock_raw = status_data.get('lock_state_raw')
        if lock_raw is not None:
            try:
                self.status.lock_state = LockState(lock_raw)
            except ValueError:
                self.status.lock_state = None
            self.status.lock_state_raw = lock_raw
        
        # 차량 정보
        self.status.vehicle_present = status_data.get('vehicle_present', False)
        self.status.vehicle_type = status_data.get('vehicle_type')
        self.status.vehicle_state = status_data.get('vehicle_state')
        
        # 배터리
        self.status.battery_voltage = status_data.get('vbat_value')
        self.status.battery_percent = status_data.get('battery_percent')
        
        # 신호
        self.status.signal_strength = status_data.get('signal')
        
        # 고장
        fault_raw_str = status_data.get('fault_raw', '0x00')
        try:
            if isinstance(fault_raw_str, str):
                self.status.fault_code = int(fault_raw_str, 16)
            else:
                self.status.fault_code = int(fault_raw_str)
        except (ValueError, TypeError):
            self.status.fault_code = 0
        
        self.status.faults = status_data.get('faults', [])
        
        # 각도
        self.status.up_angle = status_data.get('up_deg')
        
        # 시퀀스
        self.status.parking_seq = status_data.get('parking_seq')
        self.status.packet_seq = status_data.get('packet_seq')
        
        # 타임스탬프
        self.status.last_update = datetime.now()
        
        # 원시 데이터 보관
        self.status.raw_data = status_data
        
        # 성공 카운트
        self.increment_success()

    def get_status_color(self) -> str:
        """
        상태에 따른 색상 반환
        
        Returns:
            색상 코드: 'green', 'yellow', 'red', 'gray'
        """
        if self.connection_state == ConnectionState.OFFLINE:
            return 'gray'
        
        if self.status.has_error():
            return 'red'
        
        if self.status.has_warning():
            return 'yellow'
        
        return 'green'

    def to_dict(self) -> dict:
        """JSON 직렬화를 위한 딕셔너리 변환"""
        return {
            'addr8': self.addr8,
            'alias': self.alias,
            'group': self.group,
            'enabled': self.enabled,
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'Device':
        """딕셔너리에서 장치 객체 생성"""
        return cls(
            addr8=data.get('addr8', ''),
            alias=data.get('alias', ''),
            group=data.get('group', ''),
            enabled=data.get('enabled', True),
        )


