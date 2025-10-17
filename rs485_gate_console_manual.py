#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
RS485 평판형 차단기 콘솔 (매뉴얼 준수 버전)
- 포트 자동 스캔 → 선택
- 주소 6자리/8자리 허용 (6자리면 자동 '00' 프리픽스)
- TERM 기본 \\r\\n (변경 가능)
- EB90 + ADDR8 + CMD + [PARAM] + TERM
- 설정/동작 후 즉시 확장상태(0033) + 기본상태(0101) 재조회로 반영 검증
- ACK 유연 파서: '1ACFB1FF...' 정형 + 'ÅFF.../FF...' 깨진 패턴 허용
- 상승/중간 각도 명령을 매뉴얼 표에 맞춰 0xC7/0xC8로 송신
"""

import time
import re
from typing import Optional, List, Dict
from dataclasses import dataclass

try:
    import serial
    from serial.tools import list_ports
except Exception:
    print("pyserial이 필요합니다:  pip install pyserial")
    raise

# -----------------------------
# 유틸
# -----------------------------

def now_ms() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")

def sleep_ms(ms: int):
    time.sleep(ms / 1000.0)

def only_hex(s: str) -> str:
    return re.sub(r"[^0-9A-Fa-f]", "", s).upper()

def pad_addr8(addr: str) -> str:
    """6자리면 '00' 프리픽스 붙여 8자리로"""
    a = only_hex(addr)
    if len(a) == 6:
        return "00" + a
    return a

def show_term_literal(term: str) -> str:
    return term.replace("\r", "\\r").replace("\n", "\\n")

def clamp_byte(v: int) -> int:
    return max(0, min(255, int(v)))

# -----------------------------
# 설정/상태
# -----------------------------

@dataclass
class AppConfig:
    port: str
    baud: int
    addr8: str
    term: str
    timeout: float
    rx_timeout: float
    rts_toggle: bool = False
    rts_pre_ms: int = 0
    rts_post_ms: int = 0

CMDS: Dict[str, str] = {
    "extq": "0033",         # 확장상태
    "query": "0101",        # 기본상태
    "up": "0234",           # 올림
    "down": "0235",         # 내림
    "up_sensor": "0204",    # 모드2 추정: 센서 사용 올림
    "down_sensor": "0205",  # 모드2 추정: 센서 사용 내림
    "init_mode3": "0233",   # 초기화 (모드3) - 내리고 휴면
    "alarm": "0207",        # 경보 (2초 회피)
    "alarm_long": "0208",   # 긴 경보 (약 50초)
    "alarm_cancel": "0209", # 경보 취소
    "set_up_angle": "C7",   # 상승각 1바이트 (매뉴얼 기준)
    "set_mid_angle": "C8",  # 중간각 1바이트 (매뉴얼 기준)
    "set_bounce": "F8",     # 반동각 1바이트(0.1도)
    "set_hb": "F5",         # 하트비트 1바이트(10초 단위)
    "set_feedback": "C5",   # 하행 명령 피드백 활성화
    "set_solar_check": "C6",# 태양광 패널 검사 활성화
    "set_shake_alarm": "F9",# 흔들림 경보 매개변수
    "reboot": "0312",       # 재부팅 (명령 유형 0x03 + 명령 0x12)
}

# -----------------------------
# 시리얼 I/O
# -----------------------------

def write_text(ser: serial.Serial, data: str):
    ser.write(data.encode("ascii", errors="ignore"))

def read_lines(ser: serial.Serial, rx_timeout: float) -> List[str]:
    """
    rx_timeout 동안 들어오는 줄을 모아 반환.
    \r, \n 모두 라인 종료로 간주.
    """
    deadline = time.time() + rx_timeout
    out: List[str] = []
    buff = b""
    while time.time() < deadline:
        n = ser.in_waiting
        if n <= 0:
            sleep_ms(10)
            continue
        buff += ser.read(n)
        # 줄 단위 파싱
        while b"\n" in buff or b"\r" in buff:
            # \n 우선
            if b"\n" in buff:
                i = buff.find(b"\n")
                line = buff[:i+1]
                buff = buff[i+1:]
            else:
                i = buff.find(b"\r")
                line = buff[:i+1]
                buff = buff[i+1:]
            s = line.decode("ascii", errors="ignore").strip()
            if s:
                print(f"{now_ms()} INFO: [RX/TXT] {s}")
                out.append(s)
    # 잔여
    s = buff.decode("ascii", errors="ignore").strip()
    if s:
        print(f"{now_ms()} INFO: [RX/TXT] {s}")
        out.append(s)
    return out

def send_frame(ser: serial.Serial, cfg: AppConfig, cmd_hex: str, tag: Optional[str] = None) -> List[str]:
    """
    EB90 + addr8 + cmd_hex + term 전송 → 수신 수집
    """
    payload = f"EB90{cfg.addr8}{cmd_hex}{cfg.term}"
    if tag:
        print(f"{now_ms()} INFO: [TX/{tag}] {payload.encode('ascii', errors='ignore')}")
    else:
        print(f"{now_ms()} INFO: [TX] {payload.encode('ascii', errors='ignore')}")
    write_text(ser, payload)
    return read_lines(ser, cfg.rx_timeout)

def send_with_retry(ser: serial.Serial, cfg: AppConfig, cmd_hex: str, tag: str, expect_regex: str, max_retry: int = 3) -> List[str]:
    """
    1회 전송 → 기대 패턴 없으면 재시도 (최대 max_retry)
    """
    for i in range(max_retry):
        lines = send_frame(ser, cfg, cmd_hex, tag=tag if i == 0 else f"{tag}#{i+1}")
        joined = " ".join(lines)
        if re.search(expect_regex, joined, re.IGNORECASE):
            return lines
        sleep_ms(200)
    return lines

# -----------------------------
# ACK/상태 파싱
# -----------------------------

def parse_ack_relaxed(line: str) -> Optional[dict]:
    """
    ACK 느슨 파서
    정상형: 1ACFB1FF<ADDR8>00000000<CMD4><CODE2>
    느슨형:        FF<ADDR8>00000000<CMD4><CODE2>
    """
    h = only_hex(line)
    if len(h) < 8 + 8 + 4 + 2:
        return None
    m = re.search(r"1ACFB1FF([0-9A-F]{8})00000000([0-9A-F]{4})([0-9A-F]{2})", h)
    if not m:
        m = re.search(r"FF([0-9A-F]{8})00000000([0-9A-F]{4})([0-9A-F]{2})", h)
    if not m:
        return None
    addr, cmd4, code2 = m.group(1), m.group(2), m.group(3)
    return {"addr": addr, "cmd": cmd4.upper(), "code": code2.upper(), "raw_hex": h}

def is_ack_line(s: str) -> bool:
    return parse_ack_relaxed(s) is not None

def is_status_line(s: str) -> bool:
    h = only_hex(s)
    return ("1ACF01FF" in h) or re.search(r"CF01FF[0-9A-F]{8}", h) is not None

VEHICLE_TYPE_MAP = {
    0x0: "정상 데이터",
    0xA: "하트비트",
    0xC: "지자기 초기화 성공",
    0xB: "강자성 접근",
    0xD: "강자성 장시간 접근",
    0xE: "강자성 이탈",
    0x3: "지하 케이블 간섭",
}

VEHICLE_STATE_MAP = {
    0x0: "차량 없음",
    0x1: "차량 있음",
}

LOCK_STATE_MAP = {
    0x00: "승강 중",
    0x10: "정상 올림",
    0x20: "정상 내림",
    0x22: "잠금 내리고 휴면",
    0x23: "임시 휴면(통신)",
    0x1F: "장애물 후 올림",
    0x2F: "장애물 후 내림",
    0xFF: "이상",
}

FAULT_BIT_MAP = {
    0: "지자기 센서 고장",
    1: "마이크로웨이브 레이더 고장",
    2: "각도 센서 고장",
    3: "탐침 통신 고장",
    4: "승강 장애물 경보",
    5: "흔들림 경보",
    6: "승강 시간 초과",
    7: "차단판 고착",
}

def _decode_faults(byte_val: int) -> List[str]:
    faults = []
    for bit, name in FAULT_BIT_MAP.items():
        if byte_val & (1 << bit):
            faults.append(name)
    return faults

def parse_status_v2(line: str) -> dict:
    """
    확장 상태(1ACF01FF …) 파싱
    F5 구분자가 없는 축약형 프레임도 허용한다.
    """
    h = only_hex(line)
    out = {"raw": h}
    if not h:
        return out

    pairs = [h[i:i+2] for i in range(0, len(h), 2)]
    pairs_upper = [p.upper() for p in pairs]

    if len(pairs) < 12:
        return out

    # 기본 헤더 검사 (관대 모드)
    if not (pairs_upper[0] == "1A" and pairs_upper[1] == "CF" and pairs_upper[2] == "01"):
        if "CF01FF" not in h.upper():
            return out

    # 주소 및 헤더 필드
    if len(pairs) >= 8:
        addr = "".join(pairs[4:8]).upper()
        out["addr"] = addr
        if len(addr) >= 6:
            out["addr_core"] = addr[-6:]
    try:
        out["group_addr"] = int(pairs[3], 16)
    except (IndexError, ValueError):
        pass
    try:
        out["lora_channel"] = int(pairs[4], 16)
    except (IndexError, ValueError):
        pass

    body_pairs = pairs[8:]
    body_upper = [p.upper() for p in body_pairs]

    if not body_pairs:
        return out

    def _int_safe(hex_str: str) -> Optional[int]:
        try:
            return int(hex_str, 16)
        except (TypeError, ValueError):
            return None

    veh_byte = _int_safe(body_pairs[0]) if len(body_pairs) >= 1 else None
    if veh_byte is not None:
        veh_type = veh_byte >> 4
        veh_state = veh_byte & 0x0F
        out["vehicle_type_code"] = veh_type
        out["vehicle_state_code"] = veh_state
        out["vehicle_type"] = VEHICLE_TYPE_MAP.get(veh_type, f"기타(0x{veh_type:X})")
        out["vehicle_state"] = VEHICLE_STATE_MAP.get(veh_state, f"상태코드(0x{veh_state:X})")
        out["vehicle_present"] = veh_state > 0

    lock_raw = _int_safe(body_pairs[1]) if len(body_pairs) >= 2 else None
    if lock_raw is not None:
        out["lock_state_raw"] = lock_raw
        out["lock_state"] = LOCK_STATE_MAP.get(lock_raw, f"0x{lock_raw:02X}")

    vbat_raw = _int_safe(body_pairs[2]) if len(body_pairs) >= 3 else None
    if vbat_raw is not None:
        out["vbat_value"] = vbat_raw / 10.0
        out["vbat"] = f"{vbat_raw / 10:.2f}V"
    else:
        out["vbat"] = None

    fault_raw = _int_safe(body_pairs[3]) if len(body_pairs) >= 4 else None
    if fault_raw is not None:
        out["fault_raw"] = f"0x{fault_raw:02X}"
        out["faults"] = _decode_faults(fault_raw)
    else:
        out["faults"] = []

    if len(body_pairs) >= 5:
        out["signal"] = _int_safe(body_pairs[4])
    if len(body_pairs) >= 6:
        out["battery_percent"] = _int_safe(body_pairs[5])
    if len(body_pairs) >= 7:
        out["parking_seq"] = _int_safe(body_pairs[6])
    if len(body_pairs) >= 8:
        out["packet_seq"] = _int_safe(body_pairs[7])
    if len(body_pairs) >= 9:
        out["up_deg"] = _int_safe(body_pairs[8])
    else:
        out["up_deg"] = None
    if len(body_pairs) >= 10:
        out["radar_param1"] = _int_safe(body_pairs[9])
    if len(body_pairs) >= 11:
        out["radar_param2"] = _int_safe(body_pairs[10])
    if len(body_pairs) >= 12:
        out["geomag_param"] = _int_safe(body_pairs[11])
    if len(body_pairs) >= 13:
        out["infrared_data"] = _int_safe(body_pairs[12])

    # 센서 RAW: F5가 있으면 직전 바이트, 없으면 끝에서 두 번째 바이트 사용
    sensor_pair = None
    if "F5" in body_upper:
        idx = len(body_upper) - 1 - body_upper[::-1].index("F5")
        if idx > 0:
            sensor_pair = body_pairs[idx - 1]
    if sensor_pair is None and len(body_pairs) >= 2:
        sensor_pair = body_pairs[-2]
    sensor_val = _int_safe(sensor_pair) if sensor_pair is not None else None
    out["sensor_raw"] = f"0x{sensor_val:02X}" if sensor_val is not None else None

    # CRC(마지막 바이트) 기록
    if body_pairs:
        out["crc_raw"] = body_pairs[-1].upper()

    # 설정 에코에서 각도 추정 (있으면 표시)
    up_echo = re.search(r"C7([0-9A-F]{2})", h)
    mid_echo = re.search(r"C8([0-9A-F]{2})", h)
    out["up_deg_setting"] = int(up_echo.group(1), 16) if up_echo else None
    out["mid_deg_setting"] = int(mid_echo.group(1), 16) if mid_echo else None

    return out

def summarize_status(st: dict) -> str:
    addr = st.get("addr") or "????"
    lock_txt = st.get("lock_state") or "잠금상태?"
    vehicle_type = st.get("vehicle_type")
    vehicle_state = st.get("vehicle_state")
    vehicle_txt = f"{vehicle_type}/{vehicle_state}" if vehicle_type and vehicle_state else None
    vbat = st.get("vbat") or "?"
    percent = st.get("battery_percent")
    if percent is not None:
        batt_txt = f"{vbat}({percent}%)"
    else:
        batt_txt = vbat
    signal = st.get("signal")
    signal_txt = f"{signal}" if signal is not None else "?"
    faults = st.get("faults") or []
    fault_txt = "없음" if not faults else ", ".join(faults)
    up = st.get("up_deg")
    up_txt = f"{up}°" if up is not None else "?"
    sensor = st.get("sensor_raw")
    parking = st.get("parking_seq")
    packet = st.get("packet_seq")
    seq_txt = f"P{parking}/N{packet}" if parking is not None and packet is not None else "seq?"

    parts = [
        f"addr={addr}",
        f"잠금={lock_txt}",
        f"차량={vehicle_txt or '정보없음'}",
        f"배터리={batt_txt}",
        f"신호={signal_txt}",
        f"고장={fault_txt}",
        f"seq={seq_txt}",
        f"up={up_txt}",
        f"sensor={sensor}",
    ]
    return " | ".join(parts)

def log_status_details(st: dict):
    details: List[tuple[str, str]] = []
    vt = st.get("vehicle_type")
    vs = st.get("vehicle_state")
    vt_code = st.get("vehicle_type_code")
    vs_code = st.get("vehicle_state_code")
    if vt is not None and vs is not None and vt_code is not None and vs_code is not None:
        details.append(("차량데이터", f"{vt} / {vs} (0x{vt_code:X}{vs_code:X})"))
    lock = st.get("lock_state")
    lock_raw = st.get("lock_state_raw")
    if lock is not None and lock_raw is not None:
        details.append(("잠금상태", f"{lock} (0x{lock_raw:02X})"))
    vbat = st.get("vbat")
    percent = st.get("battery_percent")
    if vbat or percent is not None:
        details.append(("배터리", f"{vbat or '?'} / {percent if percent is not None else '?'}%"))
    signal = st.get("signal")
    if signal is not None:
        details.append(("4G 신호", f"{signal}"))
    faults = st.get("faults") or []
    fault_raw = st.get("fault_raw")
    if fault_raw or faults:
        details.append(("고장 코드", f"{fault_raw or '?'} ({', '.join(faults) if faults else '없음'})"))
    lora = st.get("lora_channel")
    if lora is not None:
        details.append(("LoRa 채널", f"{lora}"))
    parking = st.get("parking_seq")
    packet = st.get("packet_seq")
    if parking is not None or packet is not None:
        details.append(("주차/패킷", f"P{parking if parking is not None else '?'} / N{packet if packet is not None else '?'}"))
    up = st.get("up_deg")
    if up is not None:
        details.append(("올림 각도", f"{up}°"))
    up_set = st.get("up_deg_setting")
    if up_set is not None:
        details.append(("설정 상승각", f"{up_set}°"))
    mid_set = st.get("mid_deg_setting")
    if mid_set is not None:
        details.append(("설정 중간각", f"{mid_set}°"))
    radar1 = st.get("radar_param1")
    radar2 = st.get("radar_param2")
    if radar1 is not None or radar2 is not None:
        details.append(("레이더 파라미터", f"{radar1 if radar1 is not None else '?'} / {radar2 if radar2 is not None else '?'}"))
    geomag = st.get("geomag_param")
    if geomag is not None:
        details.append(("지자기 파라미터", f"0x{geomag:02X}"))
    infrared = st.get("infrared_data")
    if infrared is not None:
        details.append(("적외선 데이터", f"0x{infrared:02X}"))
    sensor = st.get("sensor_raw")
    if sensor is not None:
        details.append(("Sensor RAW", sensor))
    crc = st.get("crc_raw")
    if crc is not None:
        details.append(("CRC", f"0x{crc}"))

    for name, value in details:
        print(f"{now_ms()} INFO: [세부] {name}: {value}")

# -----------------------------
# 검증/기능
# -----------------------------

def _check_ack(lines: List[str], expect_cmd: str) -> Optional[dict]:
    expect = expect_cmd.upper()
    for ln in lines or []:
        a = parse_ack_relaxed(ln)
        if not a:
            continue
        cmd = a["cmd"]
        if cmd == expect or cmd.endswith(expect):
            return a
    return None

def _read_extra(ser: serial.Serial, seconds: float) -> List[str]:
    """추가 대기 수신(패시브)"""
    return read_lines(ser, seconds)

def query_with_sensor_summary(ser: serial.Serial, cfg: AppConfig, max_retry: int = 3):
    # 한 번만 보내고, 안 오면 재시도 (과다 송신 방지)
    lines1 = send_with_retry(ser, cfg, CMDS["extq"], tag="extq", expect_regex=r"(1ACF01FF|CF01FF|FF[0-9A-F]{8}000000000033)", max_retry=max_retry)
    lines2 = send_with_retry(ser, cfg, CMDS["query"], tag="query", expect_regex=r"(FF[0-9A-F]{8}000000000101|0101)", max_retry=max_retry)
    all_lines = lines1 + lines2

    last_stat = None
    for ln in all_lines:
        if is_status_line(ln):
            last_stat = parse_status_v2(ln)

    if last_stat:
        print(f"{now_ms()} INFO: [요약] {summarize_status(last_stat)}")
        log_status_details(last_stat)
    else:
        # 마지막으로 3초 더 듣기 (기본 2초에서 확대)
        extra = _read_extra(ser, 3.0)
        for ln in extra:
            if is_status_line(ln):
                last_stat = parse_status_v2(ln)
        if last_stat:
            print(f"{now_ms()} INFO: [요약] {summarize_status(last_stat)}")
            log_status_details(last_stat)
        else:
            print(f"{now_ms()} INFO: [요약] 확장 상태 프레임(1ACF01FF…)을 받지 못했습니다.")

def do_up(ser: serial.Serial, cfg: AppConfig):
    lines = send_frame(ser, cfg, CMDS["up"], tag="up")
    ack = _check_ack(lines, "0234")
    if ack:
        print(f"{now_ms()} INFO: [ACK] up 0x{ack['code']}")

def do_down(ser: serial.Serial, cfg: AppConfig):
    lines = send_frame(ser, cfg, CMDS["down"], tag="down")
    ack = _check_ack(lines, "0235")
    if ack:
        print(f"{now_ms()} INFO: [ACK] down 0x{ack['code']}")

def do_up_sensor(ser: serial.Serial, cfg: AppConfig):
    lines = send_frame(ser, cfg, CMDS["up_sensor"], tag="sensor-up")
    ack = _check_ack(lines, "0204")
    if ack:
        print(f"{now_ms()} INFO: [ACK] sensor-up 0x{ack['code']}")

def do_down_sensor(ser: serial.Serial, cfg: AppConfig):
    lines = send_frame(ser, cfg, CMDS["down_sensor"], tag="sensor-down")
    ack = _check_ack(lines, "0205")
    if ack:
        print(f"{now_ms()} INFO: [ACK] sensor-down 0x{ack['code']}")

def do_init_mode3(ser: serial.Serial, cfg: AppConfig):
    """
    초기화(0x33): 모드3으로 전환하며 차단판을 내리고 휴면 상태에 진입.
    이후 올리기는 강제 명령(0x34) 또는 현장 조작으로 수행해야 함.
    """
    lines = send_frame(ser, cfg, CMDS["init_mode3"], tag="init")
    ack = _check_ack(lines, "0233")
    if ack:
        ok = ack["code"] in ("00", "01")
        print(f"{now_ms()} INFO: init ACK 수신: code=0x{ack['code']} ({'OK' if ok else 'NG'})")
    else:
        print(f"{now_ms()} WARN: init ACK 미수신 – 장치 응답을 확인하세요.")
    print(f"{now_ms()} INFO: 참고) 초기화 후 장치는 차단판을 내리고 휴면 상태(모드3)로 들어갑니다.")

def do_alarm_hold(ser: serial.Serial, cfg: AppConfig, sec: float = 3.0, hz: float = 4.0):
    interval = 1.0 / max(1.0, hz)
    t_end = time.time() + max(0.2, sec)
    count = 0
    while time.time() < t_end:
        lines = send_frame(ser, cfg, CMDS["alarm"], tag="07")
        _ = _check_ack(lines, "0207")
        count += 1
        sleep_ms(int(interval * 1000))
    print(f"{now_ms()} INFO: [HOLD] 0207 x{count} (~{sec:.1f}s @ {hz:.1f}Hz)")

def do_alarm_long(ser: serial.Serial, cfg: AppConfig):
    lines = send_frame(ser, cfg, CMDS["alarm_long"], tag="0208")
    ack = _check_ack(lines, "0208")
    if ack:
        print(f"{now_ms()} INFO: [ACK] 0208 0x{ack['code']}")

def cancel_alarm(ser: serial.Serial, cfg: AppConfig):
    lines = send_frame(ser, cfg, CMDS["alarm_cancel"], tag="0209")
    ack = _check_ack(lines, "0209")
    if ack:
        print(f"{now_ms()} INFO: [ACK] 0209 0x{ack['code']}")

def set_up_angle(ser: serial.Serial, cfg: AppConfig, deg: int):
    """
    권장 입력: 25~90° (매뉴얼), 허용 범위: 0~255
    """
    val = clamp_byte(deg)
    if not (0 <= deg <= 255):
        print(f"{now_ms()} WARN: 입력 {deg}° → 0~255로 클램프: {val}°")
    print(f"{now_ms()} INFO: (참고) 매뉴얼 범위: 25~90°, 소프트 제한: 0~255")
    cmd = f"{CMDS['set_up_angle']}{val:02X}"
    lines = send_frame(ser, cfg, cmd, tag="C7")
    ack = _check_ack(lines, "C7")
    if ack:
        ok = ack["code"] in ("00", "01")
        print(f"{now_ms()} INFO: C7 ACK 수신: code=0x{ack['code']} ({'OK' if ok else 'NG'})")
    else:
        print(f"{now_ms()} WARN: C7 ACK 미수신 – 재시도 또는 상태 재조회 권장")

def set_mid_angle(ser: serial.Serial, cfg: AppConfig, deg: int):
    """
    권장 입력: 15~32° (매뉴얼), 허용 범위: 0~255
    """
    val = clamp_byte(deg)
    if not (0 <= deg <= 255):
        print(f"{now_ms()} WARN: 입력 {deg}° → 0~255로 클램프: {val}°")
    print(f"{now_ms()} INFO: (참고) 매뉴얼 범위: 15~32°, 소프트 제한: 0~255")
    cmd = f"{CMDS['set_mid_angle']}{val:02X}"
    lines = send_frame(ser, cfg, cmd, tag="C8")
    ack = _check_ack(lines, "C8")
    if ack:
        ok = ack["code"] in ("00", "01")
        print(f"{now_ms()} INFO: C8 ACK 수신: code=0x{ack['code']} ({'OK' if ok else 'NG'})")
    else:
        print(f"{now_ms()} WARN: C8 ACK 미수신 – 재시도 또는 상태 재조회 권장")

def set_bounce(ser: serial.Serial, cfg: AppConfig, tenth_deg: int):
    val = clamp_byte(tenth_deg)
    cmd = f"{CMDS['set_bounce']}{val:02X}"
    lines = send_frame(ser, cfg, cmd, tag="F8")
    ack = None
    for ln in lines or []:
        a = parse_ack_relaxed(ln)
        if a and (a["cmd"] in ("F8", "00F8")):
            ack = a
            break
    if ack:
        ok = ack["code"] in ("00", "01")
        print(f"{now_ms()} INFO: F8 ACK 수신: code=0x{ack['code']} ({'OK' if ok else 'NG'})")
    else:
        print(f"{now_ms()} WARN: F8 ACK 미수신 – 재시도 또는 상태 재조회 권장")

def set_heartbeat(ser: serial.Serial, cfg: AppConfig, hb_10s: int):
    val = clamp_byte(hb_10s)
    cmd = f"{CMDS['set_hb']}{val:02X}"
    lines = send_frame(ser, cfg, cmd, tag="F5")
    ack = None
    for ln in lines or []:
        a = parse_ack_relaxed(ln)
        if a and (a["cmd"] in ("F5", "00F5")):
            ack = a
            break
    if ack:
        ok = ack["code"] in ("00", "01")
        print(f"{now_ms()} INFO: F5 ACK 수신: code=0x{ack['code']} ({'OK' if ok else 'NG'})")
    else:
        print(f"{now_ms()} WARN: F5 ACK 미수신 – 재시도 또는 상태 재조회 권장")

def set_feedback_mode(ser: serial.Serial, cfg: AppConfig, enabled: int):
    val = clamp_byte(enabled)
    cmd = f"{CMDS['set_feedback']}{val:02X}"
    lines = send_frame(ser, cfg, cmd, tag="C5")
    ack = _check_ack(lines, "C5")
    if ack:
        ok = ack["code"] in ("00", "01")
        print(f"{now_ms()} INFO: C5 ACK 수신: code=0x{ack['code']} ({'OK' if ok else 'NG'})")
    else:
        print(f"{now_ms()} WARN: C5 ACK 미수신 – 재시도 또는 상태 재조회 권장")

def set_solar_check(ser: serial.Serial, cfg: AppConfig, enabled: int):
    val = clamp_byte(enabled)
    cmd = f"{CMDS['set_solar_check']}{val:02X}"
    lines = send_frame(ser, cfg, cmd, tag="C6")
    ack = _check_ack(lines, "C6")
    if ack:
        ok = ack["code"] in ("00", "01")
        print(f"{now_ms()} INFO: C6 ACK 수신: code=0x{ack['code']} ({'OK' if ok else 'NG'})")
    else:
        print(f"{now_ms()} WARN: C6 ACK 미수신 – 재시도 또는 상태 재조회 권장")

def set_shake_alarm(ser: serial.Serial, cfg: AppConfig, deg: int):
    if deg <= 0:
        print(f"{now_ms()} WARN: 흔들림 경보 매개변수는 1 이상이어야 합니다. 입력={deg}")
        return
    val = clamp_byte(deg)
    cmd = f"{CMDS['set_shake_alarm']}{val:02X}"
    lines = send_frame(ser, cfg, cmd, tag="F9")
    ack = _check_ack(lines, "F9")
    if ack:
        ok = ack["code"] in ("00", "01")
        print(f"{now_ms()} INFO: F9 ACK 수신: code=0x{ack['code']} ({'OK' if ok else 'NG'})")
    else:
        print(f"{now_ms()} WARN: F9 ACK 미수신 – 재시도 또는 상태 재조회 권장")

def reboot_sequence(ser: serial.Serial, cfg: AppConfig):
    """
    재부팅(0312): ACK가 바로 안 올 수도 있음.
    보내고 1.5s~2.0s 대기한 뒤 확장상태 다시 받기 시도.
    """
    lines = send_frame(ser, cfg, CMDS["reboot"], tag="0312")
    ack = _check_ack(lines, "0312")
    if ack:
        ok = ack["code"] in ("00", "01")
        print(f"{now_ms()} INFO: 0312 ACK 수신: code=0x{ack['code']} ({'OK' if ok else 'NG'})")
    else:
        print(f"{now_ms()} WARN: 0312 ACK 미수신 – 장치 즉시 리셋 가능성")
    sleep_ms(1800)

# -----------------------------
# 포트 스캔/선택
# -----------------------------

def pick_serial_port() -> Optional[str]:
    ports = list(list_ports.comports())
    if not ports:
        print("사용 가능한 시리얼 포트가 없습니다.")
        return None
    print("=== 사용 가능한 포트 ===")
    for i, p in enumerate(ports):
        print(f" {i}) {p.device}  [{p.description}]")
    while True:
        sel = input("포트 번호를 선택하세요 (q=취소): ").strip()
        if sel.lower() == 'q':
            return None
        if sel.isdigit():
            idx = int(sel)
            if 0 <= idx < len(ports):
                return ports[idx].device
        print("다시 입력해주세요.")

# -----------------------------
# 메인
# -----------------------------

def main():
    port = pick_serial_port()
    if not port:
        print("취소되었습니다.")
        return

    addr_in = input("장치 ID(예: 33ED4B 또는 0033ED4B): ").strip()
    addr8 = pad_addr8(addr_in)
    if len(addr8) != 8:
        print("주소는 6자리(자동 00프리픽스) 또는 8자리 HEX여야 합니다.")
        return

    term_in = input("TERM 입력 (기본 \\r\\n, 빈 엔터=기본): ").strip()
    term = "\r\n" if not term_in else term_in.encode('utf-8').decode('unicode_escape')

    print(f"{now_ms()} INFO: 포트 오픈: {port} @ 9600bps")
    print(f"{now_ms()} INFO: addr={addr8}  TERM='{show_term_literal(term)}'")
    print(f"{now_ms()} INFO: (참고) 상승각 범위 25~90°, 중간각 범위 15~32°")

    cfg = AppConfig(
        port=port,
        baud=9600,
        addr8=addr8,
        term=term,
        timeout=1.0,
        rx_timeout=4.5,
    )

    with serial.Serial(cfg.port, cfg.baud, timeout=cfg.timeout) as ser:
        while True:
            print("\n==== 메뉴 ====")
            print(" 1) 상태 질의 (확장+기본)")
            print(" 2) 올림(34)")
            print(" 3) 내림(35)")
            print(" 4) 센서모드 올림(0204)")
            print(" 5) 센서모드 내림(0205)")
            print(" 6) 초기화(33) 모드3 전환")
            print(" 7) 경보(07) 3초@4Hz")
            print(" 8) 경보(08) 50초")
            print(" 9) 경보 취소(09)")
            print("10) 상승각(C7) 설정")
            print("11) 중간각(C8) 설정")
            print("12) 반동각(F8) 설정(0.1도 단위)")
            print("13) 하트비트(F5) 설정(10초 단위)")
            print("14) 흔들림 경보(F9) 설정(1도 단위)")
            print("15) 하행 피드백(C5) 설정")
            print("16) 태양광 검사(C6) 설정")
            print("17) 재부팅(0312)")
            print(" q) 종료")
            sel = input("선택: ").strip().lower()

            if sel == "1":
                query_with_sensor_summary(ser, cfg, max_retry=3)
            elif sel == "2":
                do_up(ser, cfg)
            elif sel == "3":
                do_down(ser, cfg)
            elif sel == "4":
                do_up_sensor(ser, cfg)
            elif sel == "5":
                do_down_sensor(ser, cfg)
            elif sel == "6":
                do_init_mode3(ser, cfg)
            elif sel == "7":
                do_alarm_hold(ser, cfg, sec=3.0, hz=4.0)
            elif sel == "8":
                do_alarm_long(ser, cfg)
            elif sel == "9":
                cancel_alarm(ser, cfg)
            elif sel == "10":
                try:
                    deg = int(input("상승각(정수, 권장 25~90, 허용 0~255): ").strip())
                except:
                    print("정수를 입력하세요.")
                    continue
                set_up_angle(ser, cfg, deg)
            elif sel == "11":
                try:
                    deg = int(input("중간각(정수, 권장 15~32, 허용 0~255): ").strip())
                except:
                    print("정수를 입력하세요.")
                    continue
                set_mid_angle(ser, cfg, deg)
            elif sel == "12":
                try:
                    td = int(input("반동각(정수, 0.1° 단위. 예: 10=1.0°): ").strip())
                except:
                    print("정수를 입력하세요.")
                    continue
                set_bounce(ser, cfg, td)
            elif sel == "13":
                try:
                    hb = int(input("하트비트(정수, 10초 단위. 예: 3=30초): ").strip())
                except:
                    print("정수를 입력하세요.")
                    continue
                set_heartbeat(ser, cfg, hb)
            elif sel == "14":
                try:
                    shake = int(input("흔들림 경보 각도(정수, 1° 단위. 권장 5): ").strip())
                except:
                    print("정수를 입력하세요.")
                    continue
                set_shake_alarm(ser, cfg, shake)
            elif sel == "15":
                try:
                    fb = int(input("하행 명령 피드백 (0=비활성화, 1=활성화): ").strip())
                except:
                    print("정수를 입력하세요.")
                    continue
                set_feedback_mode(ser, cfg, fb)
            elif sel == "16":
                try:
                    solar = int(input("태양광 검사 (0=비활성화, 1=활성화): ").strip())
                except:
                    print("정수를 입력하세요.")
                    continue
                set_solar_check(ser, cfg, solar)
            elif sel == "17":
                reboot_sequence(ser, cfg)
            elif sel == "q":
                print("종료합니다.")
                break
            else:
                print("다시 선택하세요.")

if __name__ == "__main__":
    main()
