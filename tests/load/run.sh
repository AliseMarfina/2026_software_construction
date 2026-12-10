#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
compose=(docker compose -p kpo-load -f tests/load/compose.yml)
backend_pid=''
db_started=0
cleanup() {
  status=$?
  trap - EXIT INT TERM
  if [[ -n "$backend_pid" ]]; then
    kill -TERM "$backend_pid" 2>/dev/null || true
    wait "$backend_pid" 2>/dev/null || true
  fi
  if [[ "$db_started" == 1 ]]; then "${compose[@]}" stop || true; fi
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
for tool in docker node java curl lsof; do
  command -v "$tool" >/dev/null || { echo "Missing command: $tool" >&2; exit 1; }
done
docker info >/dev/null
if lsof -nP -iTCP:8081 -sTCP:LISTEN >/dev/null 2>&1; then
  echo 'Port 8081 is occupied. Stop the application first (./stop.sh).' >&2
  exit 1
fi
if [[ -n "$("${compose[@]}" ps --status running -q)" ]]; then
  echo 'kpo-load is already running. Stop it before using this script.' >&2
  exit 1
fi
mkdir -p tests/load/results
log_file="$(pwd)/tests/load/results/backend.log"
echo 'Building test backend...'
(cd backend && bash mvnw -q -Dmaven.test.skip=true package)
jar='backend/target/backend-0.0.1-SNAPSHOT.jar'
[[ -f "$jar" ]] || { echo "Missing $jar" >&2; exit 1; }
db_started=1
"${compose[@]}" up -d --wait
echo 'Starting test backend on 8081...'
DB_URL=jdbc:postgresql://127.0.0.1:55433/calorie_tracker_load DB_PASSWORD=load-local-only SERVER_PORT=8081 java -jar "$jar" > "$log_file" 2>&1 &
backend_pid=$!
ready=0
for ((attempt=0; attempt<120; attempt++)); do
  if ! kill -0 "$backend_pid" 2>/dev/null; then tail -40 "$log_file"; exit 1; fi
  code=$(curl --max-time 2 -s -o /dev/null -w '%{http_code}' 'http://127.0.0.1:8081/api/diary/day?date=2026-01-01' || true)
  if [[ "$code" == 401 ]]; then ready=1; break; fi
  sleep 1
done
[[ "$ready" == 1 ]] || { echo "Backend not ready; see $log_file" >&2; exit 1; }
if [[ "${MODE:-series}" == single ]]; then
  BASE_URL=http://127.0.0.1:8081 USERS="${USERS:-5}" ITERATIONS="${ITERATIONS:-20}" PAUSE_MS="${PAUSE_MS:-200}" node tests/load/benchmark.mjs
elif [[ "${MODE:-series}" == series ]]; then
  BASE_URL=http://127.0.0.1:8081 node tests/load/series.mjs
else
  echo 'MODE must be series or single' >&2
  exit 1
fi
