# 배포 가이드 (Deployment Guide)

## 📦 macOS 앱 빌드

### 빠른 빌드

```bash
./build_app.sh
```

빌드된 앱은 `dist/RS485 Gate Control.app`에 생성됩니다.

### 수동 빌드

```bash
# PATH 설정
export PATH="/Users/bjs/Library/Python/3.9/bin:$PATH"

# PyInstaller로 빌드
pyinstaller --onefile \
    --windowed \
    --name "RS485 Gate Control" \
    --add-data "resources:resources" \
    rs485_gate_ui.py

# Ad-hoc 서명
codesign --force --deep --sign - "dist/RS485 Gate Control.app"
```

---

## 🔐 코드 서명 (Code Signing)

### 현재 상태: Ad-hoc 서명

- **적용 범위**: 로컬 Mac에서만 실행 가능
- **제한사항**: 다른 Mac에서 실행 시 보안 경고 발생
- **용도**: 개발 및 내부 테스트용

### 정식 배포를 위한 서명 (권장)

#### 1. Apple Developer Program 가입

- URL: https://developer.apple.com/programs/
- 비용: 연간 $99 USD
- 필요한 경우: 앱을 다른 Mac에 배포할 때

#### 2. Developer ID 인증서 발급

1. Apple Developer 계정에서 "Certificates" 섹션으로 이동
2. "Developer ID Application" 인증서 생성
3. 이름: **Byeon Jae-Seong**
4. 인증서를 다운로드하고 키체인에 설치

#### 3. 정식 서명 적용

```bash
# 인증서 확인
security find-identity -v -p codesigning

# 앱 서명 (인증서 이름 사용)
codesign --force --deep --sign "Developer ID Application: Byeon Jae-Seong" \
    --options runtime \
    "dist/RS485 Gate Control.app"

# 서명 확인
codesign -dv "dist/RS485 Gate Control.app"
spctl -a -vv "dist/RS485 Gate Control.app"
```

#### 4. 공증 (Notarization) - 선택사항

공증은 Apple이 악성 코드 검사를 수행하여 앱의 안전성을 보증하는 과정입니다.

```bash
# 앱을 zip으로 압축
ditto -c -k --keepParent "dist/RS485 Gate Control.app" "RS485_Gate_Control.zip"

# Apple에 제출 (App-specific password 필요)
xcrun notarytool submit "RS485_Gate_Control.zip" \
    --apple-id "your@email.com" \
    --password "app-specific-password" \
    --team-id "TEAM_ID" \
    --wait

# 공증 스테이플링
xcrun stapler staple "dist/RS485 Gate Control.app"

# 공증 확인
xcrun stapler validate "dist/RS485 Gate Control.app"
```

---

## 🎯 배포 옵션

### Option 1: .app 번들 직접 배포

**장점**: 간단
**단점**: Gatekeeper 경고 발생 (정식 서명 없을 경우)

```bash
# 압축
ditto -c -k --keepParent "dist/RS485 Gate Control.app" "RS485_Gate_Control.zip"

# 배포
# zip 파일을 사용자에게 전달
```

**사용자 설치 방법**:
1. zip 파일 압축 해제
2. `RS485 Gate Control.app`을 Applications 폴더로 이동
3. 최초 실행 시 우클릭 → "열기" (정식 서명이 없는 경우)

### Option 2: DMG 이미지 생성 (권장)

```bash
# create-dmg 도구 설치
brew install create-dmg

# DMG 생성
create-dmg \
    --volname "RS485 Gate Control" \
    --window-pos 200 120 \
    --window-size 600 400 \
    --icon-size 100 \
    --icon "RS485 Gate Control.app" 175 120 \
    --hide-extension "RS485 Gate Control.app" \
    --app-drop-link 425 120 \
    "RS485_Gate_Control.dmg" \
    "dist/RS485 Gate Control.app"
```

**사용자 설치 방법**:
1. DMG 파일 더블클릭
2. 앱 아이콘을 Applications 폴더로 드래그
3. DMG 언마운트

### Option 3: 웹에서 다운로드

GitLab Releases 기능을 사용하여 배포:

```bash
# Git에 태그 추가
git tag -a v1.0.0 -m "First release"
git push origin v1.0.0

# GitLab에서 Release 생성 후 DMG 또는 ZIP 첨부
```

---

## 🛠️ 빌드 최적화

### 앱 크기 줄이기

현재 앱 크기: ~23MB

더 작게 만들려면:

```bash
# onedir 모드 사용 (onefile 대신)
pyinstaller --onedir \
    --windowed \
    --name "RS485 Gate Control" \
    --add-data "resources:resources" \
    rs485_gate_ui.py
```

### 아이콘 추가

1. 512x512 PNG 이미지 준비
2. icns 파일 생성:

```bash
mkdir icon.iconset
sips -z 16 16     icon.png --out icon.iconset/icon_16x16.png
sips -z 32 32     icon.png --out icon.iconset/icon_16x16@2x.png
sips -z 32 32     icon.png --out icon.iconset/icon_32x32.png
sips -z 64 64     icon.png --out icon.iconset/icon_32x32@2x.png
sips -z 128 128   icon.png --out icon.iconset/icon_128x128.png
sips -z 256 256   icon.png --out icon.iconset/icon_128x128@2x.png
sips -z 256 256   icon.png --out icon.iconset/icon_256x256.png
sips -z 512 512   icon.png --out icon.iconset/icon_256x256@2x.png
sips -z 512 512   icon.png --out icon.iconset/icon_512x512.png
iconutil -c icns icon.iconset
```

3. 빌드 시 아이콘 지정:

```bash
pyinstaller --icon=icon.icns ...
```

---

## 📝 체크리스트

### 개발 테스트용

- [x] PyInstaller 설치
- [x] 기본 빌드 스크립트 작성
- [x] Ad-hoc 서명 적용
- [ ] 로컬에서 앱 실행 테스트

### 공식 배포용

- [ ] Apple Developer Program 가입
- [ ] Developer ID Application 인증서 발급 (Byeon Jae-Seong)
- [ ] 정식 서명 적용
- [ ] 공증 (notarization) 완료
- [ ] DMG 생성
- [ ] 다른 Mac에서 설치 테스트
- [ ] GitLab Release 생성

---

## 🐛 문제 해결

### "앱이 손상되어 열 수 없습니다" 에러

```bash
# Quarantine 속성 제거
xattr -cr "dist/RS485 Gate Control.app"
```

### 권한 문제

```bash
# 실행 권한 부여
chmod -R 755 "dist/RS485 Gate Control.app"
```

### 서명 확인

```bash
# 현재 서명 상태 확인
codesign -dv "dist/RS485 Gate Control.app"

# Gatekeeper 평가
spctl -a -vv "dist/RS485 Gate Control.app"
```

---

## 📚 추가 리소스

- [Apple Developer Documentation - Code Signing](https://developer.apple.com/support/code-signing/)
- [PyInstaller Documentation](https://pyinstaller.org/)
- [Notarization Guide](https://developer.apple.com/documentation/security/notarizing_macos_software_before_distribution)


