# ⚡ 빠른 시작 가이드

**5분 안에 서버 실행하기!**

---

## 🎯 한 줄 요약

```bash
cd parking_lock_webserver && python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt && python run.py
```

**그러나** 단계별로 따라하는 것을 권장합니다! 👇

---

## 📝 Step-by-Step (macOS/Linux)

### 1️⃣ 프로젝트로 이동

```bash
cd parking_lock_webserver
```

### 2️⃣ 가상환경 생성

```bash
python3 -m venv venv
```

⏱️ 약 10초 소요

### 3️⃣ 가상환경 활성화

```bash
source venv/bin/activate
```

✅ 프롬프트에 `(venv)` 표시 확인!

### 4️⃣ 패키지 설치

```bash
# SSL 오류 발생 시
pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt

# 일반적인 경우
pip install -r requirements.txt
```

⏱️ 약 1-2분 소요

### 5️⃣ 서버 실행

```bash
python run.py
```

### 6️⃣ 브라우저 열기

http://localhost:8000/docs

---

## 🪟 Windows 사용자

### 1-2단계: 동일

### 3단계: 가상환경 활성화

```cmd
venv\Scripts\activate
```

### 4-6단계: 동일

---

## 🎨 성공 화면

서버가 시작되면 이렇게 표시됩니다:

```
============================================================
🚀 RS485 주차 차단기 제어 API v1.0.0
============================================================
📚 Swagger UI: http://localhost:8000/docs
📖 ReDoc: http://localhost:8000/redoc
🔒 IP Whitelist: 127.0.0.1, 192.168.1.100, 192.168.1.200
🔌 Serial Port: /dev/ttyUSB0 @ 9600bps
============================================================
INFO:     Started server process [12345]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000
```

---

## 🧪 첫 번째 API 테스트

### Swagger UI에서 (권장)

1. http://localhost:8000/docs 접속
2. `POST /api/v1/devices` 펼치기
3. **Try it out** 클릭
4. Request body:

```json
{
  "addr8": "0033ED4A",
  "alias": "테스트 장치",
  "group": "A구역",
  "enabled": true
}
```

5. **Execute** 클릭
6. 응답 확인 ✅

### cURL로

```bash
curl -X POST http://localhost:8000/api/v1/devices \
  -H "Content-Type: application/json" \
  -d '{
    "addr8": "0033ED4A",
    "alias": "테스트 장치",
    "group": "A구역",
    "enabled": true
  }'
```

---

## ❌ 문제 발생 시

### 포트 충돌

```bash
# 8001번 포트로 실행
python -m uvicorn app.main:app --port 8001
```

### 가상환경 활성화 안됨

```bash
# 다시 활성화
source venv/bin/activate  # macOS/Linux
venv\Scripts\activate     # Windows
```

### SSL 오류

```bash
# --trusted-host 옵션 추가
pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt
```

---

## 🔧 다음 단계

- ✅ **README.md** - 전체 문서
- ✅ **INSTALL.md** - 상세 설치 가이드
- ✅ **WEB_API_SPEC.md** - API 명세

---

## 🛑 종료 방법

### 서버 중지

```
Ctrl + C
```

### 가상환경 비활성화

```bash
deactivate
```

---

**완료! 이제 API를 사용할 준비가 되었습니다!** 🎉

