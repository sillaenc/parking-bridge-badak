#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rs485_gate_console_multi.py

다수의 RS485 주차 차단기를 한 포트에서 순차 제어하기 위한 간단한 콘솔.
쉼표로 구분된 여러 장치 ID를 입력하면 각 장치에 대해 동일한 메뉴를 선택적으로 실행할 수 있다.

이 스크립트는 `rs485_gate_console_manual.py`에 정의된 명령/파서 유틸리티를 그대로 재사용한다.
따라서 단일 장치 버전과 동일한 동작/로그 형식을 유지하면서 대상 장치만 다르게 선택할 수 있다.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import List, Optional

import serial

from rs485_gate_console_manual import (
    AppConfig,
    pad_addr8,
    show_term_literal,
    now_ms,
    pick_serial_port,
    query_with_sensor_summary,
    do_up,
    do_down,
    do_up_sensor,
    do_down_sensor,
    do_init_mode3,
    do_alarm_hold,
    do_alarm_long,
    cancel_alarm,
    set_up_angle,
    set_mid_angle,
    set_bounce,
    set_heartbeat,
    set_shake_alarm,
    set_feedback_mode,
    set_solar_check,
    reboot_sequence,
)


@dataclass
class DeviceEntry:
    idx: int
    addr8: str
    cfg: AppConfig

    def label(self) -> str:
        return f"[{self.idx}] {self.addr8}"


def ask_addresses() -> List[str]:
    """
    쉼표로 구분된 장치 ID를 입력 받아 8자리 HEX로 정규화한다.
    """
    while True:
        raw = input("장치 ID 목록(예: 33ED4A 또는 33ED4A,33ED4B): ").strip()
        if not raw:
            print("ID를 한 개 이상 입력하세요.")
            continue
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if not parts:
            print("ID를 인식하지 못했습니다. 다시 입력하세요.")
            continue
        addrs: List[str] = []
        try:
            for p in parts:
                addrs.append(pad_addr8(p))
        except ValueError as exc:
            print(f"{now_ms()} ERROR: {exc}")
            continue
        # 중복 제거 (입력 순서 유지)
        uniq: List[str] = []
        for a in addrs:
            if a not in uniq:
                uniq.append(a)
        return uniq


def list_devices(devices: List[DeviceEntry]):
    print("\n=== 장치 목록 ===")
    for dev in devices:
        print(f" {dev.idx}) {dev.addr8}")


def select_device(devices: List[DeviceEntry]) -> Optional[DeviceEntry]:
    while True:
        list_devices(devices)
        sel = input("대상 장치 번호 선택 (q=취소): ").strip().lower()
        if sel == "q":
            return None
        if sel.isdigit():
            num = int(sel)
            for dev in devices:
                if dev.idx == num:
                    return dev
        print("유효한 번호를 입력하세요.")


def select_device_or_all(devices: List[DeviceEntry]) -> Optional[List[DeviceEntry]]:
    while True:
        list_devices(devices)
        sel = input("대상 장치 번호 선택 (all=전체, q=취소): ").strip().lower()
        if sel == "q":
            return None
        if sel == "all":
            return devices
        if sel.isdigit():
            num = int(sel)
            for dev in devices:
                if dev.idx == num:
                    return [dev]
        print("유효한 입력이 아닙니다.")


def prompt_int(msg: str) -> Optional[int]:
    try:
        return int(input(msg).strip())
    except Exception:
        print("정수를 입력하세요.")
        return None


def main():
    print("=== RS485 멀티 차단기 콘솔 ===")
    port = pick_serial_port()
    if not port:
        print("취소되었습니다.")
        return

    addrs = ask_addresses()

    term_in = input("TERM 입력 (기본 \\r\\n, 빈 엔터=기본): ").strip()
    term = "\r\n" if not term_in else term_in.encode("utf-8").decode("unicode_escape")

    print(f"{now_ms()} INFO: 포트 오픈: {port} @ 9600bps")
    print(f"{now_ms()} INFO: TERM='{show_term_literal(term)}'")

    devices: List[DeviceEntry] = []
    for idx, addr in enumerate(addrs):
        cfg = AppConfig(
            port=port,
            baud=9600,
            addr8=addr,
            term=term,
            timeout=1.0,
            rx_timeout=4.5,
        )
        devices.append(DeviceEntry(idx=idx, addr8=addr, cfg=cfg))

    if not devices:
        print("장치가 없습니다. 종료합니다.")
        return

    try:
        with serial.Serial(port, 9600, timeout=1.0) as ser:
            while True:
                print("\n==== 메뉴 ====")
                print(" 1) 상태 질의 (확장+기본)")
                print(" 2) 올림(0234)")
                print(" 3) 내림(0235)")
                print(" 4) 센서모드 올림(0204)")
                print(" 5) 센서모드 내림(0205)")
                print(" 6) 초기화(0233)")
                print(" 7) 경보(0207) 3초@4Hz")
                print(" 8) 경보(0208) 50초")
                print(" 9) 경보 취소(0209)")
                print("10) 상승각(C7) 설정")
                print("11) 중간각(C8) 설정")
                print("12) 반동각(F8) 설정(0.1도)")
                print("13) 하트비트(F5) 설정(10초)")
                print("14) 흔들림 경보(F9) 설정")
                print("15) 하행 피드백(C5) 설정")
                print("16) 태양광 검사(C6) 설정")
                print("17) 재부팅(0312)")
                print(" q) 종료")

                sel = input("선택: ").strip().lower()
                if sel == "q":
                    print("종료합니다.")
                    break

                if sel == "1":
                    targets = select_device_or_all(devices)
                    if not targets:
                        continue
                    for dev in targets:
                        print(f"\n>> {dev.label()} 상태 질의")
                        query_with_sensor_summary(ser, dev.cfg, max_retry=3)
                    continue

                # 이하 명령은 단일 장치 지정
                dev = select_device(devices)
                if not dev:
                    continue

                if sel == "2":
                    do_up(ser, dev.cfg)
                elif sel == "3":
                    do_down(ser, dev.cfg)
                elif sel == "4":
                    do_up_sensor(ser, dev.cfg)
                elif sel == "5":
                    do_down_sensor(ser, dev.cfg)
                elif sel == "6":
                    do_init_mode3(ser, dev.cfg)
                elif sel == "7":
                    do_alarm_hold(ser, dev.cfg, sec=3.0, hz=4.0)
                elif sel == "8":
                    do_alarm_long(ser, dev.cfg)
                elif sel == "9":
                    cancel_alarm(ser, dev.cfg)
                elif sel == "10":
                    deg = prompt_int("상승각(정수, 권장 25~90, 허용 0~255): ")
                    if deg is not None:
                        set_up_angle(ser, dev.cfg, deg)
                elif sel == "11":
                    deg = prompt_int("중간각(정수, 권장 15~32, 허용 0~255): ")
                    if deg is not None:
                        set_mid_angle(ser, dev.cfg, deg)
                elif sel == "12":
                    td = prompt_int("반동각(0.1° 단위 정수, 예: 15 -> 1.5°): ")
                    if td is not None:
                        set_bounce(ser, dev.cfg, td)
                elif sel == "13":
                    hb = prompt_int("하트비트(정수, 10초 단위. 예: 3=30초): ")
                    if hb is not None:
                        set_heartbeat(ser, dev.cfg, hb)
                elif sel == "14":
                    shake = prompt_int("흔들림 경보 각도(정수, 1° 단위. 권장 5): ")
                    if shake is not None:
                        set_shake_alarm(ser, dev.cfg, shake)
                elif sel == "15":
                    fb = prompt_int("하행 명령 피드백 (0=비활성화, 1=활성화): ")
                    if fb is not None:
                        set_feedback_mode(ser, dev.cfg, fb)
                elif sel == "16":
                    solar = prompt_int("태양광 검사 (0=비활성화, 1=활성화): ")
                    if solar is not None:
                        set_solar_check(ser, dev.cfg, solar)
                elif sel == "17":
                    reboot_sequence(ser, dev.cfg)
                else:
                    print("알 수 없는 선택입니다.")
    except KeyboardInterrupt:
        print("\nCtrl+C 입력됨. 종료합니다.")
    except serial.SerialException as exc:
        print(f"{now_ms()} ERROR: 시리얼 오류 → {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
