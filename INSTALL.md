# 설치 가이드

## 📋 사전 요구사항

- **Python**: 3.9 이상
- **OS**: macOS, Linux, Windows
- **하드웨어**: USB-RS485 변환기 (선택)

---

## 🍎 macOS 설치

### Step 1: Python 확인

```bash
python3 --version
# Python 3.9 이상이어야 함
```

### Step 2: 프로젝트 클론

```bash
cd ~/Desktop/project/badak_chadan
cd parking_lock_webserver
```

### Step 3: 가상환경 생성

```bash
# 가상환경 생성
python3 -m venv venv

# 가상환경 활성화
source venv/bin/activate

# 활성화 확인 (프롬프트에 (venv) 표시되어야 함)
```

### Step 4: 패키지 설치

```bash
# SSL 인증서 오류가 발생하면
pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt

# 일반적인 경우
pip install -r requirements.txt
```

### Step 5: 설정 확인

```bash
# app/core/config.py 파일 열기
nano app/core/config.py

# 또는
open -a TextEdit app/core/config.py
```

다음 설정을 확인하세요:
- `SERIAL_PORT`: macOS는 `/dev/cu.usbserial-*` 형태
- `ALLOWED_IPS`: 접근 허용할 IP 추가

### Step 6: 서버 실행

```bash
# 가상환경이 활성화된 상태에서
python run.py
```

브라우저에서 http://localhost:8000/docs 접속!

---

## 🐧 Linux 설치

### Step 1: Python 설치

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install python3 python3-venv python3-pip

# Fedora/CentOS
sudo dnf install python3 python3-venv
```

### Step 2: 프로젝트 디렉토리로 이동

```bash
cd /path/to/parking_lock_webserver
```

### Step 3: 가상환경 생성 및 활성화

```bash
python3 -m venv venv
source venv/bin/activate
```

### Step 4: 패키지 설치

```bash
pip install -r requirements.txt
```

### Step 5: 시리얼 포트 권한 설정

```bash
# 사용자를 dialout 그룹에 추가
sudo usermod -a -G dialout $USER

# 로그아웃 후 다시 로그인
# 또는
newgrp dialout
```

### Step 6: 서버 실행

```bash
python run.py
```

---

## 🪟 Windows 설치

### Step 1: Python 설치

1. https://python.org 에서 Python 3.9+ 다운로드
2. 설치 시 "Add Python to PATH" 체크!

### Step 2: 명령 프롬프트 열기

```cmd
cd C:\path\to\parking_lock_webserver
```

### Step 3: 가상환경 생성

```cmd
python -m venv venv
```

### Step 4: 가상환경 활성화

```cmd
venv\Scripts\activate
```

프롬프트에 `(venv)`가 표시되어야 합니다.

### Step 5: 패키지 설치

```cmd
pip install -r requirements.txt
```

### Step 6: 설정 수정

`app/core/config.py` 파일을 메모장으로 열어서:
- `SERIAL_PORT`: Windows는 `COM3` 형태
- `ALLOWED_IPS`: 필요한 IP 추가

### Step 7: 서버 실행

```cmd
python run.py
```

브라우저에서 http://localhost:8000/docs 접속!

---

## 🔄 자동 시작 설정 (선택사항)

### macOS - LaunchAgent

1. 파일 생성: `~/Library/LaunchAgents/com.parkinglock.api.plist`

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.parkinglock.api</string>
    <key>ProgramArguments</key>
    <array>
        <string>/Users/YOUR_USERNAME/Desktop/project/badak_chadan/parking_lock_webserver/venv/bin/python</string>
        <string>/Users/YOUR_USERNAME/Desktop/project/badak_chadan/parking_lock_webserver/run.py</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>/tmp/parkinglock.log</string>
    <key>StandardErrorPath</key>
    <string>/tmp/parkinglock.error.log</string>
</dict>
</plist>
```

2. 실행:

```bash
launchctl load ~/Library/LaunchAgents/com.parkinglock.api.plist
```

### Linux - systemd

1. 파일 생성: `/etc/systemd/system/parkinglock.service`

```ini
[Unit]
Description=RS485 Parking Lock API
After=network.target

[Service]
Type=simple
User=YOUR_USERNAME
WorkingDirectory=/path/to/parking_lock_webserver
Environment="PATH=/path/to/parking_lock_webserver/venv/bin"
ExecStart=/path/to/parking_lock_webserver/venv/bin/python run.py
Restart=always

[Install]
WantedBy=multi-user.target
```

2. 실행:

```bash
sudo systemctl daemon-reload
sudo systemctl enable parkinglock
sudo systemctl start parkinglock
```

---

## ✅ 설치 확인

### 1. 서버 상태 확인

```bash
curl http://localhost:8000/health
# 응답: {"status":"ok"}
```

### 2. API 문서 확인

브라우저에서:
- http://localhost:8000/docs (Swagger UI)
- http://localhost:8000/redoc (ReDoc)

### 3. 장치 등록 테스트

Swagger UI에서:
1. `POST /api/v1/devices` 클릭
2. Try it out
3. 예제 데이터로 테스트

---

## 🆘 도움이 필요하신가요?

1. **README.md** - 기본 사용법
2. **WEB_API_SPEC.md** - API 명세
3. **API_IMPLEMENTATION_STATUS.md** - 구현 상태

---

**설치 완료!** 🎉

