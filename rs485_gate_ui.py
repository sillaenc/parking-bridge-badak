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

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt
from ui.main_window import MainWindow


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
    
    # 메인 윈도우 생성 및 표시
    window = MainWindow()
    window.show()
    
    # 이벤트 루프 실행
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()

