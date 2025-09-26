#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import asyncio
import logging
import argparse
import binascii
import re
from typing import Optional, List, Tuple, Dict

from bleak import BleakClient, BleakScanner

# 기본 GATT
UUID_SVC = "0000fff0-0000-1000-8000-00805f9b34fb"
UUID_RX  = "0000fff1-0000-1000-8000-00805f9b34fb"  # notify/read/write도 가능한 경우 있음
UUID_TX  = "0000fff2-0000-1000-8000-00805f9b34fb"  # write

LOG = logging.getLogger("diag")

# ----------------------------
# 유틸: 주소/프레임 빌더
# ----------------------------
def sanitize_addr(addr: str) -> str:
    """장치 주소: 대문자 6HEX (예: 33ED4A)"""
    s = re.sub(r"[^0-9a-fA-F]", "", addr)
    s = s.upper()
    if len(s) != 6:
        raise ValueError("addr는 6자리 HEX여야 합니다. 예: 33ED4A")
    return s

def make_frame(addr_hex: str, cmd: int, term: str) -> bytes:
    # 프리앰블 "12345678" + "EB90" + 주소(3바이트 HEX) + 명령(1바이트 HEX * 2문자) + 종결자
    # ex) 12345678 EB90 33ED4A 0234\r\n  (0x34를 모드3로 보낸다면 0x02 0x34 형태였을 수 있으나
    # 현재 디바이스는 0x34/0x35 단독 ACK를 돌려주는 패턴이므로 그대로 사용)
    base = f"12345678EB90{addr_hex}{cmd:02X}"
    return (base + term).encode("ascii")

# ----------------------------
# 상향 프레임 파서들
# ----------------------------
def strip_ascii_hex(data: bytes) -> Optional[str]:
    """Notify 수신 바이트에서 ASCII HEX만 추출"""
    try:
        s = data.decode("ascii", errors="ignore")
    except Exception:
        return None
    s = s.strip()
    s = re.sub(r"[^0-9A-Fa-f]", "", s)
    if len(s) < 8:
        return None
    return s.upper()

def is_ack_like(hexs: str) -> bool:
    # 예: 1ACF B1 FF 00 33ED4A 33 00 00 00 34 00 00
    # 고정 길이 32자(=16바이트) ACK형 응답이 자주 보였음
    return hexs.startswith("1ACF") and len(hexs) in (32, 34, 36)

def parse_ack_command(hexs: str) -> Optional[int]:
    """
    ACK형(32자 등)에서 마지막 쪽에 붙는 'XX0000'의 XX를 뽑아 명령코드로 추정
    """
    m = re.search(r"([0-9A-F]{2})0000$", hexs)
    if m:
        try:
            return int(m.group(1), 16)
        except ValueError:
            return None
    return None

def is_extended_status(hexs: str) -> bool:
    # 확장 상태는 길이가 더 김 (40자 이상)
    return hexs.startswith("1ACF01") and len(hexs) >= 40

def parse_ext_status(hexs: str) -> Optional[Dict]:
    """
    문서의 '상향 상태 프레임(1ACF...)' 가이드를 기반으로 대략 파싱
    (1ACF)(01=상태)(grp)(ch)(addr3B)(det)(lock)(batV)(fault)(4g)(bat%)(seq)(batch) ...
    """
    try:
        b = bytes.fromhex(hexs)
    except Exception:
        return None
    if len(b) < 16:
        return None
    if not (b[0] == 0x1A and b[1] == 0xCF):
        return None
    if b[2] != 0x01:
        return None

    # 인덱스는 장비 변종마다 약간 다를 수 있어 안전하게 범위체크
    out = {"raw": hexs}
    try:
        group   = b[3]
        ch      = b[4]
        addr    = f"{b[5]:02X}{b[6]:02X}{b[7]:02X}"
        det_raw = b[8]            # 상위4비트: 타입, 하위4비트: 차량유무
        lock    = b[9]            # 락 상태
        bat_v   = b[10]           # 배터리 전압(문서: 값/10 V) 0x7E -> 12.6V 등
        fault   = b[11]           # Fault 비트
        _4g     = b[12]
        batpct  = b[13]
        # seq/batch 있으면 b[14], b[15]
        out.update({
            "group": group, "ch": ch, "addr": addr,
            "det_raw": det_raw, "lock": lock, "bat_raw": bat_v,
            "fault": fault, "sig4g": _4g, "bat_pct": batpct
        })
    except Exception:
        return None

    # 해석들
    out["vehicle_present"] = (det_raw & 0x0F) == 0x01     # 하위 4비트
    out["det_type"]        = (det_raw >> 4) & 0x0F        # 상위 4비트
    out["bat_volt_v"]      = round(bat_v / 10.0, 2)       # 문서 기준: 값/10 = V (모델별 0.01V 단위일 수도 있음)
    out["lock_state_desc"] = {
        0x00: "승강 중",
        0x10: "정상 올림",
        0x20: "정상 내림",
        0x22: "내림+휴면",
        0x23: "내림+임시휴면",
        0x1F: "장애물 후 올림 상태",
        0x2F: "장애물 후 내림 상태",
        0xFF: "이상"
    }.get(out["lock"], f"알수없음(0x{out['lock']:02X})")

    # Fault 비트 해석
    f = out["fault"]
    fault_bits = []
    M = {
        7: "블레이드 걸림(기구물/사람/차량 등 장애)",
        6: "모터 동작 시간초과(모터/구동계 문제 가능)",
        5: "블레이드 흔들림 감지",
        4: "블레이드 장애물 감지",
        3: "센서(Probe) 통신 오류",
        2: "각도 센서 오류(미연결/고장)",
        1: "레이더 센서 오류",
        0: "지자기 센서 오류",
    }
    for bit, msg in M.items():
        if (f >> bit) & 1:
            fault_bits.append(f"Bit{bit}:{msg}")
    out["fault_list"] = fault_bits
    return out

# ----------------------------
# Uplink 수신 감시
# ----------------------------
class Watcher:
    def __init__(self, target_addr_hex: Optional[str] = None):
        self.ext_frames: List[Dict] = []
        self.acks: List[int] = []
        self.target_addr = target_addr_hex  # '33ED4A' 같은 6HEX

    def __call__(self, _: int, data: bytearray):
        hexs = strip_ascii_hex(bytes(data))
        if not hexs:
            return
        # ACK?
        if is_ack_like(hexs):
            cmd = parse_ack_command(hexs)
            if cmd is not None:
                LOG.info("[RX/ACK] cmd=0x%02X | raw=%s", cmd, hexs)
                self.acks.append(cmd)
            else:
                LOG.info("[RX] %s", hexs)
            return

        # 확장 상태?
        if is_extended_status(hexs):
            st = parse_ext_status(hexs)
            if st:
                if (self.target_addr is None) or (st.get("addr") == self.target_addr):
                    LOG.info("[RX/STAT] addr=%s state=%s Vbat=%.2fV fault=%02X (%s) | raw=%s",
                             st["addr"], st["lock_state_desc"], st["bat_volt_v"],
                             st["fault"], ",".join(st["fault_list"]) or "정상", st["raw"])
                    self.ext_frames.append(st)
                else:
                    LOG.info("[RX/STAT] (다른주소=%s) raw=%s", st.get("addr"), st["raw"])
                return

        # 텍스트 메시지(예: 4G reboot...)도 가끔 옴
        try:
            s = bytes(data).decode("utf-8", "ignore").strip()
            if s:
                LOG.info("[RX/TXT] %s", s)
        except Exception:
            pass

# ----------------------------
# BLE 도우미
# ----------------------------
async def pick_device(name: Optional[str], mac: Optional[str], scan_secs: float, retry: int):
    for attempt in range(retry + 1):
        LOG.info("BLE 스캔 중… (%.1f초) [시도 %d/%d]", scan_secs, attempt + 1, retry + 1)
        devs = await BleakScanner.discover(timeout=scan_secs)
        chosen = None
        if mac:
            for d in devs:
                if (d.address or "").upper() == mac.upper():
                    chosen = d
                    break
        elif name:
            for d in devs:
                if (d.name or "").find(name) >= 0:
                    chosen = d
                    break
        else:
            chosen = devs[0] if devs else None

        if chosen:
            LOG.info("선택: %s (%s)", chosen.name, chosen.address)
            return chosen
    raise RuntimeError("대상 장치를 찾지 못했습니다.")

async def safe_get_services(client: BleakClient):
    # bleak 버전 차이를 흡수
    if hasattr(client, "get_services"):
        try:
            svcs = await client.get_services()  # 신버전에서 제거된 환경도 있으므로 try
            return svcs
        except Exception:
            pass
    # 일부 버전은 client.services에 미리 로드됨
    return getattr(client, "services", None)

def choose_write_chars(services, prefer_both=False, prefer_ch: Optional[str]=None) -> List[str]:
    """
    - 기본: fff2 우선
    - --write-both면 fff1, fff2 동시
    - --write-ch로 강제 지정 가능
    """
    have = set()
    if services:
        for s in services:
            for c in s.characteristics:
                have.add(c.uuid.lower())

    f1 = UUID_RX
    f2 = UUID_TX
    r = []

    if prefer_ch:
        u = f"0000{prefer_ch.lower()}-0000-1000-8000-00805f9b34fb"
        if (not have) or (u in have):
            r = [u]
    elif prefer_both:
        cand = [f1, f2]
        for u in cand:
            if (not have) or (u.lower() in have):
                r.append(u)
    else:
        # 기본: fff2 -> 실패 시 fff1
        if (not have) or (f2 in have):
            r = [f2]
        elif f1 in have:
            r = [f1]

    return r or [f2]

# ----------------------------
# 메인 시나리오
# ----------------------------
async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="33ED4A")
    ap.add_argument("--mac")
    ap.add_argument("--addr", default="33ED4A", help="잠금 장치 주소(6HEX)")
    ap.add_argument("--term", default="\\r\\n", help="전송 종결자 표현('\\r\\n' 또는 ';\\r\\n' 등)")
    ap.add_argument("--scan-secs", type=float, default=8.0)
    ap.add_argument("--scan-retry", type=int, default=1)
    ap.add_argument("--write-ch", help="fff1 또는 fff2 강제")
    ap.add_argument("--write-both", action="store_true")
    ap.add_argument("--hold-up", type=float, default=2.0, help="올림 펄스 지속 (초)")
    ap.add_argument("--hold-hz", type=float, default=5.0, help="올림 펄스 반복 Hz")
    ap.add_argument("--down-wait", type=float, default=5.0, help="내리기 전 대기")
    ap.add_argument("--ext-query", action="store_true", help="상태조회(0x01) 연타")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")

    addr_hex = sanitize_addr(args.addr)
    term = args.term.encode("utf-8").decode("unicode_escape")

    dev = await pick_device(args.name, args.mac, args.scan_secs, args.scan_retry)

    async with BleakClient(dev) as client:
        LOG.info("연결됨")

        # 서비스/캐릭터 나열 (bleak 버전별 호환)
        svcs = await safe_get_services(client)
        if svcs:
            LOG.info("== GATT Services/Characteristics ==")
            for s in svcs:
                LOG.info("[Service] %s", s.uuid)
                for c in s.characteristics:
                    LOG.info("  - Char %s  props=%s", c.uuid, list(c.properties))
                    for d in c.descriptors:
                        LOG.info("      * Desc %s", d.uuid)

        # Notify 구독
        watcher = Watcher(target_addr_hex=addr_hex)
        try:
            await client.start_notify(UUID_RX, watcher)
            LOG.info("Notify ON: %s", UUID_RX)
        except Exception:
            # 혹시 fff1이 없으면 무시
            LOG.info("Notify 시작 실패(무시): %s", UUID_RX)

        # 어떤 캐릭터로 write할지 결정
        write_uuids = choose_write_chars(svcs, prefer_both=args.write_both, prefer_ch=args.write_ch)
        LOG.info("Write 사용 UUIDs: %s", ", ".join(write_uuids))

        async def write_all(payload: bytes):
            # 동시에/순차로 모두에 써본다
            for u in write_uuids:
                try:
                    await client.write_gatt_char(u, payload, response=True)
                except Exception:
                    # 어떤 UUID는 response=False만 가능한 경우가 있으니 재시도
                    try:
                        await client.write_gatt_char(u, payload, response=False)
                    except Exception as e2:
                        LOG.debug("write 실패(%s): %s", u, e2)

        # 1) 안전한 초기화: ACK 온전/태양광 검사 끔/리셋
        for cmd in (0xC5, 0x33):  # C5=응답 on, 33=리셋
            await write_all(make_frame(addr_hex, cmd, term))
            await asyncio.sleep(0.5)
        await write_all(make_frame(addr_hex, 0xC6, term))  # 태양광 체크 토글(문서상 0x00/0x01 값이 붙을 수 있으나 기기 변종별 단일 토글 ACK형도 존재)
        await asyncio.sleep(0.5)

        # 2) 확장 상태 조회 (선택)
        if args.ext_query:
            for _ in range(3):
                await write_all(make_frame(addr_hex, 0x01, term))
                await asyncio.sleep(0.8)

        # 3) 올림(0x34) 펄스 홀드
        hold = max(0.3, args.hold_up)
        hz   = max(1.0, args.hold_hz)
        period = 1.0 / hz
        t_end = asyncio.get_event_loop().time() + hold
        while asyncio.get_event_loop().time() < t_end:
            await write_all(make_frame(addr_hex, 0x34, term))
            await asyncio.sleep(period)

        await asyncio.sleep(args.down_wait)

        # 4) 내림(0x35) 펄스 홀드
        t_end = asyncio.get_event_loop().time() + hold
        while asyncio.get_event_loop().time() < t_end:
            await write_all(make_frame(addr_hex, 0x35, term))
            await asyncio.sleep(period)

        # 5) 경광등 테스트(0x07)로 출력계도 체크
        await asyncio.sleep(0.8)
        await write_all(make_frame(addr_hex, 0x07, term))
        await asyncio.sleep(1.5)

        # 6) 마지막 상태 조회
        await write_all(make_frame(addr_hex, 0x01, term))
        await asyncio.sleep(1.0)

        # 진단 요약
        print("\n=== 진단 요약 ===")
        # (a) 확장 상태가 1개라도 왔는가?
        if not watcher.ext_frames:
            print("- 확장 상태(1ACF01...) 프레임이 수집되지 않았습니다.")
            print("  → 통신 모듈이 간략 ACK만 회신하는 펌웨어/설정이거나, 하트비트/상태 응답 설정(0xC5, 0xF5)이 비표준일 수 있습니다. "
                  "필요 시 하트비트(0xF5) 간격을 짧게 설정 후 재시도 권장. :contentReference[oaicite:7]{index=7}")
        else:
            # 최근 프레임 위주로 분석
            last = watcher.ext_frames[-1]
            v = last["bat_volt_v"]
            lock = last["lock"]
            faults = last["fault_list"]
            print(f"- 배터리 전압: {v:.2f}V, 배터리 잔량(추정): {last.get('bat_pct', 0)}%")
            if v < 10.0:
                print("  → 저전압 영역입니다(≈10.0V 미만). 모터 구동 실패 가능성이 높습니다. :contentReference[oaicite:8]{index=8}")

            print(f"- 현재 락 상태: {last['lock_state_desc']} (0x{lock:02X})")
            if faults:
                print(f"- Fault 비트: {', '.join(faults)}")
                print("  → 해당 센서/기구/모터 회로 점검 필요. 각도센서/모터시간초과/장애물/센서통신 등 비트 의미는 문서 표4 참조. :contentReference[oaicite:9]{index=9}")
            else:
                print("- Fault 비트: 없음(정상 보고)")

            # 움직임 감지 여부(여러 프레임을 훑어 0x10/0x20 등장 체크)
            seen_up = any(f["lock"] == 0x10 for f in watcher.ext_frames)
            seen_dn = any(f["lock"] == 0x20 or f["lock"] == 0x22 for f in watcher.ext_frames)
            if not seen_up and not seen_dn:
                print("- 진단: 올림/내림 명령에 대한 상태 변화(0x10/0x20)가 관찰되지 않았습니다.")
                print("  → 가능성: 모터 구동계 고장/커넥터 이탈, 각도센서 단선(Bit2), 모터 드라이버 손상, 상한각(C7) 설정 비정상 등. :contentReference[oaicite:10]{index=10}")
            else:
                print(f"- 상태 변화 관찰: 올라감={seen_up}, 내려감={seen_dn}")

        # (b) ACK는 왔는가?
        if watcher.acks:
            uniq = sorted(set(watcher.acks))
            print(f"- 명령 ACK 수신: {['0x%02X'%x for x in uniq]}")
            if 0x34 in uniq and 0x35 in uniq:
                print("  → 제어 명령은 정상 수신됨(무선 경로는 OK). 동작 불발은 기계/전원/센서 요인일 확률 ↑")

        print("- 추가 팁:")
        print("  1) 0x07(경광등)이 물리적으로 반응하면 전원/출력단 일부는 정상. 모터만 무반응이면 모터/드라이버/커넥터를 의심.")
        print("  2) 0xC7(상승최대각)을 합리값(예: 0x4F=79°)으로 재설정 후 재시도 권장. :contentReference[oaicite:11]{index=11}")
        print("  3) 0xF5로 하트비트를 20~30초로 낮춘 뒤 상태 스트림을 지속 관찰하면 고장 비트 변화를 더 확실히 볼 수 있음. :contentReference[oaicite:12]{index=12}")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
