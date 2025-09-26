"""Predefined command templates extracted from the specification."""

from __future__ import annotations

from .command_builder import CommandTemplate

DEFAULT_TEMPLATES: list[CommandTemplate] = [
    CommandTemplate(
        name="상태 조회",
        command_type=0x01,
        command_code=0x01,
        description="잠금 상태 조회",
    ),
    CommandTemplate(
        name="초기화",
        command_type=0x02,
        command_code=0x33,
        description="초기화 (모드3)",
    ),
    CommandTemplate(
        name="잠금 올리기",
        command_type=0x02,
        command_code=0x34,
        description="잠금 올리기 (모드3, 강제)",
    ),
    CommandTemplate(
        name="잠금 내리기",
        command_type=0x02,
        command_code=0x35,
        description="잠금 내리기 (모드3)",
    ),
    CommandTemplate(
        name="잠금 내리고 휴면",
        command_type=0x02,
        command_code=0x06,
        description="잠금 내리고 휴면 유지",
    ),
    CommandTemplate(
        name="경보 (점멸)",
        command_type=0x02,
        command_code=0x07,
        description="조명 점멸",
    ),
    CommandTemplate(
        name="경보 (50초)",
        command_type=0x02,
        command_code=0x08,
        description="50초 경보",
    ),
    CommandTemplate(
        name="경보 취소",
        command_type=0x02,
        command_code=0x09,
        description="경보 취소",
    ),
    CommandTemplate(
        name="장치 재시작",
        command_type=0x03,
        command_code=0x12,
        description="주차 잠금장치 재시작",
    ),
    CommandTemplate(
        name="서버 재연결",
        command_type=0x03,
        command_code=0x14,
        description="서버 재연결",
    ),
    CommandTemplate(
        name="하트비트 주기 설정",
        command_type=0xF5,
        command_code=0x00,
        description="하트비트 주기 설정 (payload 필요)",
    ),
    CommandTemplate(
        name="장애물 회피 각도 설정",
        command_type=0xF8,
        command_code=0x00,
        description="차단판 장애물 회피 각도",
    ),
    CommandTemplate(
        name="흔들림 경보 파라미터",
        command_type=0xF9,
        command_code=0x00,
        description="차단판 흔들림 경보 매개변수",
    ),
    CommandTemplate(
        name="하행 피드백 활성화",
        command_type=0xC5,
        command_code=0x00,
        description="하행 명령 피드백 설정",
    ),
    CommandTemplate(
        name="태양광 패널 검사",
        command_type=0xC6,
        command_code=0x00,
        description="태양광 패널 검사 활성화",
    ),
    CommandTemplate(
        name="차단판 상승 각도",
        command_type=0xC7,
        command_code=0x00,
        description="차단판 상승 최대 각도",
    ),
    CommandTemplate(
        name="차단판 중간 장애물 각도",
        command_type=0xC8,
        command_code=0x00,
        description="차단판 중간 장애물 판단 각도",
    ),
]
