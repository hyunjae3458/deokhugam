#!/usr/bin/env bash
# From repository root: bash loadtest/book-cursor/bench.sh old.jar new.jar output-directory
set -euo pipefail
base=$(realpath "$1")
final=$(realpath "$2")
output=$3
lab=loadtest/book-cursor
mkdir "$output"
if lsof -tiTCP:18762 -sTCP:LISTEN >/dev/null; then exit 1; fi
export POSTGRES_PASSWORD=$(openssl rand -hex 24)
container=$(docker run -d --rm --name dh-cursor-local -p 127.0.0.1:56382:5432 \
  --tmpfs /var/lib/postgresql/data:rw,size=2g -e POSTGRES_DB=book_bench \
  -e POSTGRES_PASSWORD postgres:17-alpine -c shared_preload_libraries=pg_stat_statements \
  -c shared_buffers=256MB -c max_parallel_workers_per_gather=0)
stop_app() {
  if [[ -n ${pid:-} ]]; then
    kill -TERM "$pid" 2>/dev/null || true
    wait "$pid" || true
    pid=
  fi
}
cleanup() {
  stop_app
  docker stop "$container" >/dev/null
}
trap cleanup EXIT
bench_sql() {
  docker exec -i "$container" psql -XqAt -U postgres -d book_bench -v ON_ERROR_STOP=1
}
for i in {1..40}; do
  if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres -d book_bench >/dev/null; then break; fi
  sleep 1
done
git show 08254bc:src/main/resources/schema.sql | bench_sql
bench_sql < "$lab/fixture.sql"
export SPRING_PROFILES_ACTIVE=loadtest STORAGE_TYPE=local SQL_INIT_MODE=never
export NAVER_CLIENT_ID=fixture NAVER_CLIENT_SECRET=fixture OCR_API_KEY=fixture
export SPRING_DATASOURCE_URL_LOADTEST=jdbc:postgresql://127.0.0.1:56382/book_bench
export SPRING_DATASOURCE_USERNAME_LOADTEST=postgres SPRING_DATASOURCE_PASSWORD_LOADTEST="$POSTGRES_PASSWORD"
for phase in A B C; do
  jar=$base
  if [[ $phase == B ]]; then
    bench_sql < src/main/resources/db/book-review-cursor.sql
    echo 'ANALYZE books' | bench_sql
  elif [[ $phase == C ]]; then
    jar=$final
  fi
  java -Xmx512m -jar "$jar" --server.address=127.0.0.1 --server.port=18762 --spring.sql.init.mode=never &
  pid=$!
  for i in {1..45}; do
    kill -0 "$pid"
    if curl -sf http://127.0.0.1:18762/actuator/health >/dev/null; then break; fi
    sleep 1
  done
  kill -0 "$pid"
  python3 "$lab/run.py" "$phase" "$output"
  stop_app
done
