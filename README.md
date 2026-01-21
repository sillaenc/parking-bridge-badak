주차 인입 서버 (Go)
====================

개요
----
- 라즈베리파이 등 클라이언트가 주차 이벤트/이미지를 API로 전송하는 중앙 서버입니다.
- Postgres에 메타데이터와 요금 규칙을 저장하고, 이미지는 로컬 디스크에 스트리밍 저장합니다.
- Swagger UI를 통해 API 문서를 확인하고 테스트할 수 있습니다.

필수 요구사항
-------------
- Go 1.22+
- PostgreSQL 15+
- (선택) Docker/Docker Compose (DB/앱을 컨테이너로 테스트 시)

환경변수 예시(.env)
------------------
```
APP_ENV=dev
HTTP_ADDR=:8080

DATABASE_URL=postgres://silla:silla01177@localhost:5432/silla?sslmode=disable
DB_MAX_OPEN_CONNS=20
DB_MAX_IDLE_CONNS=10

UPLOAD_BASE_DIR=/data/uploads
UPLOAD_TMP_DIR=/data/uploads/tmp
MAX_UPLOAD_BYTES=1500000          # 1.5MB
MAX_UPLOAD_CONCURRENCY=20

REQUEST_TIMEOUT_MS=15000
READ_TIMEOUT_MS=15000
WRITE_TIMEOUT_MS=15000
IDLE_TIMEOUT_MS=60000
HOLD_FOR_UPLOAD_MS=5000           # 업로드 대기 최대 5초
MAX_UPLOAD_RETRIES=10
TZ=Asia/Seoul
```

로컬 실행(mac/Linux)
-------------------
1) 의존성 설치: `go mod tidy`
2) Postgres 준비: 로컬 또는 컨테이너로 기동 후 DB_URL 설정 (예: `export DATABASE_URL=postgres://silla:silla01177@localhost:5432/silla?sslmode=disable`)
3) 마이그레이션 적용: `psql "$DATABASE_URL" -f migrations/001_init.sql`
4) 서버 실행: `go run cmd/server/main.go`
5) Swagger: `http://localhost:8080/swagger/index.html`

DB 재생성(로컬 예시)
-------------------
```
psql "postgres://silla:silla01177@localhost:5432/postgres?sslmode=disable" -c "DROP DATABASE IF EXISTS silla;"
psql "postgres://silla:silla01177@localhost:5432/postgres?sslmode=disable" -c "CREATE DATABASE silla;"
psql "postgres://silla:silla01177@localhost:5432/silla?sslmode=disable" -f migrations/001_init.sql
```

Docker로 빠른 테스트
-------------------
- Postgres 컨테이너:
  ```
  docker run -d --name pg -e POSTGRES_PASSWORD=pass -p 5432:5432 postgres:15
  ```
- 서버 컨테이너를 만들 경우(예시):
  ```
  docker build -t parking-ingest .
  docker run --rm -p 8080:8080 \
    -v /tmp/uploads:/data/uploads \
    -v /tmp/backup:/backup \
    -e DATABASE_URL=postgres://postgres:pass@host.docker.internal:5432/postgres?sslmode=disable \
  -e TZ=Asia/Seoul \
  parking-ingest
  ```
- `/data/uploads`, `/backup`는 호스트 볼륨으로 마운트해 두면 이미지/백업을 보존할 수 있습니다.

Docker 빌드/운영 가이드 (상세)
-----------------------------
### 멀티스테이지 Dockerfile 예시
```dockerfile
FROM golang:1.22 as builder
WORKDIR /app
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -o server ./cmd/server

FROM gcr.io/distroless/base-debian12
WORKDIR /app
COPY --from=builder /app/server /app/server
ENV TZ=Asia/Seoul
EXPOSE 8080
ENTRYPOINT ["/app/server"]
```
- builder 스테이지에서만 Go를 사용하고, 최종 이미지는 distroless로 작게 유지합니다(Alpine도 가능).

### docker-compose 예시
```yaml
services:
  db:
    image: postgres:15
    environment:
      POSTGRES_PASSWORD: pass
      POSTGRES_DB: app
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data
  app:
    build: .
    depends_on:
      - db
    environment:
      DATABASE_URL: postgres://postgres:pass@db:5432/app?sslmode=disable
      UPLOAD_BASE_DIR: /data/uploads
      UPLOAD_TMP_DIR: /data/uploads/tmp
      TZ: Asia/Seoul
    ports:
      - "8080:8080"
    volumes:
      - uploads:/data/uploads
      - backup:/backup
    # pprof/metrics 노출 시 내부망/로컬에만 바인딩하거나 방화벽으로 제한
volumes:
  pgdata:
  uploads:
  backup:
```
- `docker-compose up -d --build` 후 `http://localhost:8080/swagger/index.html`에서 테스트.
- 업로드/백업 볼륨은 호스트 바인드 마운트로 교체하면 실데이터를 보존할 수 있습니다.

터미널에서 그대로 복붙해 보는 빠른 예제
-----------------------------------
1) Postgres만 컨테이너로 띄우기:
```
docker run -d --name pg \
  -e POSTGRES_PASSWORD=pass \
  -e POSTGRES_DB=app \
  -p 5432:5432 \
  postgres:15
```
2) 앱 빌드/실행(볼륨은 /tmp 사용 예시):
```
docker build -t parking-ingest .
docker run --rm -p 8080:8080 \
  -v /tmp/uploads:/data/uploads \
  -v /tmp/backup:/backup \
  -e DATABASE_URL=postgres://postgres:pass@host.docker.internal:5432/app?sslmode=disable \
  -e TZ=Asia/Seoul \
  parking-ingest
```
3) 마이그레이션 적용(호스트에서):
```
psql "postgres://postgres:pass@localhost:5432/app?sslmode=disable" -f migrations/001_init.sql
```
4) Swagger 접속: `http://localhost:8080/swagger/index.html`

Compose까지 한 번에:
```
cat > docker-compose.yml <<'EOF'
services:
  db:
    image: postgres:15
    environment:
      POSTGRES_PASSWORD: pass
      POSTGRES_DB: app
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data
  app:
    build: .
    depends_on:
      - db
    environment:
      DATABASE_URL: postgres://postgres:pass@db:5432/app?sslmode=disable
      UPLOAD_BASE_DIR: /data/uploads
      UPLOAD_TMP_DIR: /data/uploads/tmp
      TZ: Asia/Seoul
    ports:
      - "8080:8080"
    volumes:
      - uploads:/data/uploads
      - backup:/backup
volumes:
  pgdata:
  uploads:
  backup:
EOF

docker-compose up -d --build
docker-compose exec app sh -c 'psql "$DATABASE_URL" -f migrations/001_init.sql'
```

### DB 마이그레이션 (컨테이너 내부/외부)
- 앱 시작 전 실행:
  - 호스트에서: `psql "$DATABASE_URL" -f migrations/001_init.sql`
  - 또는 Postgres 컨테이너에서: `docker exec -i <pg-container> psql -U postgres -d app -f /migrations/001_init.sql`
  - 마이그레이션 파일을 컨테이너에 넣으려면 app 이미지 빌드시 `/migrations`를 COPY 하거나 별도 볼륨으로 마운트.

### 백업 자동화 아이디어
- 앱 컨테이너 entrypoint/sidecar에서 cron 대체 스크립트 실행:
  ```
  pg_dump "$DATABASE_URL" | gzip > /backup/$(date +%F)/db.sql.gz
  rsync -a /data/uploads/ /backup/$(date +%F)/uploads/
  # 용량 초과 시 오래된 /backup/YYYY-MM-DD 삭제
  ```
- `/backup`은 호스트/별도 디스크에 마운트해 IO 분리 및 보존.

주요 기능/제한
--------------
- 이미지 업로드: jpg/png/webp, 최대 1.5MB, MIME 스니핑 후 저장. sha 충돌 시 새 이름 생성.
- 경로: `/data/uploads/{device_id}/YYYY/MM/DD/aa/bb/<sha>.<ext>` (tmp→rename 원자화, 스트리밍 저장).
- 이벤트→이미지 매칭: `event_id` 기준, 업로드는 핸들러에서 최대 5초 대기 후 실패 응답으로 재시도 유도(최대 10회).
- 요금: 기기별 `pricing_rules` 테이블에 기본/분당/일일최대 금액 저장, 출차 시 계산.
- Swagger/OpenAPI: `/swagger/index.html`, `/swagger/openapi.yaml` (내부망/인증 보호 권장).

백업/운영 메모
-------------
- DB 백업: `pg_dump "$DATABASE_URL" | gzip > /backup/$(date +%F)/db.sql.gz`
- 이미지 백업: `rsync -a /data/uploads/ /backup/$(date +%F)/uploads/`
- 보관 6개월, 용량 초과 시 가장 오래된 `/backup/YYYY-MM-DD` 삭제. cron 또는 컨테이너 entrypoint에서 자동화.
- 로그: 터미널 + 일별 txt(제한 없음). 필요 시 logrotate 추가.

다음 작업/TODO
-------------
- API Key 인증/클라이언트 조회, DB INSERT 로직 구현
- 업로드 해상도 상한, MIME 스니핑 강화, events.status 상태값/알림 정책 확정
- 워커(job) 처리 로직 구현(이미지 검증/썸네일)
- Docker Compose 예시와 pprof/metrics 노출(내부망) 설정 추가
