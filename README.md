# BLE 주차잠금장치 Flutter 앱

## 개요
- `ex/ble_gate_console.py` 프로토콜을 Flutter로 이식한 모바일 앱 스켈레톤입니다.
- Android/iOS 지원, `flutter_blue_plus` + `permission_handler` + `shared_preferences` 사용.
- 기능: 스캔/자동 연결(기억하기), 자동 내리기 트리거, 올리기/내리기 버튼, 설정 시트 저장, 링크 헬스 감시.

## 실행
```bash
cd ble_parking_lock_app
flutter pub get
flutter run   # Android 먼저, iOS도 가능
```

## 주요 파일
- `lib/core/protocol.dart` : 주소 정규화, 페이로드/상태 디코더, UUID 정의.
- `lib/core/ble_manager.dart` : 스캔/연결/Notify 처리, 자동 내리기/기억하기/설정 저장 + 링크 헬스/재연결 로직.
- `lib/core/storage.dart` : SharedPreferences 래퍼.
- `lib/main.dart` : 간단한 UI(스캔 리스트, 연결 대기 스피너, 올리기/내리기, 설정 시트).

## UI 흐름
- 앱 실행 → 권한 요청 → 저장된 장치가 있으면 자동 스캔/연결 시도. 없으면 스캔 결과 리스트 표시.
- 상단 카드: 연결 상태/최근 상태 프레임 + 마지막 수신 시각 표시.
- “기억하기” 체크 후 연결하면 MAC/이름/주소/Write UUID 등이 저장되어 다음 실행 시 자동 연결.
- “자동 연결 취소” 버튼: 저장된 정보 삭제 후 일반 스캔 모드.
- 연결 성공 시 자동 내리기 ON이면 `0235`를 유지 전송(기본 2s @ 5Hz). “올리기”를 누르면 자동 내리기는 다음 연결까지 비활성화되며 `0234` 유지 전송.
- 설정(톱니바퀴): 자동 내리기/확장 인코딩 토글, 조회 주기 설정, 주소/hold 파라미터(접기/펼치기) 저장.

## 권한/OS 설정
- Android: `BLUETOOTH*` 권한 선언 완료. 위치 권한 제외.
- iOS: `NSBluetoothAlwaysUsageDescription` 등 안내 문구 추가.

## 남은 작업 아이디어
- 실제 장치로 스모크 테스트 및 Notify 로그 보강(콘솔 수준).
- iOS 백그라운드 제약 정리, Android 백그라운드 스캔 옵션 검토.
- 에러/재시도 정책 다듬기(연결 실패 후 UI 노출, 토스트), RSSI 기반 연결 제한/알림 정교화.
