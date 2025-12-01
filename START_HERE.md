# 🚀 여기서 시작하세요!

**RS485 주차 차단기 웹 API 서버**

---

## 📚 문서 가이드

프로젝트에 여러 문서가 있습니다. 상황에 맞는 문서를 선택하세요:

### 🏃 지금 바로 시작하고 싶다면

➡️ **[QUICK_START.md](QUICK_START.md)** - 5분 빠른 시작

```bash
# 한 줄 요약
cd parking_lock_webserver && python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt && python run.py
```

---

### 📖 차근차근 설치하고 싶다면

➡️ **[INSTALL.md](INSTALL.md)** - 상세 설치 가이드

- macOS/Linux/Windows 각각의 설치 방법
- 가상환경 생성 및 활성화
- 문제 해결 방법
- 자동 시작 설정

---

### 📘 프로젝트 전체를 이해하고 싶다면

➡️ **[README.md](README.md)** - 전체 문서

- 프로젝트 개요
- API 엔드포인트 목록
- 설정 방법
- 예제 코드
- 트러블슈팅

---

### 🔧 API 명세를 확인하고 싶다면

➡️ **[WEB_API_SPEC.md](../parking_lock_system/WEB_API_SPEC.md)** - API 상세 명세

- 모든 API 엔드포인트 설명
- Request/Response 스키마
- 에러 코드
- 구현 예제

---

### 📊 개발 현황을 확인하고 싶다면

➡️ **[API_IMPLEMENTATION_STATUS.md](../parking_lock_system/API_IMPLEMENTATION_STATUS.md)** - 구현 상태

- 완료된 API
- 개발 중인 API
- 개발 로드맵

---

## 🎯 추천 경로

### 처음 사용하는 경우

1. **QUICK_START.md** - 5분 빠른 시작
2. **Swagger UI** 접속 (http://localhost:8000/docs)
3. API 테스트해보기
4. **README.md** - 더 자세히 알아보기

### 개발자인 경우

1. **INSTALL.md** - 개발 환경 설정
2. **WEB_API_SPEC.md** - API 명세 확인
3. **API_IMPLEMENTATION_STATUS.md** - 구현 상태 파악
4. 코드 분석 시작

---

## 🆘 문제가 생겼나요?

### 설치 중 오류

➡️ **[INSTALL.md - 트러블슈팅](INSTALL.md#🔧-트러블슈팅)** 섹션

### 실행 중 오류

➡️ **[README.md - 트러블슈팅](README.md#🔧-트러블슈팅)** 섹션

### API 사용법

➡️ **Swagger UI** (http://localhost:8000/docs) - 대화형 문서

---

## ⚡ 가장 빠른 시작

```bash
# 1. 가상환경 생성
python3 -m venv venv

# 2. 활성화
source venv/bin/activate  # macOS/Linux
# venv\Scripts\activate   # Windows

# 3. 설치
pip install -r requirements.txt

# 4. 실행
python run.py

# 5. 브라우저에서 http://localhost:8000/docs 접속!
```

---

## 📁 프로젝트 구조

```
parking_lock_webserver/
├── 📄 START_HERE.md          ⭐ 지금 보고 있는 파일
├── 📄 QUICK_START.md         🏃 5분 빠른 시작
├── 📄 INSTALL.md             📦 상세 설치 가이드
├── 📄 README.md              📚 전체 문서
├── 📄 requirements.txt       📋 필요한 패키지
├── 📄 run.py                 ▶️  서버 실행 스크립트
├── 📁 app/                   💻 애플리케이션 코드
│   ├── main.py               🎯 FastAPI 메인
│   ├── api/v1/               🔌 API 엔드포인트
│   ├── core/                 ⚙️  설정 및 보안
│   └── models/               📊 데이터 모델
└── 📁 venv/                  🐍 가상환경 (자동 생성)
```

---

## ✨ 주요 기능

- ✅ **60대 장치 동시 제어** - 다중 장치 관리
- ✅ **실시간 상태 모니터링** - 배터리, 신호, 차량 감지
- ✅ **Swagger UI** - 대화형 API 문서
- ✅ **IP 화이트리스트** - 보안
- ✅ **자동 갱신** - 3초 주기 상태 조회

---

**질문이나 문제가 있으신가요?**

1. 📖 문서를 먼저 확인하세요
2. 🔍 Swagger UI에서 API를 테스트하세요
3. 💡 예제 코드를 참고하세요

**행운을 빕니다!** 🎉

