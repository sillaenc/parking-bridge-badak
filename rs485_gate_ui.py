#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RS485 Gate Control System - GUI Launcher
PyQt5 기반 멀티 디바이스 제어 시스템 런처

Author: Byeon Jae-Seong
"""

import sys
import os

# 실행 파일에서 실행될 때 리소스 경로 설정
if getattr(sys, 'frozen', False):
    # PyInstaller로 패키징된 경우
    application_path = sys._MEIPASS
else:
    # 일반 Python 스크립트로 실행되는 경우
    application_path = os.path.dirname(os.path.abspath(__file__))

from PyQt5.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
    QComboBox, QLineEdit, QPushButton, QMessageBox, QGroupBox
)
from PyQt5.QtCore import Qt
from ui.main_window import MainWindow
from models.device import Device
import serial.tools.list_ports


class StartupDialog(QDialog):
    """
    시작 대화상자
    시리얼 포트와 장치 주소를 입력받음
    """
    
    def __init__(self):
        """시작 대화상자 초기화"""
        super().__init__()
        self.port = None
        self.devices = []
        self._setup_ui()
        
    def _setup_ui(self):
        """UI 구성"""
        self.setWindowTitle("RS485 멀티 차단기 제어 - 시작")
        self.setMinimumWidth(450)
        
        layout = QVBoxLayout(self)
        
        # 포트 선택
        port_group = QGroupBox("시리얼 포트 설정")
        port_layout = QVBoxLayout(port_group)
        
        port_label = QLabel("RS485 변환기 포트:")
        port_layout.addWidget(port_label)
        
        self.port_combo = QComboBox()
        self._refresh_ports()
        port_layout.addWidget(self.port_combo)
        
        refresh_btn = QPushButton("🔄 포트 새로고침")
        refresh_btn.clicked.connect(self._refresh_ports)
        port_layout.addWidget(refresh_btn)
        
        layout.addWidget(port_group)
        
        # 장치 주소 입력
        device_group = QGroupBox("장치 설정")
        device_layout = QVBoxLayout(device_group)
        
        device_label = QLabel("장치 주소 (쉼표로 구분):")
        device_layout.addWidget(device_label)
        
        self.addr_input = QLineEdit()
        self.addr_input.setPlaceholderText("예: 33ED4A,33ED4B,33ED4C")
        device_layout.addWidget(self.addr_input)
        
        help_label = QLabel("💡 6자리 또는 8자리 HEX 주소를 입력하세요")
        help_label.setStyleSheet("color: gray; font-size: 11px;")
        device_layout.addWidget(help_label)
        
        layout.addWidget(device_group)
        
        # 버튼
        button_layout = QHBoxLayout()
        
        start_btn = QPushButton("시작")
        start_btn.setDefault(True)
        start_btn.clicked.connect(self._on_start)
        button_layout.addWidget(start_btn)
        
        cancel_btn = QPushButton("취소")
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)
        
        layout.addLayout(button_layout)
        
    def _refresh_ports(self):
        """시리얼 포트 목록 갱신"""
        self.port_combo.clear()
        ports = serial.tools.list_ports.comports()
        
        if not ports:
            self.port_combo.addItem("포트 없음")
            return
            
        for port in ports:
            display_name = f"{port.device}"
            if port.description and port.description != port.device:
                display_name += f" ({port.description})"
            self.port_combo.addItem(display_name, port.device)
            
    def _on_start(self):
        """시작 버튼 클릭 핸들러"""
        # 포트 확인
        if self.port_combo.count() == 0 or self.port_combo.currentText() == "포트 없음":
            QMessageBox.warning(self, "오류", "시리얼 포트를 선택하세요.")
            return
            
        self.port = self.port_combo.currentData()
        if not self.port:
            self.port = self.port_combo.currentText()
        
        # 장치 주소 파싱
        addr_text = self.addr_input.text().strip()
        if not addr_text:
            QMessageBox.warning(self, "오류", "최소 하나 이상의 장치 주소를 입력하세요.")
            return
            
        addr_list = [addr.strip() for addr in addr_text.split(',')]
        
        # 장치 생성
        for addr in addr_list:
            if not addr:
                continue
            # 8자리로 정규화
            if len(addr) == 6:
                addr8 = '00' + addr.upper()
            elif len(addr) == 8:
                addr8 = addr.upper()
            else:
                QMessageBox.warning(self, "오류", f"잘못된 주소 형식: {addr}\n6자리 또는 8자리 HEX 값을 입력하세요.")
                return
                
            device = Device(addr8=addr8, alias=f"장치 {addr8[-4:]}")
            self.devices.append(device)
        
        if not self.devices:
            QMessageBox.warning(self, "오류", "유효한 장치 주소가 없습니다.")
            return
            
        self.accept()


def main():
    """
    메인 애플리케이션 진입점
    PyQt5 애플리케이션을 초기화하고 메인 윈도우를 실행
    """
    # High DPI 지원 활성화
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    
    # 애플리케이션 생성
    app = QApplication(sys.argv)
    app.setApplicationName("RS485 Gate Control")
    app.setOrganizationName("Byeon Jae-Seong")
    
    # 시작 대화상자 표시
    startup_dialog = StartupDialog()
    if startup_dialog.exec_() != QDialog.Accepted:
        return  # 취소하면 종료
    
    # 메인 윈도우 생성 및 표시
    window = MainWindow(startup_dialog.port, startup_dialog.devices)
    window.show()
    
    # 이벤트 루프 실행
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()

