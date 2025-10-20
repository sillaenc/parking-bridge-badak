#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
메인 윈도우

RS485 멀티 차단기 제어 시스템의 메인 UI
"""

from typing import List, Optional
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QTextEdit, QStatusBar, QLabel, QComboBox, QPushButton,
    QMessageBox, QFileDialog, QGroupBox, QCheckBox, QSpinBox
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont, QTextCursor

from ui.device_table import DeviceTableWidget
from ui.control_panel import ControlPanel
from core.device_manager import DeviceManager
from core.serial_comm import SerialCommWorker
from models.device import Device


class MainWindow(QMainWindow):
    """
    메인 윈도우
    
    장치 테이블, 제어 패널, 상세 정보, 로그 뷰어를 포함
    """
    
    def __init__(self, port: str, devices: List[Device]):
        """
        메인 윈도우 초기화
        
        Args:
            port: 시리얼 포트
            devices: 장치 목록
        """
        super().__init__()
        
        self.port = port
        self.device_manager = DeviceManager()
        
        # 장치 추가
        for device in devices:
            self.device_manager.add_device(device)
        
        # 시리얼 통신 워커
        self.comm_worker = SerialCommWorker(port)
        self.comm_worker.status_updated.connect(self._on_status_updated)
        self.comm_worker.error_occurred.connect(self._on_error_occurred)
        self.comm_worker.connection_changed.connect(self._on_connection_changed)
        self.comm_worker.log_message.connect(self._on_log_message)
        self.comm_worker.command_completed.connect(self._on_command_completed)
        
        # 선택된 장치
        self.selected_addrs: List[str] = []
        
        # UI 구성
        self._setup_ui()
        
        # 통신 워커 시작
        addrs = [d.addr8 for d in self.device_manager.get_enabled_devices()]
        self.comm_worker.set_devices(addrs)
        self.comm_worker.start()
    
    def _setup_ui(self):
        """UI 구성"""
        self.setWindowTitle("RS485 멀티 차단기 제어 시스템")
        self.setGeometry(100, 100, 1400, 900)
        
        # 중앙 위젯
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QVBoxLayout(central_widget)
        
        # 상단 툴바
        toolbar = self._create_toolbar()
        main_layout.addWidget(toolbar)
        
        # 수평 스플리터 (테이블 + 우측 패널)
        h_splitter = QSplitter(Qt.Horizontal)
        
        # 좌측: 수직 스플리터 (테이블 + 로그)
        v_splitter = QSplitter(Qt.Vertical)
        
        # 장치 테이블
        table_group = QGroupBox(f"장치 목록 ({len(self.device_manager.get_all_devices())}대)")
        table_layout = QVBoxLayout()
        
        self.device_table = DeviceTableWidget()
        self.device_table.set_devices(self.device_manager.get_all_devices())
        self.device_table.device_selected.connect(self._on_device_selected)
        table_layout.addWidget(self.device_table)
        
        table_group.setLayout(table_layout)
        v_splitter.addWidget(table_group)
        
        # 로그 뷰어
        log_group = QGroupBox("실시간 로그")
        log_layout = QVBoxLayout()
        
        self.log_viewer = QTextEdit()
        self.log_viewer.setReadOnly(True)
        self.log_viewer.setMaximumHeight(200)
        font = QFont("Courier New", 9)
        self.log_viewer.setFont(font)
        log_layout.addWidget(self.log_viewer)
        
        # 로그 제어 버튼
        log_control = QHBoxLayout()
        btn_clear_log = QPushButton("🗑️ 로그 지우기")
        btn_clear_log.clicked.connect(self.log_viewer.clear)
        log_control.addWidget(btn_clear_log)
        log_control.addStretch()
        log_layout.addLayout(log_control)
        
        log_group.setLayout(log_layout)
        v_splitter.addWidget(log_group)
        
        v_splitter.setStretchFactor(0, 3)
        v_splitter.setStretchFactor(1, 1)
        
        h_splitter.addWidget(v_splitter)
        
        # 우측: 상세 정보 + 제어 패널
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        
        # 상세 정보 패널
        detail_group = QGroupBox("선택된 장치 상세 정보")
        detail_layout = QVBoxLayout()
        
        self.detail_text = QTextEdit()
        self.detail_text.setReadOnly(True)
        self.detail_text.setMaximumHeight(200)
        self.detail_text.setText("장치를 선택하세요.")
        detail_layout.addWidget(self.detail_text)
        
        detail_group.setLayout(detail_layout)
        right_layout.addWidget(detail_group)
        
        # 제어 패널
        self.control_panel = ControlPanel()
        self.control_panel.command_requested.connect(self._on_command_requested)
        right_layout.addWidget(self.control_panel)
        
        h_splitter.addWidget(right_panel)
        
        h_splitter.setStretchFactor(0, 3)
        h_splitter.setStretchFactor(1, 1)
        
        main_layout.addWidget(h_splitter)
        
        # 상태바
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        
        self.status_label = QLabel("대기 중")
        self.status_bar.addWidget(self.status_label)
        
        self.connection_label = QLabel("🔴 연결 안됨")
        self.status_bar.addPermanentWidget(self.connection_label)
    
    def _create_toolbar(self) -> QWidget:
        """상단 툴바 생성"""
        toolbar = QWidget()
        layout = QHBoxLayout(toolbar)
        
        # 포트 정보
        port_label = QLabel(f"🔌 포트: {self.port}")
        font = QFont()
        font.setBold(True)
        port_label.setFont(font)
        layout.addWidget(port_label)
        
        layout.addSpacing(20)
        
        # 자동 갱신 설정
        self.chk_auto_refresh = QCheckBox("🔄 자동갱신")
        self.chk_auto_refresh.setChecked(False)
        self.chk_auto_refresh.stateChanged.connect(self._on_auto_refresh_changed)
        layout.addWidget(self.chk_auto_refresh)
        
        layout.addWidget(QLabel("주기:"))
        self.spin_interval = QSpinBox()
        self.spin_interval.setRange(1, 60)
        self.spin_interval.setValue(3)
        self.spin_interval.setSuffix("초")
        self.spin_interval.valueChanged.connect(self._on_interval_changed)
        layout.addWidget(self.spin_interval)
        
        layout.addSpacing(20)
        
        # 장치 관리 버튼
        btn_add = QPushButton("➕ 장치 추가")
        btn_add.clicked.connect(self._on_add_device)
        layout.addWidget(btn_add)
        
        btn_remove = QPushButton("➖ 장치 제거")
        btn_remove.clicked.connect(self._on_remove_device)
        layout.addWidget(btn_remove)
        
        layout.addSpacing(20)
        
        # 파일 입출력
        btn_save = QPushButton("💾 저장")
        btn_save.clicked.connect(self._on_save_devices)
        layout.addWidget(btn_save)
        
        btn_load = QPushButton("📂 불러오기")
        btn_load.clicked.connect(self._on_load_devices)
        layout.addWidget(btn_load)
        
        layout.addStretch()
        
        # 통계 라벨
        self.stats_label = QLabel("총 명령: 0 | 성공: 0 | 오류: 0")
        layout.addWidget(self.stats_label)
        
        return toolbar
    
    def _on_auto_refresh_changed(self, state: int):
        """자동 갱신 체크박스 변경"""
        enabled = state == Qt.Checked
        interval = self.spin_interval.value()
        self.comm_worker.set_auto_refresh(enabled, interval)
        
        if enabled:
            self._append_log("INFO", f"자동 갱신 활성화 ({interval}초 주기)")
        else:
            self._append_log("INFO", "자동 갱신 비활성화")
    
    def _on_interval_changed(self, value: int):
        """갱신 주기 변경"""
        if self.chk_auto_refresh.isChecked():
            self.comm_worker.set_auto_refresh(True, value)
            self._append_log("INFO", f"갱신 주기 변경: {value}초")
    
    def _on_device_selected(self, addrs: List[str]):
        """장치 선택 변경"""
        self.selected_addrs = addrs
        
        if len(addrs) == 0:
            self.detail_text.setText("장치를 선택하세요.")
        elif len(addrs) == 1:
            device = self.device_manager.get_device(addrs[0])
            if device:
                self._show_device_detail(device)
        else:
            self.detail_text.setText(f"{len(addrs)}개 장치가 선택되었습니다.")
    
    def _show_device_detail(self, device: Device):
        """장치 상세 정보 표시"""
        status = device.status
        
        lines = []
        lines.append(f"📍 주소: {device.addr8}")
        if device.alias:
            lines.append(f"🏷️ 별칭: {device.alias}")
        if device.group:
            lines.append(f"📁 그룹: {device.group}")
        
        lines.append("")
        
        if status.lock_state:
            lines.append(f"🔒 잠금 상태: {status.lock_state.to_korean()} (0x{status.lock_state_raw:02X})")
        
        lines.append(f"🚗 차량: {'있음 ✅' if status.vehicle_present else '없음 ❌'}")
        
        if status.battery_voltage:
            bat_emoji = "🔋" if status.battery_voltage >= 12.0 else "⚠️"
            lines.append(f"{bat_emoji} 배터리: {status.battery_voltage:.2f}V ({status.battery_percent}%)")
        
        if status.signal_strength is not None:
            sig_emoji = "📶" if status.signal_strength >= 12 else "⚠️"
            lines.append(f"{sig_emoji} 신호 강도: {status.signal_strength}/31")
        
        if status.fault_code and status.fault_code > 0:
            lines.append(f"🚨 고장 코드: 0x{status.fault_code:02X}")
            if status.faults:
                lines.append(f"   {', '.join(status.faults)}")
        else:
            lines.append("✅ 고장: 없음")
        
        if status.up_angle is not None:
            lines.append(f"📐 올림 각도: {status.up_angle}°")
        
        if status.last_update:
            lines.append(f"🕐 마지막 업데이트: {status.last_update.strftime('%H:%M:%S')}")
        
        lines.append("")
        lines.append(f"📊 통신 통계:")
        lines.append(f"   총 명령: {device.total_commands}")
        lines.append(f"   성공: {device.success_count}")
        lines.append(f"   오류: {device.error_count}")
        if device.total_commands > 0:
            rate = device.get_success_rate() * 100
            lines.append(f"   성공률: {rate:.1f}%")
        
        self.detail_text.setText("\n".join(lines))
    
    def _on_status_updated(self, addr8: str, status_data: dict):
        """장치 상태 업데이트 수신"""
        device = self.device_manager.get_device(addr8)
        if device:
            device.update_status(status_data)
            self.device_table.update_device_status(addr8, device)
            
            # 선택된 장치면 상세 정보도 갱신
            if addr8 in self.selected_addrs and len(self.selected_addrs) == 1:
                self._show_device_detail(device)
        
        # 통계 업데이트
        self._update_statistics()
    
    def _on_error_occurred(self, addr8: str, error_msg: str):
        """통신 오류 발생"""
        device = self.device_manager.get_device(addr8)
        if device:
            device.increment_error(error_msg)
        
        self._update_statistics()
    
    def _on_connection_changed(self, connected: bool):
        """연결 상태 변경"""
        if connected:
            self.connection_label.setText("🟢 연결됨")
            self.control_panel.set_enabled(True)
        else:
            self.connection_label.setText("🔴 연결 안됨")
            self.control_panel.set_enabled(False)
    
    def _on_log_message(self, level: str, message: str):
        """로그 메시지 수신"""
        self._append_log(level, message)
    
    def _append_log(self, level: str, message: str):
        """로그 추가"""
        import time
        timestamp = time.strftime("%H:%M:%S")
        
        # 레벨별 색상
        color_map = {
            'INFO': 'black',
            'WARN': 'orange',
            'ERROR': 'red',
        }
        color = color_map.get(level, 'black')
        
        html = f'<span style="color:{color}">[{timestamp}] [{level}] {message}</span>'
        self.log_viewer.append(html)
        
        # 자동 스크롤
        cursor = self.log_viewer.textCursor()
        cursor.movePosition(QTextCursor.End)
        self.log_viewer.setTextCursor(cursor)
    
    def _update_statistics(self):
        """통계 업데이트"""
        stats = self.device_manager.get_statistics()
        
        text = (
            f"총 명령: {stats['total_commands']} | "
            f"성공: {stats['success_count']} | "
            f"오류: {stats['error_count']}"
        )
        
        if stats['total_commands'] > 0:
            text += f" | 성공률: {stats['success_rate']:.1f}%"
        
        self.stats_label.setText(text)
    
    def _on_command_requested(self, command: str, target: str):
        """제어 명령 요청"""
        # 대상 장치 결정
        if target == 'all':
            target_addrs = [d.addr8 for d in self.device_manager.get_enabled_devices()]
            
            # 확인 팝업
            reply = QMessageBox.question(
                self, '전체 제어 확인',
                f'{len(target_addrs)}개 장치 전체에 "{command}" 명령을 실행하시겠습니까?',
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            
            if reply == QMessageBox.No:
                return
        else:
            target_addrs = self.selected_addrs
            
            if not target_addrs:
                QMessageBox.warning(self, '장치 미선택', '제어할 장치를 선택하세요.')
                return
        
        # 즉각적인 UI 피드백: 제어 패널 비활성화 + 상태 표시
        self.control_panel.set_enabled(False)
        
        # 전체 장치인 경우 배치 전송, 그 외는 개별 전송
        if target == 'all':
            self.statusBar().showMessage(f"🔄 {len(target_addrs)}개 장치에 동시 전송 중...", 5000)
            # 배치 명령 (RX 대기 없이 TX만 빠르게 전송)
            self.comm_worker.send_command_batch(target_addrs, command)
            self._append_log("INFO", f"{len(target_addrs)}개 장치에 '{command}' 배치 명령 전송")
        else:
            self.statusBar().showMessage(f"🔄 {len(target_addrs)}개 장치에 명령 전송 중...", 5000)
            # 개별 명령 (RX 대기하며 순차 전송)
            for addr in target_addrs:
                self.comm_worker.send_command(addr, command)
            self._append_log("INFO", f"{len(target_addrs)}개 장치에 '{command}' 명령 큐에 추가됨")
        
        # 제어 패널은 명령 완료 후 다시 활성화됨
    
    def _on_command_completed(self, addr8: str, cmd_name: str, success: bool):
        """명령 실행 완료 핸들러"""
        if success:
            self._append_log("INFO", f"[{addr8}] {cmd_name} 명령 완료 ✅")
        else:
            self._append_log("ERROR", f"[{addr8}] {cmd_name} 명령 실패 ❌")
        
        # 제어 패널 다시 활성화
        self.control_panel.set_enabled(True)
        self.statusBar().showMessage("준비", 2000)
    
    def _on_add_device(self):
        """장치 추가 (간단한 다이얼로그)"""
        from PyQt5.QtWidgets import QInputDialog
        
        addr, ok = QInputDialog.getText(self, '장치 추가', '장치 주소 (8자리 HEX):')
        if ok and addr:
            addr = addr.strip().upper()
            if len(addr) == 6:
                addr = "00" + addr
            
            if len(addr) != 8:
                QMessageBox.warning(self, '오류', '주소는 6자리 또는 8자리 HEX여야 합니다.')
                return
            
            if self.device_manager.get_device(addr):
                QMessageBox.warning(self, '오류', '이미 존재하는 장치입니다.')
                return
            
            device = Device(addr8=addr)
            self.device_manager.add_device(device)
            
            # 테이블 갱신
            self.device_table.set_devices(self.device_manager.get_all_devices())
            
            # 워커에 알림
            addrs = [d.addr8 for d in self.device_manager.get_enabled_devices()]
            self.comm_worker.set_devices(addrs)
            
            self._append_log("INFO", f"장치 추가: {addr}")
    
    def _on_remove_device(self):
        """선택된 장치 제거"""
        if not self.selected_addrs:
            QMessageBox.warning(self, '장치 미선택', '제거할 장치를 선택하세요.')
            return
        
        reply = QMessageBox.question(
            self, '장치 제거 확인',
            f'{len(self.selected_addrs)}개 장치를 제거하시겠습니까?',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.No:
            return
        
        for addr in self.selected_addrs:
            self.device_manager.remove_device(addr)
            self._append_log("INFO", f"장치 제거: {addr}")
        
        # 테이블 갱신
        self.device_table.set_devices(self.device_manager.get_all_devices())
        self.selected_addrs.clear()
        
        # 워커에 알림
        addrs = [d.addr8 for d in self.device_manager.get_enabled_devices()]
        self.comm_worker.set_devices(addrs)
    
    def _on_save_devices(self):
        """장치 목록 저장"""
        filepath, _ = QFileDialog.getSaveFileName(
            self, '장치 목록 저장', '', 'JSON Files (*.json)'
        )
        
        if filepath:
            if self.device_manager.save_to_file(filepath):
                QMessageBox.information(self, '성공', '장치 목록이 저장되었습니다.')
                self._append_log("INFO", f"장치 목록 저장: {filepath}")
            else:
                QMessageBox.critical(self, '오류', '저장 실패')
    
    def _on_load_devices(self):
        """장치 목록 불러오기"""
        filepath, _ = QFileDialog.getOpenFileName(
            self, '장치 목록 불러오기', '', 'JSON Files (*.json)'
        )
        
        if filepath:
            if self.device_manager.load_from_file(filepath):
                # 테이블 갱신
                self.device_table.set_devices(self.device_manager.get_all_devices())
                
                # 워커에 알림
                addrs = [d.addr8 for d in self.device_manager.get_enabled_devices()]
                self.comm_worker.set_devices(addrs)
                
                QMessageBox.information(self, '성공', '장치 목록이 불러와졌습니다.')
                self._append_log("INFO", f"장치 목록 불러오기: {filepath}")
            else:
                QMessageBox.critical(self, '오류', '불러오기 실패')
    
    def closeEvent(self, event):
        """윈도우 종료 시"""
        # 워커 종료
        self.comm_worker.stop()
        event.accept()


