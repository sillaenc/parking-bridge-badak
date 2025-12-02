#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FastAPI 메인 애플리케이션
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.security import IPWhitelistMiddleware
from app.api.v1 import devices, status, commands, system
from app.services.device_store import ensure_devices_file
from app.services.port_store import ensure_port_file, load_port_config
from app.services import poller
from app.services.rs485_service import rs485_service

# FastAPI 앱 생성
app = FastAPI(
    title=settings.PROJECT_NAME,
    description=settings.DESCRIPTION,
    version=settings.VERSION,
    docs_url="/docs",          # Swagger UI
    redoc_url="/redoc",        # ReDoc
    openapi_url="/openapi.json"
)

# CORS 미들웨어
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# IP 화이트리스트 미들웨어
app.add_middleware(IPWhitelistMiddleware)


# ==================== 라우터 등록 ====================

# 장치 관리
app.include_router(
    devices.router,
    prefix=f"{settings.API_V1_PREFIX}/devices",
    tags=["장치 관리"],
)

# 상태 조회
app.include_router(
    status.router,
    prefix=f"{settings.API_V1_PREFIX}/status",
    tags=["상태 조회"],
)

# 제어 명령
app.include_router(
    commands.router,
    prefix=f"{settings.API_V1_PREFIX}/commands",
    tags=["제어 명령"],
)

# 시스템 관리
app.include_router(
    system.router,
    prefix=f"{settings.API_V1_PREFIX}/system",
    tags=["시스템 관리"],
)


# ==================== 루트 엔드포인트 ====================

@app.get("/", tags=["Root"])
async def root():
    """
    API 루트 엔드포인트
    """
    return {
        "message": "RS485 주차 차단기 제어 API",
        "version": settings.VERSION,
        "docs": "/docs",
        "redoc": "/redoc",
    }


@app.get("/health", tags=["Root"])
async def health():
    """
    간단한 헬스체크
    """
    return {"status": "ok"}


# ==================== 이벤트 핸들러 ====================

@app.on_event("startup")
async def startup_event():
    """
    애플리케이션 시작 시 실행
    """
    print("=" * 60)
    print(f"🚀 {settings.PROJECT_NAME} v{settings.VERSION}")
    print("=" * 60)
    print(f"📚 Swagger UI: http://localhost:8000/docs")
    print(f"📖 ReDoc: http://localhost:8000/redoc")
    print(f"🔒 IP Whitelist: {', '.join(settings.ALLOWED_IPS)}")
    port_cfg = load_port_config()
    print(f"🔌 Serial Port: {port_cfg['port']} @ {port_cfg['baud']}bps")
    print("=" * 60)
    
    # device.json 초기화 및 로드
    ensure_devices_file()
    ensure_port_file()
    devices.reload_devices_from_disk()
    # RS485 워커 시작
    await rs485_service.start_worker()
    # 폴러 시작
    poller.start_poller()


@app.on_event("shutdown")
async def shutdown_event():
    """
    애플리케이션 종료 시 실행
    """
    print("=" * 60)
    print("🛑 서버 종료 중...")
    print("=" * 60)
    
    # TODO: SerialCommWorker 종료
    await poller.stop_poller()
    await rs485_service.stop_worker()
