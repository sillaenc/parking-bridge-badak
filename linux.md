Ubuntu 22.04 + Docker 배포 가이드
================================

전제
----
- 새 Ubuntu 22.04 서버, sudo 가능 계정.
- 프로젝트 코드는 Git으로 가져오거나 `scp`로 `/opt/badak_control` 아래에 둔다.
- 모든 시간대는 KST 기준으로 운영.

1) 기본 준비
------------
```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg lsb-release
sudo timedatectl set-timezone Asia/Seoul
```

2) Docker/Compose 설치
----------------------
```bash
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER
```
- 그룹 반영을 위해 재로그인 또는 `newgrp docker`.

3) 데이터/백업 디렉터리 준비
----------------------------
```bash
sudo mkdir -p /data/uploads/tmp /backup
sudo chown -R $USER:$USER /data /backup
```
- 운영 시 /data, /backup는 별도 디스크/마운트 권장.

4) 소스 코드 배치
-----------------
```bash
sudo mkdir -p /opt/badak_control
sudo chown -R $USER:$USER /opt/badak_control
cd /opt/badak_control
git clone <repo-url> .
# 또는 scp로 코드 복사
```

5) 환경변수 파일(.env 예시)
---------------------------
`/opt/badak_control/.env`:
```
APP_ENV=prod
HTTP_ADDR=:8080
DATABASE_URL=postgres://postgres:pass@db:5432/app?sslmode=disable
DB_MAX_OPEN_CONNS=50
DB_MAX_IDLE_CONNS=25
UPLOAD_BASE_DIR=/data/uploads
UPLOAD_TMP_DIR=/data/uploads/tmp
MAX_UPLOAD_BYTES=1500000
MAX_UPLOAD_CONCURRENCY=20
REQUEST_TIMEOUT_MS=15000
READ_TIMEOUT_MS=15000
WRITE_TIMEOUT_MS=15000
IDLE_TIMEOUT_MS=60000
HOLD_FOR_UPLOAD_MS=5000
MAX_UPLOAD_RETRIES=10
TZ=Asia/Seoul
```

6) Dockerfile (멀티스테이지 빌드)
---------------------------------
프로젝트 루트(`/opt/badak_control`)에 `Dockerfile`을 만듭니다. nano로 적어도 되고, 아래처럼 한 번에 생성할 수도 있습니다.
```bash
cat > Dockerfile <<'EOF'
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
EOF
```
- builder 스테이지에서만 Go를 사용하고, 최종 이미지는 distroless로 작게 유지합니다(Alpine도 가능).

7) docker-compose.yml
---------------------
프로젝트 루트(`/opt/badak_control`)에 `docker-compose.yml`을 만듭니다. nano로 작성하거나 아래 명령을 그대로 붙여넣기:
```bash
cat > docker-compose.yml <<'EOF'
services:
  db:
    image: postgres:15
    environment:
      POSTGRES_PASSWORD: pass
      POSTGRES_DB: app
    volumes:
      - pgdata:/var/lib/postgresql/data
    ports:
      - "5432:5432"   # 내부 전용이면 삭제 또는 127.0.0.1:5432:5432

  app:
    build: .
    depends_on:
      - db
    env_file:
      - .env
    environment:
      TZ: Asia/Seoul
    ports:
      - "8080:8080"   # 내부 전용이면 127.0.0.1:8080:8080
    volumes:
      - /data/uploads:/data/uploads
      - /backup:/backup

volumes:
  pgdata:
  uploads:
  backup:
EOF
```
- Linux에서는 `host.docker.internal` 대신 서비스명(`db`)을 DB 호스트로 사용.

8) 빌드 및 기동
----------------
```bash
cd /opt/badak_control
docker compose build
docker compose up -d
```

9) 마이그레이션 적용
--------------------
```bash
docker compose exec app sh -c 'psql "$DATABASE_URL" -f migrations/001_init.sql'
```

10) 동작 확인
-------------
- 헬스체크: `curl http://localhost:8080/healthz`
- Swagger: `http://localhost:8080/swagger/index.html`
- 로그 보기: `docker compose logs -f app`

11) 백업
--------
```bash
docker compose exec app sh -c 'pg_dump "$DATABASE_URL" | gzip > /backup/$(date +%F)/db.sql.gz'
docker compose exec app sh -c 'rsync -a /data/uploads/ /backup/$(date +%F)/uploads/'
# 용량 초과 시 오래된 /backup/YYYY-MM-DD 삭제 스크립트 구성
```
- 예시 스크립트(총 500GB 초과 시 가장 오래된 백업부터 삭제):
```bash
mkdir -p /opt/badak_control/scripts
cat > /opt/badak_control/scripts/cleanup_backup.sh <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
BACKUP_DIR="/backup"
LIMIT_BYTES=$((500 * 1024 * 1024 * 1024)) # 500GB

current=$(du -sb "$BACKUP_DIR" | awk '{print $1}')
if [ "$current" -le "$LIMIT_BYTES" ]; then
  echo "current ${current}B <= limit ${LIMIT_BYTES}B, nothing to do"
  exit 0
fi

echo "current ${current}B > limit ${LIMIT_BYTES}B, pruning oldest..."
find "$BACKUP_DIR" -maxdepth 1 -type d -name "20*" | sort | while read -r dir; do
  echo "removing $dir"
  rm -rf "$dir"
  current=$(du -sb "$BACKUP_DIR" | awk '{print $1}')
  if [ "$current" -le "$LIMIT_BYTES" ]; then
    echo "now ${current}B <= limit, stop pruning"
    exit 0
  fi
done
EOF
chmod +x /opt/badak_control/scripts/cleanup_backup.sh
```
- 주기 실행: 호스트 cron에 `0 3 * * * docker compose exec app /opt/badak_control/scripts/cleanup_backup.sh` 같은 작업을 추가하거나, 별도 sidecar 컨테이너에서 주기 실행.

12) 업데이트/코드 변경
---------------------
- 코드 수정 후:
```bash
cd /opt/badak_control
git pull        # 또는 수정 내용 반영
docker compose build
docker compose up -d
```
- 스키마 변경 시 `migrations` 추가 후 9) 마이그레이션 단계 반복.

추가 주의사항
-------------
- 방화벽: Postgres/pprof/metrics는 내부망/로컬로만 열어두고 필요 포트만 바인딩.
- ulimit: 필요한 경우 Compose `ulimits` 옵션으로 `nofile` 상향.
- 볼륨 권한: 컨테이너 내 앱이 /data, /backup에 쓸 수 있도록 chown 확인.
