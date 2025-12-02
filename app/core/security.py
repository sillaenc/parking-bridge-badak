#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
보안 미들웨어 (IP 화이트리스트)
"""

import ipaddress
from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.config import settings


class IPWhitelistMiddleware(BaseHTTPMiddleware):
    """
    IP 화이트리스트 미들웨어
    
    허용된 IP 주소에서만 API 접근 가능
    """
    
    async def dispatch(self, request: Request, call_next):
        # 클라이언트 IP 가져오기
        client_ip = request.client.host
        ip_obj = ipaddress.ip_address(client_ip)

        # 허용 규칙:
        # 1) loopback (127.0.0.0/8, ::1)
        # 2) 사설망 (10/8, 172.16/12, 192.168/16) 또는 설정된 CIDR
        # 3) 설정된 ALLOWED_IPS
        allowed = False

        # /docs, /redoc, /openapi.json은 허용 (Swagger UI)
        if request.url.path in ["/docs", "/redoc", "/openapi.json"]:
            # Swagger UI도 IP 체크 (선택사항)
            # return await call_next(request)
            pass

        # 1) loopback
        if ip_obj.is_loopback:
            allowed = True

        # 2) 사설망/CIDR
        if not allowed:
            # 기본 사설망 허용
            if ip_obj.is_private:
                allowed = True
            # 추가 CIDR 허용
            if not allowed:
                for cidr in settings.ALLOWED_CIDRS:
                    try:
                        if ip_obj in ipaddress.ip_network(cidr):
                            allowed = True
                            break
                    except ValueError:
                        continue

        # 3) 명시적 허용 IP
        if not allowed and client_ip in settings.ALLOWED_IPS:
            allowed = True

        if not allowed:
            raise HTTPException(
                status_code=403,
                detail=f"Access denied for IP: {client_ip}"
            )

        response = await call_next(request)
        return response
