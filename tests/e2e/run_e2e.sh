#!/usr/bin/env bash
set -euo pipefail

HOST="${REDIS_HOST:-127.0.0.1}"
PORT="${REDIS_PORT:-6379}"

echo "Running black-box E2E tests against ${HOST}:${PORT}..."

# 1. Verify official redis-cli compatibility
PING_REPLY="$(redis-cli -h "$HOST" -p "$PORT" PING)"
if [ "$PING_REPLY" != "PONG" ]; then
  echo "Expected PONG from redis-cli, got: $PING_REPLY" >&2
  exit 1
fi

redis-cli -h "$HOST" -p "$PORT" FLUSHALL >/dev/null
redis-cli -h "$HOST" -p "$PORT" SET e2e:cli:key "hello-bleeds" >/dev/null
GET_REPLY="$(redis-cli -h "$HOST" -p "$PORT" GET e2e:cli:key)"
if [ "$GET_REPLY" != "hello-bleeds" ]; then
  echo "Expected hello-bleeds from redis-cli GET, got: $GET_REPLY" >&2
  exit 1
fi
redis-cli -h "$HOST" -p "$PORT" DEL e2e:cli:key >/dev/null

# 2. Run full redis-py & raw RESP2 socket E2E suite
REDIS_HOST="$HOST" REDIS_PORT="$PORT" python3 -m unittest discover -s tests/e2e -p "test_*.py" -v

echo "All E2E tests passed against ${HOST}:${PORT}!"
