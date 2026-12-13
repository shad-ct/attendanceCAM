#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
TEST_DB="$(mktemp /tmp/attendance-test-XXXXXX.db)"
ATTENDANCE_DB="$TEST_DB" PORT=8765 .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8765 >/tmp/attendance-test-server.log 2>&1 &
PID=$!
trap 'kill "$PID" 2>/dev/null || true; rm -f "$TEST_DB" "$TEST_DB-wal" "$TEST_DB-shm"' EXIT
for _ in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:8765/api/status >/tmp/attendance-status.json 2>/dev/null; then break; fi
  sleep .25
done
.venv/bin/python - <<'PY'
import http.cookiejar,json,urllib.request,urllib.error
base='http://127.0.0.1:8765'
cookies=http.cookiejar.CookieJar();op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies))
def req(path,method='GET',data=None):
 r=urllib.request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'},method=method)
 try:
  with op.open(r) as x:return x.status,x.read()
 except urllib.error.HTTPError as e:return e.code,e.read()
assert req('/')[0]==200
assert req('/assets/')[0] in (403,404)
status,_=req('/api/status');assert status==200
assert req('/api/students')[0]==401
assert req('/api/login','POST',{'password':'change-this-password'})[0]==200
assert req('/api/students')[0]==200
assert req('/api/sessions/start','POST',{})[0]==200
assert req('/api/sessions/start','POST',{})[0]==409
assert req('/api/sessions/stop','POST',{})[0]==200
assert req('/api/attendance.csv')[0]==200
print('API smoke checks passed: local UI, auth, students, session uniqueness, CSV')
PY
npm --prefix frontend run build
