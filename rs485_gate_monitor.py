#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rs485_gate_monitor.py
- RS485 게이트 상태를 2초 주기로 자동 모니터링
- 차량 센서가 '없음'에서 '감지'로 전환되면 자동으로 올리기 명령 전송
- 콘솔 메뉴에서 '내리기/출차하기' 명령을 선택해 기존 내리기 기능 실행
"""

import threading
from typing import Optional

import serial

from rs485_gate_console import (
    addresses_match,
    ask_addr,
    ask_term,
    auto_prefix_detect,
    frame_bytes_to_hex,
    hold_pulse,
    is_ext_frame_hex,
    now_ms,
    open_serial,
    parse_ext_status,
    pick_serial_port,
    read_until_idle,
    sensor_bool_from_raw,
    split_frames,
    txrx_once,
)


class GateMonitor:
    def __init__(
        self,
        ser: serial.Serial,
        prefix00: bool,
        addr: str,
        term: str,
        poll_interval: float = 2.0,
    ) -> None:
        self.ser = ser
        self.prefix00 = prefix00
        self.addr = addr.upper()
        self.addr_core = self.addr[-6:]
        self.term = term
        self.poll_interval = poll_interval
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._last_vehicle: Optional[bool] = None

    def stop(self) -> None:
        self._stop_event.set()

    def monitor_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                vehicle_present = self.poll_once()
                self._handle_vehicle_transition(vehicle_present)
            except Exception as exc:  # pragma: no cover
                print(f"{now_ms()} ERROR: 모니터링 중 예외 발생 → {exc}")
            self._stop_event.wait(self.poll_interval)

    def poll_once(self) -> Optional[bool]:
        """
        상태 질의를 수행하고 최신 차량 감지 결과를 반환.
        """
        with self._lock:
            status = self._request_status_locked()

        if not status:
            return None

        sensor_raw = status.get("sensor_raw")
        return sensor_bool_from_raw(sensor_raw)

    def _request_status_locked(self) -> Optional[dict]:
        """
        상태 프레임을 가져와 마지막 확장 상태 딕셔너리를 반환.
        """
        target_addr = self.addr
        stats: list[dict] = []

        # 확장 질의 → 상태 질의 순으로 요청 (기존 콘솔 로직과 동일)
        for cmd, tag, wait_ms in (("0033", "extq", 200), ("0101", "query", 900)):
            results = txrx_once(
                self.ser,
                self.prefix00,
                self.addr,
                cmd,
                self.term,
                tag=tag,
                wait_after_ms=wait_ms,
            )
            for item in results:
                if isinstance(item, dict) and item.get("type") == "stat":
                    stat_addr = (item.get("addr") or "").upper()
                    stat_core = (item.get("addr_core") or stat_addr[-6:]).upper()
                    if target_addr and stat_addr:
                        if not addresses_match(target_addr, stat_addr):
                            if not stat_core or stat_core != self.addr_core:
                                continue
                    stats.append(item)

        # 추가 수신 버퍼 처리
        raw_more = read_until_idle(self.ser, idle_ms=500, max_wait_ms=1800)
        for frame in split_frames(raw_more):
            hx = frame_bytes_to_hex(frame)
            print(f"{now_ms()} INFO: [RX/TXT+] {hx}")
            if is_ext_frame_hex(hx):
                parsed = parse_ext_status(hx)
                stat_addr = (parsed.get("addr") or "").upper()
                stat_core = (parsed.get("addr_core") or stat_addr[-6:]).upper()
                if target_addr and stat_addr:
                    if not addresses_match(target_addr, stat_addr):
                        if not stat_core or stat_core != self.addr_core:
                            continue
                stats.append(parsed)

        return stats[-1] if stats else None

    def _handle_vehicle_transition(self, vehicle_present: Optional[bool]) -> None:
        if vehicle_present is None:
            return

        if self._last_vehicle is None:
            self._last_vehicle = vehicle_present
            return

        # 이전 상태가 False였다가 True로 바뀐 경우에만 자동 상승 실행
        if self._last_vehicle is False and vehicle_present is True:
            print(f"{now_ms()} INFO: 차량이 감지되었습니다")
            print(f"{now_ms()} INFO: 자동으로 올리기 명령을 전송합니다.")
            self.raise_gate(label="auto-up")

        self._last_vehicle = vehicle_present

    def raise_gate(self, label: str = "up") -> None:
        with self._lock:
            hold_pulse(
                self.ser,
                self.prefix00,
                self.addr,
                self.term,
                "0234",
                label=label,
                require_single_ack=True,
                wait_after_ms=300,
                max_retries=1,
            )

    def lower_gate(self, label: str = "down") -> None:
        with self._lock:
            hold_pulse(
                self.ser,
                self.prefix00,
                self.addr,
                self.term,
                "0235",
                label=label,
                require_single_ack=True,
                wait_after_ms=300,
                max_retries=1,
            )


def main() -> None:
    print("=== RS485 게이트 자동 모니터 콘솔 ===")
    dev = pick_serial_port()
    ser = open_serial(dev)

    addr8 = ask_addr()
    term = ask_term()

    prefix00 = auto_prefix_detect(ser, addr8, term)

    monitor = GateMonitor(ser, prefix00, addr8, term, poll_interval=2.0)
    t = threading.Thread(target=monitor.monitor_loop, daemon=True)
    t.start()

    try:
        while True:
            print("\n--- 명령 ---")
            print("d) 내리기/출차하기")
            print("q) 종료")
            sel = input("> ").strip().lower()

            if sel == "d":
                print(f"{now_ms()} INFO: 수동으로 내리기/출차하기 명령 전송")
                monitor.lower_gate(label="departure")
            elif sel == "q":
                monitor.stop()
                break
            elif sel == "":
                continue
            else:
                print("알 수 없는 선택입니다.")
    except KeyboardInterrupt:
        print("\nCtrl+C 입력됨. 종료합니다.")
        monitor.stop()
    finally:
        monitor.stop()
        t.join(timeout=3.0)
        try:
            ser.close()
        except Exception:
            pass
        print(f"{now_ms()} INFO: 종료")


if __name__ == "__main__":
    main()
