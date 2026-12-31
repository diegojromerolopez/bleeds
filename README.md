# `bleeds` — A Clean, Minimal Redis Clone in Blood

`bleeds` is a binary-safe, Redis-compatible in-memory data store written in the [Blood programming language](https://blood-lang.org) (`v0.0.26`). It follows Blood's normative layout, naming, lexicon, and ownership conventions (enforced via `blood-lint.json` with `{"lexicon": true}` and `blood lint --dead`), exposes the native **RESP2 wire protocol** over non-blocking TCP (`std.sys.Poll` — `kqueue` on macOS, `epoll` on Linux), and is verified across unit, lowest-level-I/O-mocked integration, two-container Docker E2E, and official Redis Tcl test suites.

---

## How to Use `bleeds`

### 1. Install Blood & Build

Install the Blood toolchain (requires Clang 16+):

```sh
curl -fsSL https://blood-lang.org/install.sh | sh
export PATH="$HOME/.blood/bin:$PATH"
```

Build the native `bleeds` binary (and verify check, lint, and tests):

```sh
make all
# Or build only the binary:
make build
```

### 2. Run the Server

Start an in-memory server on `127.0.0.1:6379`:

```sh
./bin/bleeds
```

Start on a custom host/port with durable append-only file (AOF) persistence:

```sh
HOST=0.0.0.0 PORT=6380 BLEEDS_AOF_PATH=./bleeds.aof ./bin/bleeds
```

Or run `bleeds` in Docker:

```sh
docker build -t bleeds .
docker run --rm -p 6379:6379 -v bleeds-data:/data bleeds
```

#### Configuration Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `HOST` | `127.0.0.1` | Bind address (`127.0.0.1` for loopback, `0.0.0.0` for all interfaces) |
| `PORT` | `6379` | TCP listen port (`1`–`65535`, validated by the `Port` refinement type) |
| `BLEEDS_AOF_PATH` | *(unset)* | Optional path to a RESP-framed AOF file; replayed on startup and appended on mutations with absolute expiration timestamps |

### 3. Connect with Standard Redis Clients

#### With `redis-cli`

```sh
# Strings & atomic counters
redis-cli -p 6379 PING
redis-cli -p 6379 SET greeting "hello bleeds" EX 60
redis-cli -p 6379 GET greeting
redis-cli -p 6379 TTL greeting
redis-cli -p 6379 INCR visits

# Lists, Hashes, Sets, and Sorted Sets
redis-cli -p 6379 RPUSH queue job1 job2 job3
redis-cli -p 6379 LRANGE queue 0 -1
redis-cli -p 6379 HSET user:1 name Ada visits 10
redis-cli -p 6379 HGETALL user:1
redis-cli -p 6379 SADD tags blood redis systems
redis-cli -p 6379 SMEMBERS tags
redis-cli -p 6379 ZADD leaderboard 10 alice 25 bob
redis-cli -p 6379 ZRANGE leaderboard 0 -1 WITHSCORES

# Transactions with optimistic locking (WATCH / MULTI / EXEC)
redis-cli -p 6379 <<'EOF'
SET balance 100
WATCH balance
MULTI
INCRBY balance 50
GET balance
EXEC
EOF
```

#### With Python (`redis-py`)

```python
import redis

client = redis.Redis(host="127.0.0.1", port=6379, decode_responses=True)
client.set("session:1", "active", ex=300)
print(client.get("session:1"))  # "active"

client.rpush("tasks", "build", "test", "ship")
print(client.lrange("tasks", 0, -1))  # ["build", "test", "ship"]

pipe = client.pipeline(transaction=True)
pipe.incr("counter")
pipe.incrby("counter", 41)
print(pipe.execute())  # [1, 42]
```

#### With Raw TCP / Inline Commands

```sh
printf 'PING\r\nSET key value\r\nGET key\r\nQUIT\r\n' | nc 127.0.0.1 6379
```

### 4. Supported Redis Commands

- **Connection & Server**: `PING`, `ECHO`, `QUIT`, `SELECT` (16 DBs: `0`–`15`), `CLIENT`, `COMMAND`, `INFO`, `CONFIG`, `HELLO`, `TIME`, `DBSIZE`, `FLUSHDB`, `FLUSHALL`, `SWAPDB`, `FUNCTION`, `SCRIPT`
- **Keys & Expiration**: `DEL`, `UNLINK`, `EXISTS`, `TYPE`, `KEYS`, `SCAN`, `RANDOMKEY`, `RENAME`, `RENAMENX`, `MOVE`, `COPY`, `TOUCH`, `EXPIRE`, `PEXPIRE`, `EXPIREAT`, `PEXPIREAT` (`NX`/`XX`/`GT`/`LT`), `TTL`, `PTTL`, `EXPIRETIME`, `PEXPIRETIME`, `PERSIST`
- **Strings & Bitmaps**: `GET`, `SET` (`EX`/`PX`/`EXAT`/`PXAT`/`NX`/`XX`/`GET`/`KEEPTTL`), `SETNX`, `SETEX`, `PSETEX`, `GETSET`, `GETDEL`, `GETEX`, `MGET`, `MSET`, `MSETNX`, `MSETEX`, `APPEND`, `STRLEN`, `GETRANGE`/`SUBSTR`, `SETRANGE`, `SETBIT`, `GETBIT`, `INCR`, `DECR`, `INCRBY`, `DECRBY`, `INCRBYFLOAT`
- **Lists**: `LPUSH`, `RPUSH`, `LPUSHX`, `RPUSHX`, `LPOP`, `RPOP`, `LLEN`, `LRANGE`, `LINDEX`, `LSET`, `LREM`, `LTRIM`, `LINSERT`, `LPOS`, `RPOPLPUSH`, `LMOVE`
- **Hashes**: `HSET`, `HMSET`, `HSETNX`, `HGET`, `HMGET`, `HDEL`, `HEXISTS`, `HLEN`, `HKEYS`, `HVALS`, `HGETALL`, `HINCRBY`, `HINCRBYFLOAT`, `HSTRLEN`
- **Sets**: `SADD`, `SREM`, `SISMEMBER`, `SMISMEMBER`, `SMEMBERS`, `SCARD`, `SPOP`, `SRANDMEMBER`, `SMOVE`, `SUNION`, `SUNIONSTORE`, `SUNIONCARD`, `SINTER`, `SINTERSTORE`, `SINTERCARD`, `SDIFF`, `SDIFFSTORE`, `SDIFFCARD`
- **Sorted Sets**: `ZADD` (`NX`/`XX`/`GT`/`LT`/`CH`/`INCR`), `ZREM`, `ZSCORE`, `ZMSCORE`, `ZCARD`, `ZCOUNT`, `ZINCRBY`, `ZRANK`, `ZREVRANK`, `ZRANGE`, `ZREVRANGE`, `ZRANGEBYSCORE`, `ZREVRANGEBYSCORE`, `ZREMRANGEBYRANK`, `ZREMRANGEBYSCORE`, `ZPOPMIN`, `ZPOPMAX`
- **Transactions**: `MULTI`, `EXEC`, `DISCARD`, `WATCH`, `UNWATCH`

---

## Architecture (Blood Workspace + DDD)

`bleeds` uses a Blood workspace ([`workspace.blood`](workspace.blood)) hosting [`apps/bleeds`](apps/bleeds) organized in **Domain-Driven Design (DDD)** layers with strict Blood lexicon and dead-code gating ([`blood-lint.json`](blood-lint.json) enables `{"lexicon": true}`, `make lint` runs `blood lint --dead --entry bleeds.main`):

```text
bleeds/
├── workspace.blood
├── blood-lint.json
├── apps/bleeds/
│   ├── package.blood
│   ├── main.blood                        # Composition root (Env wiring, AOF replay, provide layers)
│   ├── domain/                           # Pure domain layer (zero I/O, zero needs)
│   │   ├── model.blood                   # Refinement types (Port, DbIndex), Value, Entry, Error (Show), guards, LCS
│   │   ├── glob.blood                    # Binary-safe Redis glob pattern matching
│   │   └── domain_tests.blood
│   ├── repositories/                     # Persistence & storage repositories
│   │   ├── keyspace.blood                # Multi-DB Store (16 DBs), expiration via Clock, strings/bitmaps, WATCH revisions
│   │   ├── collections.blood             # List, Hash, Set, and Sorted Set repository operations
│   │   ├── journal.blood                 # service Journal (AOF port) + Journal.None / Journal.Aof adapters
│   │   ├── keyspace_tests.blood
│   │   ├── collections_tests.blood
│   │   └── journal_tests.blood
│   ├── services/                         # Application / domain services
│   │   ├── commands.blood                # ClientSession, MULTI/EXEC/DISCARD/WATCH, command routing & orchestration
│   │   └── commands_tests.blood
│   └── infrastructure/                   # External interface adapters
│       ├── resp.blood                    # Binary-safe RESP2 streaming codec (decode_command, encode_reply)
│       ├── server.blood                  # Non-blocking kqueue/epoll TCP Server (std.sys.Poll + std.sys.Net)
│       ├── resp_tests.blood
│       └── integration_tests.blood       # Full-stack SimHost integration tests (lowest-level OS I/O mocked)
└── tests/e2e/                            # Black-box E2E (redis-py, redis-cli, official Redis Tcl runner)
```

---

## Testing

| Tier | Files | What is Mocked | Command |
| :--- | :--- | :--- | :--- |
| **Unit tests** | `apps/bleeds/{domain,repositories,services,infrastructure}/*_tests.blood` (excluding `integration_tests.blood`) | `Clock.Test`, `MemFs`, `Env.Test`, `Journal.None` | `make test-unit` |
| **Integration tests** | `apps/bleeds/infrastructure/integration_tests.blood` | **Only lowest-level OS I/O** via Blood's `std.sim.SimHost` (`SimNet`, `SimPoll`, `SimFs`, `SimClock`, `SimSysEnv`) — full TCP server loop, RESP2 framing, commands, repositories, and AOF journal run unmodified | `make test-integration` |
| **Docker E2E tests** | `Dockerfile`, `Dockerfile.e2e`, `docker-compose.e2e.yml`, `tests/e2e/run_e2e.sh`, `tests/e2e/test_e2e.py` | **Nothing** — `bleeds-server` runs in one Docker container while `test-runner-e2e` runs `redis-cli` + `redis-py` + raw socket tests against it from a second container | `make e2e` |
| **Local E2E tests** | `tests/e2e/test_e2e.py` | **Nothing** — spawns local `./bin/bleeds`, including `SIGKILL` AOF crash-recovery restart tests | `make e2e-local` |
| **Official Redis Tcl suite** | `tests/e2e/run_redis_tcl_tests.sh` | **Nothing** — runs official Redis `7.2.7` Tcl suites against live `./bin/bleeds` | `make test-redis-official` |

### Official Redis Tcl Test Suite

Run the official Redis `7.2.7` Tcl suites directly with one command (requires `tclsh` and `git`):

```sh
make test-redis-official
```
