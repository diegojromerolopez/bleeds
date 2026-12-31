#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
BINARY="${BLEEDS_BIN:-${REPO_ROOT}/bin/bleeds}"
PORT="${REDIS_TEST_PORT:-16379}"
REDIS_TAG="${REDIS_TEST_TAG:-7.2.7}"
REDIS_DIR="${REDIS_TEST_DIR:-/tmp/redis-tests-${REDIS_TAG}}"

if [ ! -x "$BINARY" ]; then
  echo "bleeds binary not found at $BINARY; run 'make build' first" >&2
  exit 1
fi

if [ ! -f "$REDIS_DIR/tests/test_helper.tcl" ]; then
  rm -rf "$REDIS_DIR"
  git clone --depth 1 --branch "$REDIS_TAG" --filter=blob:none --sparse \
    https://github.com/redis/redis.git "$REDIS_DIR"
  git -C "$REDIS_DIR" sparse-checkout set tests
fi

PORT="$PORT" HOST="127.0.0.1" "$BINARY" &
SERVER_PID=$!
cleanup() {
  kill "$SERVER_PID" 2>/dev/null || true
  wait "$SERVER_PID" 2>/dev/null || true
}
trap cleanup EXIT

# Wait until bleeds accepts TCP connections
for _ in $(seq 1 50); do
  if (echo >/dev/tcp/127.0.0.1/"$PORT") 2>/dev/null; then
    break
  fi
  sleep 0.05
done

cd "$REDIS_DIR"
tclsh tests/test_helper.tcl \
  --host 127.0.0.1 \
  --port "$PORT" \
  --ignore-encoding \
  --ignore-digest \
  --tags "-slow -needs:repl -needs:debug -needs:config-maxmemory -resp3" \
  --single unit/printver \
  --single unit/quit \
  --single unit/protocol \
  --single unit/keyspace \
  --single unit/expire \
  --single unit/dump \
  --single unit/scan \
  --single unit/sort \
  --single unit/bitops \
  --single unit/bitfield \
  --single unit/geo \
  --single unit/hyperloglog \
  --single unit/pubsub \
  --single unit/lazyfree \
  --single unit/type/string \
  --single unit/type/incr \
  --single unit/type/list \
  --single unit/type/list-2 \
  --single unit/type/list-3 \
  --single unit/type/set \
  --single unit/type/hash \
  --single unit/type/zset
