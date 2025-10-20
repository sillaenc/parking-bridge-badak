#!/bin/bash
# RS485 Gate Control 앱 빌드 스크립트

# 색상 정의
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${GREEN}=== RS485 Gate Control 빌드 시작 ===${NC}"

# PATH 설정
export PATH="/Users/bjs/Library/Python/3.9/bin:$PATH"

# 이전 빌드 정리
if [ -d "build" ]; then
    echo -e "${YELLOW}이전 빌드 폴더 삭제 중...${NC}"
    rm -rf build
fi

if [ -d "dist" ]; then
    echo -e "${YELLOW}이전 dist 폴더 삭제 중...${NC}"
    rm -rf dist
fi

if [ -f "RS485 Gate Control.spec" ]; then
    echo -e "${YELLOW}이전 spec 파일 삭제 중...${NC}"
    rm "RS485 Gate Control.spec"
fi

# PyInstaller 실행
echo -e "${GREEN}PyInstaller로 패키징 중...${NC}"
pyinstaller --onefile \
    --windowed \
    --name "RS485 Gate Control" \
    --add-data "resources:resources" \
    rs485_gate_ui.py

if [ $? -ne 0 ]; then
    echo -e "${RED}빌드 실패!${NC}"
    exit 1
fi

# 코드 서명
echo -e "${GREEN}앱에 서명 중...${NC}"
codesign --force --deep --sign - "dist/RS485 Gate Control.app"

if [ $? -ne 0 ]; then
    echo -e "${RED}서명 실패!${NC}"
    exit 1
fi

# 서명 확인
echo -e "${GREEN}서명 확인 중...${NC}"
codesign -dv "dist/RS485 Gate Control.app"

echo ""
echo -e "${GREEN}=== 빌드 완료! ===${NC}"
echo -e "앱 위치: ${YELLOW}dist/RS485 Gate Control.app${NC}"
echo ""
echo -e "${YELLOW}주의사항:${NC}"
echo "1. 현재는 ad-hoc 서명이 적용되어 있습니다 (로컬에서만 실행 가능)"
echo "2. 배포하려면 Apple Developer Program 가입 후 정식 인증서 필요:"
echo "   Developer ID Application: Byeon Jae-Seong"
echo "3. 정식 서명 후 공증(notarization)을 진행하면 다른 Mac에서도 실행 가능합니다"
echo ""
echo -e "${GREEN}앱 실행:${NC}"
echo "open 'dist/RS485 Gate Control.app'"


