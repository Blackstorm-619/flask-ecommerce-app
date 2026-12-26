#!/usr/bin/env bash
# End-to-end smoke test against a real Flask server and a throwaway database:
#   migrate + seed -> health -> login -> add to cart -> mock checkout -> relist
#
# Usage:  scripts/smoke.sh            (uses `python` on PATH)
#         PYTHON=.venv/bin/python PORT=5055 scripts/smoke.sh
# Needs:  bash, curl, and the backend requirements installed for $PYTHON.
set -euo pipefail

PYTHON="${PYTHON:-python}"
PORT="${PORT:-5055}"
BASE="http://127.0.0.1:${PORT}/api/v1"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

WORK="$(mktemp -d)"
JAR="$WORK/cookies.txt"
LOG="$WORK/server.log"
SERVER_PID=""

cleanup() {
  if [[ -n "$SERVER_PID" ]]; then kill "$SERVER_PID" 2>/dev/null || true; wait "$SERVER_PID" 2>/dev/null || true; fi
  rm -rf "$WORK"
}
trap cleanup EXIT

step() { printf '\n==> %s\n' "$*"; }
fail() {
  printf 'SMOKE FAILED: %s\n' "$*" >&2
  if [[ -f "$LOG" ]]; then printf -- '--- server log (last 40 lines) ---\n' >&2; tail -n 40 "$LOG" >&2; fi
  exit 1
}

# Read a value from JSON on stdin with a Python expression over `d`, e.g. 'd["status"]'.
json() { "$PYTHON" -c 'import json, sys; d = json.load(sys.stdin); print(eval(sys.argv[1]))' "$1"; }  # fixed expressions in this file only

# A SQLite path the interpreter understands (on Git Bash, convert /tmp/... to C:/...).
DB_DIR="$(cd "$WORK" && (pwd -W 2>/dev/null || pwd))"

export APP_ENV=development
export SECRET_KEY="smoke-test-only"
export PAYMENT_MODE=mock
export DATABASE_URI="sqlite:///${DB_DIR}/smoke.db"
export FLASK_APP="market:create_app"
cd "$ROOT"

step "Migrate and seed (with the demo account)"
"$PYTHON" -m flask db upgrade >"$WORK/migrate.log" 2>&1 || { cat "$WORK/migrate.log"; fail "flask db upgrade"; }
"$PYTHON" -m flask seed --demo || fail "flask seed --demo"

step "Start the server on port $PORT"
"$PYTHON" -m flask run --port "$PORT" --no-reload >"$LOG" 2>&1 &
SERVER_PID=$!
for _ in $(seq 1 50); do
  curl -fsS "$BASE/health" >/dev/null 2>&1 && break
  kill -0 "$SERVER_PID" 2>/dev/null || fail "server exited during startup"
  sleep 0.2
done

# api METHOD PATH [JSON]: call the API with the session cookie and CSRF token,
# fail on any non-2xx status, and print the response body.
CSRF=""
api() {
  local method="$1" path="$2" body="${3:-}" out status
  local args=(-sS -o "$WORK/body.json" -w '%{http_code}' -X "$method" -b "$JAR" -c "$JAR" -H "X-CSRFToken: $CSRF")
  [[ -n "$body" ]] && args+=(-H "Content-Type: application/json" --data "$body")
  status="$(curl "${args[@]}" "$BASE$path")" || fail "$method $path: connection failed"
  out="$(cat "$WORK/body.json")"
  [[ "$status" == 2* ]] || fail "$method $path returned $status: $out"
  printf '%s' "$out"
}

step "Health"
health="$(api GET /health)"
[[ "$(json 'd["status"]' <<<"$health")" == "ok" ]] || fail "health: $health"
echo "$health"

step "Log in as the demo user"
CSRF="$(api GET /csrf | json 'd["csrf_token"]')"
api POST /auth/login '{"username": "demo", "password": "darkroom-demo"}' | json 'd["user"]["username"]'
CSRF="$(api GET /csrf | json 'd["csrf_token"]')"  # the token is bound to the new session

step "Add the first item for sale to the cart"
ITEM_ID="$(api GET /items | json 'd["items"][0]["id"]')"
api POST /cart "{\"item_id\": $ITEM_ID}" | json 'd'
[[ "$(api GET /cart | json 'd["count"]')" == "1" ]] || fail "cart should hold one item"

step "Mock checkout"
order="$(api POST /checkout/order)"
confirmation="$(json 'json.dumps({"razorpay_order_id": d["order_id"], **d["mock_payment"]})' <<<"$order")"
result="$(api POST /checkout/verify "$confirmation")"
echo "$result"
[[ "$(json 'len(d["purchased"])' <<<"$result")" == "1" ]] || fail "expected one purchased item"
[[ "$(api GET /collection | json '[i["id"] for i in d["items"]]')" == "[$ITEM_ID]" ]] || fail "item not in collection"
[[ "$(api GET /cart | json 'd["count"]')" == "0" ]] || fail "cart should be empty after checkout"

step "Relist"
api POST "/items/$ITEM_ID/relist" | json 'd["item"]["available"]'
[[ "$(api GET /collection | json 'd["count"]')" == "0" ]] || fail "collection should be empty after relist"
[[ "$(api GET "/items/$ITEM_ID" | json 'd["available"]')" == "True" ]] || fail "item should be for sale again"

printf '\nSMOKE PASSED\n'
