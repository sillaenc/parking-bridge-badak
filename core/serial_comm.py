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
from queue import Queue, Empty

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
    command_completed = pyqtSignal(str, str, bool)  # (addr8, cmd_name, success)
    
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
        
        # 커맨드 큐 (비블로킹 명령 처리용)
        self._command_queue = Queue()  # (addr8, cmd_name, param)
    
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
                # 1. 커맨드 큐 처리 (최우선)
                try:
                    queue_item = self._command_queue.get(block=False)
                    
                    # 타입에 따라 처리
                    if queue_item[0] == "single":
                        _, addr8, cmd_name, param = queue_item
                        self._execute_command(addr8, cmd_name, param)
                    elif queue_item[0] == "batch":
                        _, addr_list, cmd_name, param = queue_item
                        self._execute_command_batch(addr_list, cmd_name, param)
                except Empty:
                    pass  # 큐가 비어있으면 계속
                
                # 2. 자동 갱신 처리
                if self._auto_refresh and self._device_addrs:
                    # 모든 장치 상태 조회
                    for addr in self._device_addrs:
                        if not self._running:
                            break
                        
                        # 큐에 명령이 있으면 우선 처리
                        if not self._command_queue.empty():
                            break
                            
                        self._query_device(addr)
                    
                    # 갱신 주기만큼 대기 (단, 커맨드 큐 체크를 위해 짧게 나눔)
                    sleep_time = self._refresh_interval
                    while sleep_time > 0 and self._running:
                        time.sleep(min(0.1, sleep_time))
                        sleep_time -= 0.1
                        
                        # 대기 중에도 커맨드 큐 체크
                        if not self._command_queue.empty():
                            break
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
    
    def _execute_command(self, addr8: str, cmd_name: str, param: str = ""):
        """
        명령 실제 실행 (내부 메서드, 워커 스레드에서만 호출)
        
        Args:
            addr8: 8자리 HEX 주소
            cmd_name: 명령 이름 (CMDS 키)
            param: 추가 파라미터 (HEX 문자열)
        """
        if not self._ser or not self._ser.is_open:
            self.log_message.emit("ERROR", "시리얼 포트가 열려있지 않습니다")
            self.command_completed.emit(addr8, cmd_name, False)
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
            
            cmd_hex = CMDS.get(cmd_name, "")
            if not cmd_hex:
                self.log_message.emit("ERROR", f"알 수 없는 명령: {cmd_name}")
                self.command_completed.emit(addr8, cmd_name, False)
                return
            
            cmd_hex += param
            
            # 명령 전송
            lines = send_frame(self._ser, cfg, cmd_hex, tag=cmd_name)
            
            self.log_message.emit("INFO", f"[{addr8}] {cmd_name} 명령 전송 완료")
            
            # 명령 후 상태 재조회
            time.sleep(0.5)
            self._query_device(addr8)
            
            self.command_completed.emit(addr8, cmd_name, True)
        
        except Exception as e:
            self.log_message.emit("ERROR", f"[{addr8}] 명령 전송 오류: {e}")
            self.command_completed.emit(addr8, cmd_name, False)
    
    def _execute_command_batch(self, addr_list: List[str], cmd_name: str, param: str = ""):
        """
        여러 장치에 명령 동시 전송 (내부 메서드, 워커 스레드에서만 호출)
        
        RX 응답을 기다리지 않고 TX만 빠르게 순차 전송합니다.
        
        Args:
            addr_list: 8자리 HEX 주소 리스트
            cmd_name: 명령 이름 (CMDS 키)
            param: 추가 파라미터 (HEX 문자열)
        """
        if not self._ser or not self._ser.is_open:
            self.log_message.emit("ERROR", "시리얼 포트가 열려있지 않습니다")
            for addr in addr_list:
                self.command_completed.emit(addr, cmd_name, False)
            return
        
        cmd_hex = CMDS.get(cmd_name, "")
        if not cmd_hex:
            self.log_message.emit("ERROR", f"알 수 없는 명령: {cmd_name}")
            for addr in addr_list:
                self.command_completed.emit(addr, cmd_name, False)
            return
        
        cmd_hex += param
        success_count = 0
        
        # 모든 장치에 빠르게 TX 전송 (RX 대기 없음)
        for addr8 in addr_list:
            try:
                # 명령 프레임 생성 (ASCII 문자열로)
                payload = f"EB90{addr8}{cmd_hex}{self.term}"
                
                # TX만 전송 (ASCII 문자열, RX 대기 안함)
                self._ser.write(payload.encode('ascii', errors='ignore'))
                self._ser.flush()
                
                self.log_message.emit("INFO", f"[{addr8}] {cmd_name} TX 전송: {payload[:30]}...")
                success_count += 1
                
                # 매우 짧은 대기 (다음 장치로 빠르게 이동)
                time.sleep(0.05)
                
            except Exception as e:
                self.log_message.emit("ERROR", f"[{addr8}] TX 전송 오류: {e}")
                self.command_completed.emit(addr8, cmd_name, False)
                continue
        
        self.log_message.emit("INFO", f"배치 명령 완료: {success_count}/{len(addr_list)}개 장치에 전송")
        
        # 모든 장치에 대해 성공 시그널 발생 (한번만)
        if success_count > 0:
            # 첫 번째 장치 주소로 대표 시그널 발생
            self.command_completed.emit(addr_list[0], cmd_name, True)
        
        # 잠깐 대기 후 상태 재조회 (선택사항)
        time.sleep(1.0)
        for addr8 in addr_list[:3]:  # 처음 3개만 조회 (너무 많으면 오래 걸림)
            try:
                self._query_device(addr8)
            except:
                pass
    
    def send_command(self, addr8: str, cmd_name: str, param: str = ""):
        """
        장치에 명령 전송 (외부 호출용)
        
        이 메서드는 즉시 반환되며, 실제 명령은 워커 스레드의 큐에서 처리됩니다.
        명령 완료 시 command_completed 시그널이 발생합니다.
        
        Args:
            addr8: 8자리 HEX 주소
            cmd_name: 명령 이름 (CMDS 키)
            param: 추가 파라미터 (HEX 문자열)
        """
        # 명령을 큐에 추가 (비블로킹)
        self._command_queue.put(("single", addr8, cmd_name, param))
        self.log_message.emit("INFO", f"[{addr8}] {cmd_name} 명령 큐에 추가됨")
    
    def send_command_batch(self, addr_list: List[str], cmd_name: str, param: str = ""):
        """
        여러 장치에 명령 동시 전송 (외부 호출용)
        
        RX 응답을 기다리지 않고 TX만 순차적으로 빠르게 전송합니다.
        모든 장치에 전송 완료 시 command_completed 시그널이 발생합니다.
        
        Args:
            addr_list: 8자리 HEX 주소 리스트
            cmd_name: 명령 이름 (CMDS 키)
            param: 추가 파라미터 (HEX 문자열)
        """
        # 배치 명령을 큐에 추가 (비블로킹)
        self._command_queue.put(("batch", addr_list, cmd_name, param))
        self.log_message.emit("INFO", f"{len(addr_list)}개 장치에 {cmd_name} 배치 명령 큐에 추가됨")


