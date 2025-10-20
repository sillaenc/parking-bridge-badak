#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
장치 테이블 위젯

여러 RS485 장치의 상태를 테이블 형태로 표시
"""

from typing import List, Optional
from PyQt5.QtWidgets import (
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QBrush

from models.device import Device, LockState, ConnectionState


class DeviceTableWidget(QTableWidget):
    """
    장치 목록 테이블 위젯
    
    장치의 주소, 상태, 차량 감지, 배터리, 신호 강도 등을 표시
    """
    
    # 시그널: 선택된 장치 변경
    device_selected = pyqtSignal(list)  # List[str] - 선택된 장치 주소 목록
    
    # 컬럼 인덱스
    COL_NO = 0
    COL_ADDR = 1
    COL_ALIAS = 2
    COL_STATE = 3
    COL_VEHICLE = 4
    COL_BATTERY = 5
    COL_SIGNAL = 6
    COL_ANGLE = 7
    COL_FAULT = 8
    
    COLUMN_HEADERS = [
        "No", "주소", "별칭", "상태", "차량", "배터리", "신호", "각도", "고장"
    ]
    
    # 상태별 색상
    COLOR_GREEN = QColor(76, 175, 80, 100)      # 정상
    COLOR_YELLOW = QColor(255, 152, 0, 100)     # 주의
    COLOR_RED = QColor(244, 67, 54, 100)        # 오류
    COLOR_GRAY = QColor(158, 158, 158, 100)     # 오프라인
    COLOR_WHITE = QColor(255, 255, 255)         # 기본
    
    def __init__(self, parent=None):
        """테이블 위젯 초기화"""
        super().__init__(parent)
        
        self._devices: List[Device] = []
        self._addr_to_row: dict = {}  # addr8 -> row 매핑
        
        self._setup_table()
    
    def _setup_table(self):
        """테이블 초기 설정"""
        # 컬럼 설정
        self.setColumnCount(len(self.COLUMN_HEADERS))
        self.setHorizontalHeaderLabels(self.COLUMN_HEADERS)
        
        # 헤더 스타일
        header = self.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignCenter)
        header.setSectionResizeMode(QHeaderView.Interactive)
        
        # 컬럼 너비 설정
        self.setColumnWidth(self.COL_NO, 50)
        self.setColumnWidth(self.COL_ADDR, 100)
        self.setColumnWidth(self.COL_ALIAS, 120)
        self.setColumnWidth(self.COL_STATE, 120)
        self.setColumnWidth(self.COL_VEHICLE, 60)
        self.setColumnWidth(self.COL_BATTERY, 100)
        self.setColumnWidth(self.COL_SIGNAL, 60)
        self.setColumnWidth(self.COL_ANGLE, 60)
        self.setColumnWidth(self.COL_FAULT, 150)
        
        # 선택 모드: 다중 행 선택 가능
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        
        # 편집 불가
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        
        # 교차 행 색상
        self.setAlternatingRowColors(True)
        
        # 선택 변경 시그널 연결
        self.itemSelectionChanged.connect(self._on_selection_changed)
    
    def set_devices(self, devices: List[Device]):
        """
        장치 목록 설정 및 테이블 초기화
        
        Args:
            devices: 장치 목록
        """
        self._devices = devices
        self._addr_to_row.clear()
        
        # 테이블 초기화
        self.setRowCount(len(devices))
        
        for idx, device in enumerate(devices):
            self._addr_to_row[device.addr8] = idx
            
            # No
            self._set_cell_text(idx, self.COL_NO, str(idx + 1), align=Qt.AlignCenter)
            
            # 주소
            self._set_cell_text(idx, self.COL_ADDR, device.addr8[-6:], align=Qt.AlignCenter)
            
            # 별칭
            self._set_cell_text(idx, self.COL_ALIAS, device.alias, align=Qt.AlignLeft)
            
            # 나머지는 빈 값으로 초기화
            for col in [self.COL_STATE, self.COL_VEHICLE, self.COL_BATTERY, 
                        self.COL_SIGNAL, self.COL_ANGLE, self.COL_FAULT]:
                self._set_cell_text(idx, col, "-", align=Qt.AlignCenter)
    
    def update_device_status(self, addr8: str, device: Device):
        """
        특정 장치의 상태 업데이트
        
        Args:
            addr8: 장치 주소
            device: 업데이트된 장치 객체
        """
        row = self._addr_to_row.get(addr8)
        if row is None:
            return
        
        status = device.status
        
        # 상태
        if status.lock_state:
            state_text = status.lock_state.to_korean()
        else:
            state_text = "-"
        self._set_cell_text(row, self.COL_STATE, state_text, align=Qt.AlignCenter)
        
        # 차량 감지
        vehicle_text = "✅" if status.vehicle_present else "❌"
        self._set_cell_text(row, self.COL_VEHICLE, vehicle_text, align=Qt.AlignCenter)
        
        # 배터리
        if status.battery_voltage and status.battery_percent is not None:
            battery_text = f"{status.battery_voltage:.1f}V ({status.battery_percent}%)"
        elif status.battery_voltage:
            battery_text = f"{status.battery_voltage:.1f}V"
        else:
            battery_text = "-"
        self._set_cell_text(row, self.COL_BATTERY, battery_text, align=Qt.AlignCenter)
        
        # 신호 강도
        if status.signal_strength is not None:
            signal_text = str(status.signal_strength)
        else:
            signal_text = "-"
        self._set_cell_text(row, self.COL_SIGNAL, signal_text, align=Qt.AlignCenter)
        
        # 각도
        if status.up_angle is not None:
            angle_text = f"{status.up_angle}°"
        else:
            angle_text = "-"
        self._set_cell_text(row, self.COL_ANGLE, angle_text, align=Qt.AlignCenter)
        
        # 고장 코드
        if status.faults:
            fault_text = ", ".join(status.faults[:2])  # 최대 2개만 표시
            if len(status.faults) > 2:
                fault_text += "..."
        else:
            fault_text = "없음"
        self._set_cell_text(row, self.COL_FAULT, fault_text, align=Qt.AlignLeft)
        
        # 행 배경색 설정
        color = self._get_status_color(device)
        self._set_row_background(row, color)
    
    def _set_cell_text(self, row: int, col: int, text: str, align=Qt.AlignLeft):
        """
        셀 텍스트 설정
        
        Args:
            row: 행 인덱스
            col: 열 인덱스
            text: 표시할 텍스트
            align: 정렬 방식
        """
        item = self.item(row, col)
        if item is None:
            item = QTableWidgetItem(text)
            self.setItem(row, col, item)
        else:
            item.setText(text)
        
        item.setTextAlignment(align | Qt.AlignVCenter)
    
    def _set_row_background(self, row: int, color: QColor):
        """
        행 배경색 설정
        
        Args:
            row: 행 인덱스
            color: 배경색
        """
        brush = QBrush(color)
        for col in range(self.columnCount()):
            item = self.item(row, col)
            if item:
                item.setBackground(brush)
    
    def _get_status_color(self, device: Device) -> QColor:
        """
        장치 상태에 따른 색상 반환
        
        Args:
            device: 장치 객체
            
        Returns:
            상태 색상
        """
        if device.connection_state == ConnectionState.OFFLINE:
            return self.COLOR_GRAY
        
        if device.status.has_error():
            return self.COLOR_RED
        
        if device.status.has_warning():
            return self.COLOR_YELLOW
        
        return self.COLOR_GREEN
    
    def _on_selection_changed(self):
        """선택 변경 이벤트 핸들러"""
        selected_rows = set(item.row() for item in self.selectedItems())
        selected_addrs = []
        
        for addr8, row in self._addr_to_row.items():
            if row in selected_rows:
                selected_addrs.append(addr8)
        
        self.device_selected.emit(selected_addrs)
    
    def get_selected_devices(self) -> List[str]:
        """
        선택된 장치 주소 목록 반환
        
        Returns:
            선택된 장치의 addr8 목록
        """
        selected_rows = set(item.row() for item in self.selectedItems())
        selected_addrs = []
        
        for addr8, row in self._addr_to_row.items():
            if row in selected_rows:
                selected_addrs.append(addr8)
        
        return selected_addrs
    
    def select_all_devices(self):
        """모든 장치 선택"""
        self.selectAll()
    
    def clear_selection(self):
        """선택 해제"""
        self.clearSelection()


