#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
보안 미들웨어 (IP 화이트리스트)
"""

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
        
        # /docs, /redoc, /openapi.json은 허용 (Swagger UI)
        if request.url.path in ["/docs", "/redoc", "/openapi.json"]:
            # Swagger UI도 IP 체크 (선택사항)
            # return await call_next(request)
            pass
        
        # IP 화이트리스트 체크
        if client_ip not in settings.ALLOWED_IPS:
            raise HTTPException(
                status_code=403,
                detail=f"Access denied for IP: {client_ip}"
            )
        
        response = await call_next(request)
        return response

