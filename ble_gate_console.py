#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import asyncio
import logging
import re
import argparse
import time
from typing import Optional, Tuple, Dict, Any

from bleak import BleakScanner, BleakClient
from bleak.backends.device import BLEDevice

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
log = logging.getLogger("ble-console")

UUID_RX = "0000fff1-0000-1000-8000-00805f9b34fb"   # Notify
UUID_TX_FALLBACKS = [
    "0000fff2-0000-1000-8000-00805f9b34fb",        # 기본 Write
    "0000fff1-0000-1000-8000-00805f9b34fb",        # 필요 시 Write도 FFF1로
]

WAKE = "12345678"
HDR = "EB90"

STATE_MAP = {
    0x00: "승강 중",
    0x10: "정상 올림",
    0x20: "정상 내림",
    0x22: "내리고 휴면",
    0x23: "임시 내림(통신복구 시 해제)",
    0x1F: "장애물 후 올림",
    0x2F: "장애물 후 내림",
    0xFF: "이상",
}

def to_hex(n: int, width: int = 2) -> str:
    return f"{n:0{width}X}"

def norm_addr(addr: str) -> str:
    s = re.sub(r"[^0-9A-Fa-f]", "", addr).upper()
    if len(s) == 8:
        log.info(f"8자리 주소 입력 감지: {s} (장치에 따라 6자리만 의미를 가질 수 있음)")
        return s
    if len(s) == 6:
        return s
    raise ValueError("주소는 6 또는 8자리 HEX. 예) 33ED4A / 0033ED4A / FFFFFFFF")

def build_payload(addr_hex: str, body_hex: str) -> bytes:
    return (WAKE + HDR + addr_hex + body_hex + "\r\n").encode("ascii")

def encode_cfg(op_hex: str, param_hex: str, use_extended: bool) -> str:
    op = int(op_hex, 16)
    pr = int(param_hex, 16)
    if not use_extended:
        return f"{op_hex}{param_hex}"
    high = (op & 0xF0) >> 4
    low = (op & 0x0F)
    if high == 0xC:
        head = f"0C{to_hex(low)}"
    elif high == 0xF:
        head = f"0F{to_hex(low)}"
    else:
        head = op_hex
    return f"{head}{param_hex}"

def parse_ack_line(s: str) -> Optional[Tuple[int, int]]:
    hexpart = re.sub(r"[^0-9A-Fa-f]", "", s)
    if len(hexpart) < 6:
        return None
    tail = hexpart[-6:]
    try:
        cmd = int(tail[2:4], 16)
        code = int(tail[4:6], 16)
        return (cmd, code)
    except Exception:
        return None

# ==== [개선] 확장 상태 프레임 상세 디코더 ====
def decode_ext_status(hexline: str) -> Optional[Dict[str, Any]]:
    """
    1ACF01FF aaaa aaaa ss vv f? ... [ ... ] [tt cc]
    대략적인 의미를 휴리스틱으로 해석 (이미 현장 로그로 검증된 필드만 '확정'으로 표기)
    확정:
      - state(코드/텍스트), vbat(디시볼트→볼트), trailer(op,code)
      - addr_guess(헤더 내 추정 주소)
    나머지는 'raw_fields'로 함께 제공
    """
    h = re.sub(r"[^0-9A-Fa-f]", "", hexline).upper()
    if not h.startswith("1ACF01FF"):
        return None
    parts = re.findall(r"[0-9A-F]{2}", h)
    if len(parts) < 12:
        return None
    try:
        # 주소 추정: parts[4:8]
        addr_guess = "".join(parts[4:8])
        state_code = int(parts[9], 16)
        state_text = STATE_MAP.get(state_code, f"0x{state_code:02X}")
        vbat_raw = int(parts[10], 16)  # 0.1V 단위
        vbat = vbat_raw / 10.0

        # 고장 바이트 후보(현장에선 0x00이 ‘정상’로 지속 관찰) → 확정 판단은 보수적으로
        fault_byte = int(parts[11], 16)

        # 트레일러 (마지막 2바이트): 최근/동시 보고 코드가 붙는 경우가 있어 그대로 공개
        trailer_op = int(parts[-2], 16)
        trailer_code = int(parts[-1], 16)

        # 나머지 필드도 함께 보여주기 위해 보관
        info = {
            "addr_guess": addr_guess,
            "state_code": state_code,
            "state_text": state_text,
            "vbat_v": vbat,
            "fault_byte": fault_byte,
            "trailer_op": trailer_op,
            "trailer_code": trailer_code,
            "raw_bytes": parts,
        }
        return info
    except Exception:
        return None

def describe_ext_status(info: Dict[str, Any]) -> str:
    # 사람이 읽기 쉬운 한 줄 설명
    addr = info.get("addr_guess", "????")
    st  = info.get("state_text", "?")
    vb  = info.get("vbat_v", None)
    ft  = info.get("fault_byte", None)
    tr_op = info.get("trailer_op", None)
    tr_cd = info.get("trailer_code", None)

    pieces = []
    pieces.append(f"addr={addr}")
    pieces.append(f"state={st}")
    if vb is not None:
        pieces.append(f"Vbat={vb:.2f}V")
    if ft is not None:
        pieces.append(f"fault=0x{ft:02X}")
    if tr_op is not None and tr_cd is not None:
        pieces.append(f"tail=0x{tr_op:02X} 0x{tr_cd:02X}")
    return " | ".join(pieces)

async def scan_devices(scan_secs: float = 8.0) -> Dict[int, BLEDevice]:
    log.info(f"BLE 스캔 중… ({scan_secs:.1f}초)")
    devs = await BleakScanner.discover(timeout=scan_secs)
    picked = {}
    for i, d in enumerate(devs):
        name = d.name or "Unknown"
        log.info(f"[{i:2d}] {name} ({d.address})")
        picked[i] = d
    return picked

async def pick_device_interactive() -> BLEDevice:
    while True:
        listed = await scan_devices()
        if not listed:
            log.info("발견된 장치가 없습니다. 다시 시도합니다.")
            continue
        print("\n번호 입력 → 연결 | r → 재스캔 | q → 종료")
        sel = input("> ").strip().lower()
        if sel == "q":
            raise SystemExit(0)
        if sel == "r":
            continue
        if not sel.isdigit() or int(sel) not in listed:
            print("잘못된 입력입니다.")
            continue
        return listed[int(sel)]

async def pick_device(name: Optional[str], mac: Optional[str]) -> BLEDevice:
    if not name and not mac:
        return await pick_device_interactive()
    for attempt in range(2):
        devs = await BleakScanner.discover(timeout=8.0)
        cand: Optional[BLEDevice] = None
        for d in devs:
            if mac and d.address.lower() == mac.lower():
                cand = d; break
            if name and (d.name or "").lower() == name.lower():
                cand = d
        if cand:
            log.info(f"선택: {(cand.name or 'Unknown')} ({cand.address})")
            return cand
        if attempt == 0:
            log.info("지정된 장치를 찾지 못했습니다. 한 번 더 스캔합니다…")
    raise RuntimeError("지정된 --name/--mac 장치를 찾지 못했습니다.")

class BLEConsole:
    def __init__(self, addr_hex: str = "FFFFFFFF", force_write_uuid: Optional[str] = None, use_extended_cfg: bool = False):
        self.addr_hex = norm_addr(addr_hex)
        self.use_extended_cfg = use_extended_cfg
        self.write_uuid = force_write_uuid or UUID_TX_FALLBACKS[0]
        self.client: Optional[BleakClient] = None
        self.hold_mode = True
        self.hold_secs = 2.0
        self.hold_hz = 5.0
        self.last_status: Optional[Dict[str, Any]] = None  # [추가] 최근 상태 보관

    async def connect(self, dev: BLEDevice):
        self.client = BleakClient(dev)
        await self.client.connect()
        log.info("연결됨")
        await self.client.start_notify(UUID_RX, self._on_notify)
        log.info(f"Notify ON: {UUID_RX}  |  Write: {self.write_uuid}")

    async def disconnect(self):
        if self.client:
            try: await self.client.stop_notify(UUID_RX)
            except Exception: pass
            try: await self.client.disconnect()
            except Exception: pass
            self.client = None

    def _on_notify(self, _uuid: str, data: bytearray):
        try:
            text = data.decode("ascii", errors="ignore").strip()
            if not text: return
            for line in text.splitlines():
                line = line.strip()
                if not line: continue
                log.info(f"[RX/TXT] {line}")
                ack = parse_ack_line(line)
                if ack:
                    cmd, code = ack
                    log.info(f"[RX/ACK] cmd=0x{cmd:02X} code=0x{code:02X} | raw={line}")
                info = decode_ext_status(line)
                if info:
                    self.last_status = info
                    log.info(f"[RX/STAT] {describe_ext_status(info)}")
        except Exception as e:
            log.warning(f"notify 디코드 오류: {e}")

    async def _tx(self, body_hex: str):
        assert self.client
        p = build_payload(self.addr_hex, body_hex)
        await self.client.write_gatt_char(self.write_uuid, p, response=True)
        log.info(f"[TX] {p!r}")

    async def _hold(self, body_hex: str, secs: float, hz: float):
        interval = max(0.05, 1.0 / max(1.0, hz))
        end_t = time.monotonic() + max(0.1, secs)
        cnt = 0
        while time.monotonic() < end_t:
            await self._tx(body_hex); cnt += 1
            await asyncio.sleep(interval)
        log.info(f"[HOLD] {body_hex} x{cnt} (약 {secs:.1f}s @ {hz:.1f}Hz)")

    async def cmd_query(self):
        await self._tx("0101")
        # [개선] 쿼리 후 잠깐 대기하여 확장 상태 프레임을 함께 받도록
        await asyncio.sleep(0.6)
        if self.last_status:
            log.info(f"[설명] {describe_ext_status(self.last_status)}")

    async def cmd_reset(self):
        await self._tx("0233")

    async def cmd_up(self):
        if self.hold_mode: await self._hold("0234", self.hold_secs, self.hold_hz)
        else: await self._tx("0234")

    async def cmd_down(self):
        if self.hold_mode: await self._hold("0235", self.hold_secs, self.hold_hz)
        else: await self._tx("0235")

    async def cmd_down_sleep(self):
        await self._tx("0206")

    async def cmd_blink(self):
        await self._tx("0207")

    async def cmd_alarm(self):
        await self._tx("0208")

    async def cmd_alarm_cancel(self):
        await self._tx("0209")

    async def cmd_reboot(self):
        await self._tx("0312")

    async def cmd_reconnect(self):
        await self._tx("0314")

    async def cmd_cfg_plain(self, op_hex: str, param_hex: str):
        payload = encode_cfg(op_hex, param_hex, use_extended=False)
        await self._tx(payload)

    async def cmd_cfg_ext(self, op_hex: str, param_hex: str):
        payload = encode_cfg(op_hex, param_hex, use_extended=True)
        await self._tx(payload)

    async def cmd_cfg_auto(self, op_hex: str, param_hex: str):
        if self.use_extended_cfg: await self.cmd_cfg_ext(op_hex, param_hex)
        else: await self.cmd_cfg_plain(op_hex, param_hex)

    def print_menu(self):
        print("\n=== 기능 메뉴 ===")
        print(f"[주소] 현재 BLE 주소: {self.addr_hex} | 설정 인코딩: {'확장(0C/0F...)' if self.use_extended_cfg else '일반(C5xx...)'} | Write UUID: {self.write_uuid}")
        print(f"[유지] 올림/내림 유지 모드: {'ON' if self.hold_mode else 'OFF'} (기본 ON) | {self.hold_secs:.1f}s @ {self.hold_hz:.1f}Hz")
        print(" 1) 상태 조회 (0101)")
        print(" 2) 올림 (0234)    ※유지 모드 ON이면 반복 전송")
        print(" 3) 내림 (0235)    ※유지 모드 ON이면 반복 전송")
        print(" 4) 내리고 휴면 (0206)")
        print(" 5) 조명 점멸 2s (0207)")
        print(" 6) 경보 50s (0208)")
        print(" 7) 경보 취소 (0209)")
        print(" 8) 초기화/리셋 (0233)")
        print(" 9) 재부팅 (0312)")
        print("10) 서버 재연결 (0314)")
        print("11) 하트비트 주기 (F5)  *초(≥20), 10초 단위")
        print("12) 장애물 회피각 (F8)   *도(0=해제, 0.1도 단위)")
        print("13) 흔들림 민감도 (F9)   *도(1~)")
        print("14) 하행 ACK 설정 (C5)   *0/1")
        print("15) 태양광 검사 (C6)     *0/1")
        print("16) 상승 최대각 (C7)     *도(25~90)")
        print("17) 중간 장애물각 (C8)   *도(15~32)")
        print("18) 유지 모드 토글 (ON↔OFF)")
        print("19) 주소 변경 (6/8HEX: 예 33ED4A / FFFFFFFF)")
        print("20) Write 특성 토글 (FFF2↔FFF1)")
        print("21) 임의 HEX 바디 전송 (예: 0234)")
        print("22) 유지 파라미터 설정 (초/Hz)")
        print("23) 최근 상태 상세보기")
        print(" r) 재스캔 후 장치 변경")
        print(" q) 종료")

    async def interactive_loop(self):
        assert self.client
        while True:
            self.print_menu()
            sel = input("> ").strip().lower()
            if sel == "q": break
            if sel == "r": break
            try:
                if sel == "1": await self.cmd_query()
                elif sel == "2": await self.cmd_up()
                elif sel == "3": await self.cmd_down()
                elif sel == "4": await self.cmd_down_sleep()
                elif sel == "5": await self.cmd_blink()
                elif sel == "6": await self.cmd_alarm()
                elif sel == "7": await self.cmd_alarm_cancel()
                elif sel == "8": await self.cmd_reset()
                elif sel == "9": await self.cmd_reboot()
                elif sel == "10": await self.cmd_reconnect()
                elif sel == "11":
                    sec = int(input("하트비트(초, ≥20): ").strip())
                    if sec < 20: print("최소 20초로 설정합니다."); sec = 20
                    units = round(sec / 10.0); param = max(2, min(255, units))
                    await self.cmd_cfg_auto("F5", to_hex(param))
                elif sel == "12":
                    deg = float(input("회피각(도, 0=해제): ").strip())
                    tenth = int(round(deg * 10.0)); tenth = max(0, min(255, tenth))
                    await self.cmd_cfg_auto("F8", to_hex(tenth))
                elif sel == "13":
                    deg = int(input("흔들림 민감도(도, 최소1): ").strip())
                    deg = max(1, min(255, deg)); await self.cmd_cfg_auto("F9", to_hex(deg))
                elif sel == "14":
                    v = input("ACK 활성(1)/비활성(0): ").strip()
                    pv = "01" if v != "0" else "00"; await self.cmd_cfg_auto("C5", pv)
                elif sel == "15":
                    v = input("태양광 검사 활성(1)/비활성(0): ").strip()
                    pv = "01" if v != "0" else "00"; await self.cmd_cfg_auto("C6", pv)
                elif sel == "16":
                    deg = int(input("상승 최대각(25~90): ").strip())
                    if 25 <= deg <= 90: await self.cmd_cfg_auto("C7", to_hex(deg))
                    else: print("범위를 벗어났습니다. (25~90)")
                elif sel == "17":
                    deg = int(input("중간 장애물각(15~32): ").strip())
                    if 15 <= deg <= 32: await self.cmd_cfg_auto("C8", to_hex(deg))
                    else: print("범위를 벗어났습니다. (15~32)")
                elif sel == "18":
                    self.hold_mode = not self.hold_mode
                    print(f"유지 모드: {'ON' if self.hold_mode else 'OFF'}")
                elif sel == "19":
                    a = input("주소(6/8HEX, 예 33ED4A / FFFFFFFF): ").strip()
                    self.addr_hex = norm_addr(a)
                    print(f"주소 변경: {self.addr_hex}")
                elif sel == "20":
                    self.write_uuid = UUID_TX_FALLBACKS[1] if self.write_uuid == UUID_TX_FALLBACKS[0] else UUID_TX_FALLBACKS[0]
                    print(f"Write UUID 변경: {self.write_uuid}")
                elif sel == "21":
                    body = input("보낼 HEX(예 0234): ").strip().upper().replace(" ", "")
                    if not re.fullmatch(r"[0-9A-F]+", body): print("HEX만 입력하세요.")
                    else: await self._tx(body)
                elif sel == "22":
                    secs = float(input("유지 시간(sec): ").strip())
                    hz   = float(input("유지 주파수(Hz): ").strip())
                    if secs <= 0 or hz <= 0: print("양수만 허용됩니다.")
                    else:
                        self.hold_secs = secs; self.hold_hz = hz
                        print(f"유지 파라미터: {self.hold_secs:.1f}s @ {self.hold_hz:.1f}Hz")
                elif sel == "23":
                    if self.last_status:
                        print("[최근 상태]")
                        print(" " + describe_ext_status(self.last_status))
                        print(" raw:", " ".join(self.last_status.get("raw_bytes", [])))
                    else:
                        print("최근 상태 정보가 없습니다. (먼저 1) 상태 조회 실행 권장)")
                else:
                    print("알 수 없는 선택입니다.")
            except Exception as e:
                log.error(f"실패: {e}")

async def run(args):
    dev = await pick_device(args.name, args.mac)
    console = BLEConsole(
        addr_hex=args.addr,
        force_write_uuid=(f"0000{args.write_ch.lower()}-0000-1000-8000-00805f9b34fb" if args.write_ch else None),
        use_extended_cfg=args.ext_cfg,
    )
    try:
        await console.connect(dev)
        await console.interactive_loop()
    finally:
        await console.disconnect()

def main():
    ap = argparse.ArgumentParser(description="BLE 주차잠금장치 콘솔 테스터 (패치판)")
    ap.add_argument("--name", help="장치 이름으로 선택 (예: 33ED4A)")
    ap.add_argument("--mac",  help="장치 MAC으로 선택")
    ap.add_argument("--addr", default="FFFFFFFF", help="장치 주소 6/8HEX (기본: FFFFFFFF 브로드캐스트)")
    ap.add_argument("--write-ch", choices=["fff1","fff2"], help="강제 Write 특성 선택")
    ap.add_argument("--ext-cfg", action="store_true", help="설정형(C/F계열) 확장 인코딩 사용(0C/0F...)")
    args = ap.parse_args()
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
