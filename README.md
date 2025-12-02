# RS485 주차 차단기 웹서버 API

**FastAPI 기반 웹 API 서버**

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-green.svg)](https://fastapi.tiangolo.com/)
[![License](https://img.shields.io/badge/license-Internal-red.svg)]()

60대 규모의 RS485 주차 차단기를 웹 API로 원격 제어하고 모니터링하는 서버입니다.

> ⚠️ **중요**: macOS에서는 반드시 **가상환경(venv)**을 사용하세요!  
> 자세한 내용은 [INSTALL.md](INSTALL.md) 또는 [QUICK_START.md](QUICK_START.md)를 참조하세요.

---

## 🚀 빠른 시작

### 1. 가상환경 생성 및 활성화

**⚠️ 중요**: macOS에서는 시스템 Python 보호로 인해 반드시 가상환경을 사용해야 합니다.

```bash
# 프로젝트 디렉토리로 이동
cd parking_lock_webserver

# 가상환경 생성
python3 -m venv venv

# 가상환경 활성화 (macOS/Linux)
source venv/bin/activate

# 가상환경 활성화 (Windows)
# venv\Scripts\activate
```

가상환경이 활성화되면 프롬프트 앞에 `(venv)`가 표시됩니다:

```
(venv) your-machine:parking_lock_webserver your-username$
```

### 2. 의존성 설치

가상환경이 활성화된 상태에서:

```bash
# SSL 인증서 오류 발생 시
pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt

# 또는 일반적인 경우
pip install -r requirements.txt
```

**설치되는 패키지:**
- `fastapi` - 웹 API 프레임워크
- `uvicorn` - ASGI 서버
- `pydantic` - 데이터 검증
- `pyserial` - RS485 통신
- `sqlalchemy` - 데이터베이스 (선택)
- `redis` - 캐싱 (선택)

### 3. 서버 실행

가상환경이 활성화된 상태에서:

```bash
# 방법 1: 간단하게 (권장)
python run.py

# 방법 2: uvicorn 직접 실행
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 방법 3: 다른 포트 사용
python -m uvicorn app.main:app --reload --port 8001
```

서버가 시작되면 다음과 같이 표시됩니다:

```
============================================================
🚀 RS485 주차 차단기 제어 API v1.0.0
============================================================
📚 Swagger UI: http://localhost:8000/docs
📖 ReDoc: http://localhost:8000/redoc
🔒 IP Whitelist: 127.0.0.1, 192.168.1.100, 192.168.1.200
🔌 Serial Port: /dev/ttyUSB0 @ 9600bps
============================================================
```

### 4. Swagger UI 접속

브라우저에서 다음 주소로 접속:

- **✨ Swagger UI** (대화형 API 문서): http://localhost:8000/docs
- **📖 ReDoc** (읽기 전용 문서): http://localhost:8000/redoc
- **📄 OpenAPI JSON**: http://localhost:8000/openapi.json

### 5. 가상환경 종료

작업이 끝나면:

```bash
deactivate
```

## 📂 주요 설정 파일

- `port.json` : RS485 포트/보드레이트/TERM 설정  
  ```json
  { "port": "/dev/ttyUSB0", "baud": 9600, "term": "\r\n" }
  ```
- `device.json` : 등록된 장치 목록(서버가 읽고 주기적으로 갱신 저장)
- `.env` : 폴링 주기(ms) `TIMECOUNT=2000` 등 설정

## 🔒 보안

**IP 화이트리스트 설정** (`app/core/config.py`):

```python
ALLOWED_IPS = [
    "127.0.0.1",
    "192.168.1.100",
    "192.168.1.200",
]
```

## 🛠️ 설정

### 시리얼 포트 설정

`app/core/config.py` 파일을 수정하세요:

```python
# RS485 시리얼 포트 설정
SERIAL_PORT: str = "/dev/ttyUSB0"  # macOS: /dev/cu.usbserial-*, Windows: COM3
SERIAL_BAUDRATE: int = 9600         # 통신 속도
AUTO_REFRESH_INTERVAL: int = 3      # 자동 갱신 주기 (초)
```

### IP 화이트리스트 설정

보안을 위해 허용할 IP 주소를 설정하세요:

```python
ALLOWED_IPS: List[str] = [
    "127.0.0.1",          # 로컬호스트
    "192.168.1.100",      # 관리자 PC
    "192.168.1.200",      # 대시보드 서버
]
```

**⚠️ 중요**: 이 API는 인증이 없으므로 IP 화이트리스트로 접근을 제한합니다!

## 🔄 RS485 동작 구조 (현재 구현)
- 포트 상시 오픈 워커 + asyncio 큐로 모든 명령/조회 직렬 처리 → 대량 호출 시 포트 충돌 최소화
- 폴링: `.env`의 `TIMECOUNT`(ms) 주기로 `device.json`에 등록된 장치 상태 조회 → `parse_status_v2` 결과를 `DeviceStatus`로 매핑해 저장
- 명령 API: parking_lock_system 프로토콜을 그대로 사용
  - 올림/내림(강제/센서), 초기화(0233), 경보(0207/0208), 경보 취소(0209)
  - 설정: 상승각(C7), 중간각(C8), 반동각(F8), 하트비트(F5), 흔들림(F9), 피드백(C5), 태양광(C6)
  - 재부팅(0312)

## 📚 API 엔드포인트

### 장치 관리

- `GET /api/v1/devices` - 전체 장치 목록
- `GET /api/v1/devices/{device_id}` - 특정 장치 조회
- `POST /api/v1/devices` - 장치 등록
- `PATCH /api/v1/devices/{device_id}` - 장치 수정
- `DELETE /api/v1/devices/{device_id}` - 장치 삭제

### 상태 조회

- `GET /api/v1/status` - 전체 장치 상태
- `GET /api/v1/status/{device_id}` - 특정 장치 상태

### 제어/설정/재부팅

- `POST /api/v1/commands/query` - 상태 조회
- `POST /api/v1/commands/raise` - 올리기
- `POST /api/v1/commands/lower` - 내리기
- `POST /api/v1/commands/reset` - 초기화(모드3)
- `POST /api/v1/commands/alarm` - 경보(짧게/길게)
- `POST /api/v1/commands/alarm/cancel` - 경보 취소
- `POST /api/v1/commands/angle/up` - 상승각(C7)
- `POST /api/v1/commands/angle/mid` - 중간각(C8)
- `POST /api/v1/commands/bounce` - 반동각(F8)
- `POST /api/v1/commands/heartbeat` - 하트비트(F5, 10초 단위)
- `POST /api/v1/commands/shake` - 흔들림 감도(F9)
- `POST /api/v1/commands/feedback` - 피드백(C5)
- `POST /api/v1/commands/solar` - 태양광 검사(C6)
- `POST /api/v1/commands/reboot` - 재부팅(0312)

### 시스템

- `GET /api/v1/system/health` - 헬스체크
- `GET /api/v1/system/serial-config` - 시리얼 설정

## 📖 예제

### Python

```python
import requests

BASE_URL = "http://localhost:8000/api/v1"

# 전체 장치 조회
response = requests.get(f"{BASE_URL}/devices")
devices = response.json()

# 올리기 명령
response = requests.post(
    f"{BASE_URL}/commands/raise",
    json={"device_ids": ["0033ED4A"], "mode": "force"}
)
```

### cURL

```bash
# 전체 상태 조회
curl http://localhost:8000/api/v1/status

# 올리기 명령
curl -X POST http://localhost:8000/api/v1/commands/raise \
  -H "Content-Type: application/json" \
  -d '{"device_ids": ["0033ED4A"], "mode": "force"}'
```

## 📁 프로젝트 구조

```
parking_lock_webserver/
├── app/
│   ├── main.py              # FastAPI 앱
│   ├── api/
│   │   └── v1/
│   │       ├── devices.py   # 장치 관리 API
│   │       ├── status.py    # 상태 조회 API
│   │       ├── commands.py  # 제어 명령 API
│   │       └── system.py    # 시스템 API
│   ├── core/
│   │   ├── config.py        # 설정
│   │   ├── security.py      # IP 화이트리스트
│   │   └── serial_worker.py # RS485 통신
│   ├── models/
│   │   └── schemas.py       # Pydantic 스키마
│   └── utils/
│       └── device_manager.py
├── requirements.txt
├── run.py
└── README.md
```

## 🔧 트러블슈팅

### 1. "externally-managed-environment" 오류

**문제**: macOS에서 `pip install` 시 오류 발생

**해결**:
```bash
# 가상환경을 사용하세요
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. SSL 인증서 오류 (OSStatus -26276)

**문제**: SSL 인증서 검증 실패

**해결**:
```bash
pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt
```

### 3. 포트가 이미 사용 중

**문제**: `Address already in use` 오류

**해결**:
```bash
# 다른 포트로 실행
python -m uvicorn app.main:app --port 8001

# 또는 실행 중인 프로세스 종료
lsof -ti:8000 | xargs kill -9
```

### 4. 시리얼 포트 권한 오류

**문제**: `/dev/ttyUSB0` 접근 권한 없음

**해결**:
```bash
# macOS/Linux
sudo chmod 666 /dev/ttyUSB0

# 또는 사용자를 dialout 그룹에 추가
sudo usermod -a -G dialout $USER
# 로그아웃 후 다시 로그인
```

### 5. IP 차단 (403 Forbidden)

**문제**: `Access denied for IP: x.x.x.x`

**해결**:
```python
# app/core/config.py 파일에서 IP 추가
ALLOWED_IPS: List[str] = [
    "127.0.0.1",
    "YOUR_IP_HERE",  # ← 여기에 IP 추가
]
```

### 6. 가상환경 활성화 안됨

**확인 방법**:
```bash
# 프롬프트에 (venv)가 있는지 확인
(venv) your-machine:parking_lock_webserver$

# 없으면 다시 활성화
source venv/bin/activate
```

---

**개발**: Internal Team  
**버전**: 1.0.0
