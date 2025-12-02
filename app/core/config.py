#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
애플리케이션 설정
"""

from typing import List

class Settings:
    """애플리케이션 설정"""
    
    # API 설정
    API_V1_PREFIX: str = "/api/v1"
    PROJECT_NAME: str = "RS485 주차 차단기 제어 API"
    VERSION: str = "1.0.0"
    DESCRIPTION: str = """
    RS485 주차 차단기를 제어하고 모니터링하는 웹 API 서버입니다.
    
    ## 주요 기능
    
    * **장치 관리**: 장치 추가, 조회, 수정, 삭제
    * **상태 조회**: 실시간 장치 상태 모니터링
    * **제어 명령**: 올리기, 내리기, 경보 등 제어
    * **시스템 관리**: 시리얼 설정, 헬스체크
    
    ## 보안
    
    이 API는 **인증이 없으므로** 내부 네트워크에서만 사용하세요.
    IP 화이트리스트로 접근을 제한합니다.
    """
    
    # CORS 설정
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:8080",
        "http://192.168.1.100",
    ]
    
    # IP 화이트리스트 (보안)
    ALLOWED_IPS: List[str] = [
        "127.0.0.1",          # 로컬호스트
        "::1",                # IPv6 로컬호스트
        "192.168.1.100",      # 관리자 PC
        "192.168.1.200",      # 대시보드 서버
    ]
    # 내부망 CIDR (허용)
    ALLOWED_CIDRS: List[str] = [
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
    ]
    
    # 시리얼 통신 설정
    SERIAL_PORT: str = "/dev/ttyUSB0"
    SERIAL_BAUDRATE: int = 9600
    SERIAL_TIMEOUT: float = 1.0
    SERIAL_RX_TIMEOUT: float = 1.5
    
    # 자동 갱신 설정
    AUTO_REFRESH_ENABLED: bool = True
    AUTO_REFRESH_INTERVAL: int = 3  # 초
    
    # 데이터베이스 (선택사항)
    DATABASE_URL: str = "sqlite:///./parking_lock.db"
    
    # Redis 캐시 (선택사항)
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    CACHE_TTL: int = 3  # 초


settings = Settings()
