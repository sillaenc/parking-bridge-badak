## 운영/실행 메모

- 마이그레이션: `psql "$DATABASE_URL" -f migrations/001_init.sql` 또는 `migrate -path migrations -database "$DATABASE_URL" up`.
- 서버 실행: `go mod tidy && go run cmd/server/main.go` (pprof 6060, metrics 9090은 내부망만 노출).
- Swagger: `http://localhost:8080/swagger/index.html` (내부망/인증 보호).
- 백업(예시, 엔트리포인트/크론 대체 가능):
  - DB: `pg_dump "$DATABASE_URL" | gzip > /backup/$(date +%F)/db.sql.gz`
  - 이미지: `rsync -a /data/uploads/ /backup/$(date +%F)/uploads/`
  - 보존 6개월, 용량 초과 시 가장 오래된 `/backup/YYYY-MM-DD` 삭제.
- Docker Compose 시 `/data/uploads`, `/backup`를 호스트 볼륨으로 마운트하고, 앱/DB/백업 컨테이너가 타임존 KST에 맞게 설정되었는지 확인.
