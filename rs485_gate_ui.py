#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RS485 멀티 차단기 제어 시스템 (GUI 버전)

PyQt5 기반 그래픽 인터페이스로 다수의 RS485 주차 차단기를 제어합니다.
"""

import sys
import os
from typing import List

# 경로 설정
sys.path.insert(0, os.path.dirname(__file__))

try:
    from PyQt5.QtWidgets import QApplication, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QListWidget, QMessageBox
    from PyQt5.QtCore import Qt
except ImportError:
    print("ERROR: PyQt5가 필요합니다.")
    print("설치: pip install PyQt5")
    sys.exit(1)

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    print("ERROR: pyserial이 필요합니다.")
    print("설치: pip install pyserial")
    sys.exit(1)

from ui.main_window import MainWindow
from models.device import Device
from rs485_gate_console_manual import pad_addr8


class StartupDialog(QDialog):
    """
    시작 대화상자
    
    시리얼 포트와 장치 ID 입력을 받음
    """
    
    def __init__(self):
        super().__init__()
        
        self.selected_port = None
        self.device_addrs = []
        
        self._setup_ui()
    
    def _setup_ui(self):
        """UI 구성"""
        self.setWindowTitle("RS485 멀티 차단기 제어 - 시작")
        self.setModal(True)
        self.resize(500, 400)
        
        layout = QVBoxLayout(self)
        
        # 제목
        title = QLabel("RS485 멀티 차단기 제어 시스템")
        title_font = title.font()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        layout.addSpacing(20)
        
        # 포트 선택
        port_label = QLabel("🔌 시리얼 포트 선택:")
        port_label_font = port_label.font()
        port_label_font.setBold(True)
        port_label.setFont(port_label_font)
        layout.addWidget(port_label)
        
        self.port_list = QListWidget()
        self.port_list.setMaximumHeight(100)
        
        # 사용 가능한 포트 검색
        ports = list(list_ports.comports())
        if ports:
            for p in ports:
                self.port_list.addItem(f"{p.device} - {p.description}")
            self.port_list.setCurrentRow(0)
        else:
            self.port_list.addItem("사용 가능한 포트가 없습니다")
        
        layout.addWidget(self.port_list)
        
        layout.addSpacing(20)
        
        # 장치 ID 입력
        device_label = QLabel("📍 장치 ID 입력 (쉼표로 구분):")
        device_label_font = device_label.font()
        device_label_font.setBold(True)
        device_label.setFont(device_label_font)
        layout.addWidget(device_label)
        
        hint_label = QLabel("예: 33ED4A 또는 33ED4A,33ED4B,33ED4C")
        hint_label.setStyleSheet("color: gray; font-size: 10px;")
        layout.addWidget(hint_label)
        
        self.device_input = QLineEdit()
        self.device_input.setPlaceholderText("장치 ID를 입력하세요...")
        layout.addWidget(self.device_input)
        
        layout.addSpacing(10)
        
        # 파일에서 불러오기 버튼
        load_btn = QPushButton("📂 파일에서 불러오기 (JSON)")
        load_btn.clicked.connect(self._load_from_file)
        layout.addWidget(load_btn)
        
        layout.addStretch()
        
        # 버튼
        button_layout = QHBoxLayout()
        
        btn_ok = QPushButton("✅ 시작")
        btn_ok.setMinimumHeight(40)
        btn_ok.clicked.connect(self._on_ok_clicked)
        button_layout.addWidget(btn_ok)
        
        btn_cancel = QPushButton("❌ 취소")
        btn_cancel.setMinimumHeight(40)
        btn_cancel.clicked.connect(self.reject)
        button_layout.addWidget(btn_cancel)
        
        layout.addLayout(button_layout)
    
    def _load_from_file(self):
        """파일에서 장치 목록 불러오기"""
        from PyQt5.QtWidgets import QFileDialog
        import json
        
        filepath, _ = QFileDialog.getOpenFileName(
            self, '장치 목록 불러오기', '', 'JSON Files (*.json)'
        )
        
        if not filepath:
            return
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            devices = data.get('devices', [])
            addrs = [d['addr8'] for d in devices if 'addr8' in d]
            
            if addrs:
                self.device_input.setText(", ".join(addrs))
                QMessageBox.information(
                    self, '성공',
                    f'{len(addrs)}개 장치를 불러왔습니다.'
                )
            else:
                QMessageBox.warning(self, '경고', '장치 정보가 없습니다.')
        
        except Exception as e:
            QMessageBox.critical(self, '오류', f'파일 불러오기 실패:\n{e}')
    
    def _on_ok_clicked(self):
        """시작 버튼 클릭"""
        # 포트 선택 확인
        if self.port_list.currentRow() < 0:
            QMessageBox.warning(self, '경고', '시리얼 포트를 선택하세요.')
            return
        
        port_text = self.port_list.currentItem().text()
        self.selected_port = port_text.split(' - ')[0]
        
        # 장치 ID 파싱
        device_text = self.device_input.text().strip()
        if not device_text:
            QMessageBox.warning(self, '경고', '장치 ID를 입력하세요.')
            return
        
        parts = [p.strip() for p in device_text.split(',') if p.strip()]
        if not parts:
            QMessageBox.warning(self, '경고', '유효한 장치 ID를 입력하세요.')
            return
        
        try:
            addrs = []
            for p in parts:
                addr = pad_addr8(p)
                if addr not in addrs:
                    addrs.append(addr)
            
            self.device_addrs = addrs
            self.accept()
        
        except ValueError as e:
            QMessageBox.critical(self, '오류', f'잘못된 장치 ID:\n{e}')
    
    def get_result(self):
        """결과 반환"""
        return self.selected_port, self.device_addrs


def main():
    """메인 함수"""
    app = QApplication(sys.argv)
    
    # 애플리케이션 스타일 설정
    app.setStyle('Fusion')
    
    # 시작 다이얼로그
    startup = StartupDialog()
    if startup.exec_() != QDialog.Accepted:
        print("취소되었습니다.")
        sys.exit(0)
    
    port, addrs = startup.get_result()
    
    if not port or not addrs:
        print("포트 또는 장치 정보가 없습니다.")
        sys.exit(1)
    
    print(f"포트: {port}")
    print(f"장치: {addrs}")
    
    # 장치 객체 생성
    devices = [Device(addr8=addr) for addr in addrs]
    
    # 메인 윈도우
    window = MainWindow(port, devices)
    window.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()

