#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
시리얼 통신 워커

백그라운드에서 RS485 통신을 처리하는 QThread 워커
기존 rs485_gate_console_manual.py의 로직을 재사용
"""

import time
import serial
from typing import Optional, List
from dataclasses import dataclass

try:
    from PyQt5.QtCore import QThread, pyqtSignal
except ImportError:
    print("ERROR: PyQt5가 필요합니다. 설치: pip install PyQt5")
    raise

# 기존 프로토콜 함수들 import
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from rs485_gate_console_manual import (
    AppConfig,
    send_frame,
    send_with_retry,
    parse_status_v2,
    is_status_line,
    CMDS,
    now_ms,
)


class SerialCommWorker(QThread):
    """
    시리얼 통신을 백그라운드에서 처리하는 워커 스레드
    
    UI 블로킹 없이 장치들과 통신하며, 결과를 시그널로 전달
    """
    
    # 시그널 정의
    status_updated = pyqtSignal(str, dict)      # (addr8, status_dict)
    error_occurred = pyqtSignal(str, str)       # (addr8, error_message)
    connection_changed = pyqtSignal(bool)       # (is_connected)
    log_message = pyqtSignal(str, str)          # (level, message) level: INFO/WARN/ERROR
    
    def __init__(self, port: str, baud: int = 9600, term: str = "\r\n"):
        """
        시리얼 통신 워커 초기화
        
        Args:
            port: 시리얼 포트 (예: /dev/ttyUSB0)
            baud: 통신 속도 (기본 9600)
            term: 명령 종료 문자 (기본 \r\n)
        """
        super().__init__()
        
        self.port = port
        self.baud = baud
        self.term = term
        self.timeout = 1.0
        self.rx_timeout = 4.5
        
        self._running = False
        self._ser: Optional[serial.Serial] = None
        self._device_addrs: List[str] = []
        self._auto_refresh = False
        self._refresh_interval = 3.0  # 초
    
    def set_devices(self, addrs: List[str]):
        """
        모니터링할 장치 주소 목록 설정
        
        Args:
            addrs: 8자리 HEX 주소 목록
        """
        self._device_addrs = addrs.copy()
    
    def set_auto_refresh(self, enabled: bool, interval: float = 3.0):
        """
        자동 갱신 설정
        
        Args:
            enabled: 자동 갱신 활성화 여부
            interval: 갱신 주기 (초)
        """
        self._auto_refresh = enabled
        self._refresh_interval = max(1.0, interval)
    
    def run(self):
        """
        스레드 메인 루프
        
        시리얼 포트 연결 후 자동 갱신이 활성화되어 있으면
        주기적으로 장치 상태를 조회
        """
        self._running = True
        
        try:
            # 시리얼 포트 오픈
            self._ser = serial.Serial(
                self.port,
                self.baud,
                timeout=self.timeout
            )
            self.connection_changed.emit(True)
            self.log_message.emit("INFO", f"시리얼 포트 연결 성공: {self.port} @ {self.baud}bps")
            
            # 메인 루프
            while self._running:
                if self._auto_refresh and self._device_addrs:
                    # 모든 장치 상태 조회
                    for addr in self._device_addrs:
                        if not self._running:
                            break
                        self._query_device(addr)
                    
                    # 갱신 주기만큼 대기
                    time.sleep(self._refresh_interval)
                else:
                    # 자동 갱신 꺼져 있으면 짧게 대기
                    time.sleep(0.1)
        
        except serial.SerialException as e:
            self.log_message.emit("ERROR", f"시리얼 통신 오류: {e}")
            self.connection_changed.emit(False)
        
        finally:
            if self._ser and self._ser.is_open:
                self._ser.close()
                self.connection_changed.emit(False)
                self.log_message.emit("INFO", "시리얼 포트 연결 종료")
    
    def stop(self):
        """스레드 정지"""
        self._running = False
        self.wait()
    
    def _query_device(self, addr8: str):
        """
        장치 상태 조회 (확장 상태 + 기본 상태)
        
        Args:
            addr8: 8자리 HEX 주소
        """
        if not self._ser or not self._ser.is_open:
            return
        
        try:
            cfg = AppConfig(
                port=self.port,
                baud=self.baud,
                addr8=addr8,
                term=self.term,
                timeout=self.timeout,
                rx_timeout=self.rx_timeout,
            )
            
            # 확장 상태 조회 (0033)
            lines1 = send_with_retry(
                self._ser, cfg, CMDS["extq"],
                tag="extq",
                expect_regex=r"(1ACF01FF|CF01FF)",
                max_retry=2
            )
            
            # 기본 상태 조회 (0101)
            lines2 = send_with_retry(
                self._ser, cfg, CMDS["query"],
                tag="query",
                expect_regex=r"(FF[0-9A-F]{8}000000000101|0101)",
                max_retry=2
            )
            
            all_lines = lines1 + lines2
            
            # 상태 파싱
            last_stat = None
            for ln in all_lines:
                if is_status_line(ln):
                    last_stat = parse_status_v2(ln)
            
            if last_stat:
                self.status_updated.emit(addr8, last_stat)
                self.log_message.emit("INFO", f"[{addr8}] 상태 조회 성공")
            else:
                self.error_occurred.emit(addr8, "상태 응답 없음")
                self.log_message.emit("WARN", f"[{addr8}] 상태 응답 없음")
        
        except Exception as e:
            self.error_occurred.emit(addr8, str(e))
            self.log_message.emit("ERROR", f"[{addr8}] 조회 오류: {e}")
    
    def send_command(self, addr8: str, cmd_name: str, param: str = "") -> bool:
        """
        장치에 명령 전송 (외부 호출용)
        
        Args:
            addr8: 8자리 HEX 주소
            cmd_name: 명령 이름 (CMDS 키)
            param: 추가 파라미터 (HEX 문자열)
            
        Returns:
            성공 여부
        """
        if not self._ser or not self._ser.is_open:
            self.log_message.emit("ERROR", "시리얼 포트가 열려있지 않습니다")
            return False
        
        try:
            cfg = AppConfig(
                port=self.port,
                baud=self.baud,
                addr8=addr8,
                term=self.term,
                timeout=self.timeout,
                rx_timeout=self.rx_timeout,
            )
            
            cmd_hex = CMDS.get(cmd_name, "")
            if not cmd_hex:
                self.log_message.emit("ERROR", f"알 수 없는 명령: {cmd_name}")
                return False
            
            cmd_hex += param
            
            # 명령 전송
            lines = send_frame(self._ser, cfg, cmd_hex, tag=cmd_name)
            
            self.log_message.emit("INFO", f"[{addr8}] {cmd_name} 명령 전송 완료")
            
            # 명령 후 상태 재조회
            time.sleep(0.5)
            self._query_device(addr8)
            
            return True
        
        except Exception as e:
            self.log_message.emit("ERROR", f"[{addr8}] 명령 전송 오류: {e}")
            return False


