#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
제어 패널 위젯

장치 제어 버튼들을 제공하는 패널
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QPushButton, QRadioButton, QButtonGroup, QLabel
)
from PyQt5.QtCore import pyqtSignal, Qt
from PyQt5.QtGui import QFont


class ControlPanel(QWidget):
    """
    장치 제어 패널
    
    올림/내림/초기화 등 기본 제어 버튼과
    경보/설정/재부팅 등 고급 제어 버튼 제공
    """
    
    # 시그널: (command_name, target_mode)
    # command_name: 'query', 'up', 'down', 'init', 'alarm', etc.
    # target_mode: 'selected', 'all'
    command_requested = pyqtSignal(str, str)
    
    def __init__(self, parent=None):
        """제어 패널 초기화"""
        super().__init__(parent)
        
        self._setup_ui()
    
    def _setup_ui(self):
        """UI 구성"""
        layout = QVBoxLayout(self)
        
        # 기본 제어 그룹
        basic_group = self._create_basic_control_group()
        layout.addWidget(basic_group)
        
        # 고급 제어 그룹
        advanced_group = self._create_advanced_control_group()
        layout.addWidget(advanced_group)
        
        # 대상 선택 그룹
        target_group = self._create_target_selection_group()
        layout.addWidget(target_group)
        
        layout.addStretch()
    
    def _create_basic_control_group(self) -> QGroupBox:
        """기본 제어 버튼 그룹 생성"""
        group = QGroupBox("기본 제어")
        layout = QVBoxLayout()
        
        # 버튼 스타일 설정 (패딩과 폰트)
        button_style = """
            QPushButton {
                font-size: 14px;
                padding: 10px 20px;
                font-weight: bold;
            }
        """
        
        # 첫 번째 줄: 상태조회, 초기화
        row1 = QHBoxLayout()
        
        self.btn_query = QPushButton("🔍 상태조회")
        self.btn_query.setMinimumSize(150, 50)
        self.btn_query.setStyleSheet(button_style)
        self.btn_query.clicked.connect(lambda: self._emit_command('query'))
        row1.addWidget(self.btn_query)
        
        self.btn_init = QPushButton("🔄 초기화")
        self.btn_init.setMinimumSize(150, 50)
        self.btn_init.setStyleSheet(button_style)
        self.btn_init.clicked.connect(lambda: self._emit_command('init'))
        row1.addWidget(self.btn_init)
        
        layout.addLayout(row1)
        
        # 두 번째 줄: 올리기, 내리기
        row2 = QHBoxLayout()
        
        self.btn_up = QPushButton("▲ 올리기")
        self.btn_up.setMinimumSize(150, 50)
        self.btn_up.setStyleSheet(button_style)
        self.btn_up.clicked.connect(lambda: self._emit_command('up'))
        row2.addWidget(self.btn_up)
        
        self.btn_down = QPushButton("▼ 내리기")
        self.btn_down.setMinimumSize(150, 50)
        self.btn_down.setStyleSheet(button_style)
        self.btn_down.clicked.connect(lambda: self._emit_command('down'))
        row2.addWidget(self.btn_down)
        
        layout.addLayout(row2)
        
        group.setLayout(layout)
        return group
    
    def _create_advanced_control_group(self) -> QGroupBox:
        """고급 제어 버튼 그룹 생성"""
        group = QGroupBox("고급 제어")
        layout = QVBoxLayout()
        
        # 버튼 스타일 설정 (패딩과 폰트)
        button_style = """
            QPushButton {
                font-size: 13px;
                padding: 8px 15px;
            }
        """
        
        # 첫 번째 줄
        row1 = QHBoxLayout()
        
        self.btn_alarm = QPushButton("🚨 경보")
        self.btn_alarm.setMinimumSize(110, 45)
        self.btn_alarm.setStyleSheet(button_style)
        self.btn_alarm.clicked.connect(lambda: self._emit_command('alarm'))
        row1.addWidget(self.btn_alarm)
        
        self.btn_alarm_cancel = QPushButton("🔕 경보취소")
        self.btn_alarm_cancel.setMinimumSize(130, 45)
        self.btn_alarm_cancel.setStyleSheet(button_style)
        self.btn_alarm_cancel.clicked.connect(lambda: self._emit_command('alarm_cancel'))
        row1.addWidget(self.btn_alarm_cancel)
        
        self.btn_settings = QPushButton("🛠️ 설정")
        self.btn_settings.setMinimumSize(110, 45)
        self.btn_settings.setStyleSheet(button_style)
        self.btn_settings.clicked.connect(lambda: self._emit_command('settings'))
        row1.addWidget(self.btn_settings)
        
        self.btn_reboot = QPushButton("🔁 재부팅")
        self.btn_reboot.setMinimumSize(120, 45)
        self.btn_reboot.setStyleSheet(button_style)
        self.btn_reboot.clicked.connect(lambda: self._emit_command('reboot'))
        row1.addWidget(self.btn_reboot)
        
        layout.addLayout(row1)
        
        group.setLayout(layout)
        return group
    
    def _create_target_selection_group(self) -> QGroupBox:
        """대상 선택 그룹 생성"""
        group = QGroupBox("제어 대상")
        layout = QHBoxLayout()
        
        self.target_group = QButtonGroup()
        
        self.radio_selected = QRadioButton("선택한 장치")
        self.radio_selected.setChecked(True)
        self.target_group.addButton(self.radio_selected)
        layout.addWidget(self.radio_selected)
        
        self.radio_all = QRadioButton("전체 장치")
        self.target_group.addButton(self.radio_all)
        layout.addWidget(self.radio_all)
        
        layout.addStretch()
        
        # 경고 라벨
        self.label_warning = QLabel("⚠️ 전체 제어 시 주의하세요")
        self.label_warning.setStyleSheet("color: orange;")
        font = QFont()
        font.setBold(True)
        self.label_warning.setFont(font)
        self.label_warning.setVisible(False)
        layout.addWidget(self.label_warning)
        
        # 라디오 버튼 변경 시 경고 표시
        self.radio_all.toggled.connect(self._on_target_changed)
        
        group.setLayout(layout)
        return group
    
    def _on_target_changed(self, checked: bool):
        """대상 선택 변경 시 경고 표시"""
        self.label_warning.setVisible(checked)
    
    def _emit_command(self, command: str):
        """
        명령 시그널 발생
        
        Args:
            command: 명령 이름
        """
        target = 'all' if self.radio_all.isChecked() else 'selected'
        self.command_requested.emit(command, target)
    
    def set_enabled(self, enabled: bool):
        """
        모든 버튼 활성화/비활성화
        
        Args:
            enabled: 활성화 여부
        """
        self.btn_query.setEnabled(enabled)
        self.btn_up.setEnabled(enabled)
        self.btn_down.setEnabled(enabled)
        self.btn_init.setEnabled(enabled)
        self.btn_alarm.setEnabled(enabled)
        self.btn_alarm_cancel.setEnabled(enabled)
        self.btn_settings.setEnabled(enabled)
        self.btn_reboot.setEnabled(enabled)

