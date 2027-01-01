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

### 4. Supported Redis Commands (242/242 Official Redis 7.2.7 Top-Level Commands + 150/150 Subcommands)

Every top-level command and container subcommand in official Redis `7.2.7` (`src/commands/*.json`) is implemented:

- **Strings (22)**: `GET`, `SET` (`EX`/`PX`/`EXAT`/`PXAT`/`NX`/`XX`/`GET`/`KEEPTTL`), `SETNX`, `SETEX`, `PSETEX`, `GETSET`, `GETDEL`, `GETEX`, `MGET`, `MSET`, `MSETNX`, `MSETEX`, `APPEND`, `STRLEN`, `GETRANGE`, `SUBSTR`, `SETRANGE`, `LCS`, `INCR`, `DECR`, `INCRBY`, `DECRBY`, `INCRBYFLOAT`
- **Bitmaps & Bitfields (7)**: `SETBIT`, `GETBIT`, `BITCOUNT` (`BYTE`/`BIT`), `BITPOS` (`BYTE`/`BIT`), `BITOP` (`AND`/`OR`/`XOR`/`NOT`), `BITFIELD`, `BITFIELD_RO`
- **Lists (22)**: `LPUSH`, `RPUSH`, `LPUSHX`, `RPUSHX`, `LPOP`, `RPOP`, `LLEN`, `LRANGE`, `LINDEX`, `LSET`, `LREM`, `LTRIM`, `LINSERT`, `LPOS`, `RPOPLPUSH`, `LMOVE`, `LMPOP`, `BLPOP`, `BRPOP`, `BRPOPLPUSH`, `BLMOVE`, `BLMPOP`
- **Hashes (16)**: `HSET`, `HMSET`, `HSETNX`, `HGET`, `HMGET`, `HDEL`, `HEXISTS`, `HLEN`, `HKEYS`, `HVALS`, `HGETALL`, `HINCRBY`, `HINCRBYFLOAT`, `HSTRLEN`, `HRANDFIELD`, `HSCAN`
- **Sets (19)**: `SADD`, `SREM`, `SISMEMBER`, `SMISMEMBER`, `SMEMBERS`, `SCARD`, `SPOP`, `SRANDMEMBER`, `SMOVE`, `SUNION`, `SUNIONSTORE`, `SUNIONCARD`, `SINTER`, `SINTERSTORE`, `SINTERCARD`, `SDIFF`, `SDIFFSTORE`, `SDIFFCARD`, `SSCAN`
- **Sorted Sets (35)**: `ZADD` (`NX`/`XX`/`GT`/`LT`/`CH`/`INCR`), `ZREM`, `ZSCORE`, `ZMSCORE`, `ZCARD`, `ZCOUNT`, `ZLEXCOUNT`, `ZINCRBY`, `ZRANK`, `ZREVRANK`, `ZRANGE` (`BYSCORE`/`BYLEX`/`REV`/`LIMIT`/`WITHSCORES`), `ZREVRANGE`, `ZRANGEBYSCORE`, `ZREVRANGEBYSCORE`, `ZRANGEBYLEX`, `ZREVRANGEBYLEX`, `ZRANGESTORE`, `ZREMRANGEBYRANK`, `ZREMRANGEBYSCORE`, `ZREMRANGEBYLEX`, `ZPOPMIN`, `ZPOPMAX`, `ZMPOP`, `BZPOPMIN`, `BZPOPMAX`, `BZMPOP`, `ZRANDMEMBER`, `ZUNION`, `ZUNIONSTORE`, `ZINTER`, `ZINTERSTORE`, `ZINTERCARD`, `ZDIFF`, `ZDIFFSTORE`, `ZSCAN`
- **Geospatial (10)**: `GEOADD`, `GEODIST`, `GEOHASH`, `GEOPOS`, `GEORADIUS`, `GEORADIUS_RO`, `GEORADIUSBYMEMBER`, `GEORADIUSBYMEMBER_RO`, `GEOSEARCH`, `GEOSEARCHSTORE`
- **HyperLogLog (5)**: `PFADD`, `PFCOUNT`, `PFMERGE`, `PFDEBUG`, `PFSELFTEST`
- **Streams & Consumer Groups (15)**: `XADD`, `XLEN`, `XRANGE`, `XREVRANGE`, `XDEL`, `XTRIM`, `XREAD` (with `BLOCK`), `XGROUP` (all 6 subcommands), `XREADGROUP` (with `BLOCK`), `XACK`, `XPENDING`, `XCLAIM`, `XAUTOCLAIM`, `XINFO` (all 4 subcommands), `XSETID`
- **Pub/Sub & Keyspace Notifications (9)**: `SUBSCRIBE`, `UNSUBSCRIBE`, `PSUBSCRIBE`, `PUNSUBSCRIBE`, `SSUBSCRIBE`, `SUNSUBSCRIBE`, `PUBLISH`, `SPUBLISH`, `PUBSUB` (all 6 subcommands + `notify-keyspace-events`)
- **Transactions (5)**: `MULTI`, `EXEC`, `DISCARD`, `WATCH`, `UNWATCH`
- **Scripting & Functions (8)**: `EVAL`, `EVALSHA`, `EVAL_RO`, `EVALSHA_RO`, `SCRIPT` (all 6 subcommands), `FUNCTION` (all 9 subcommands), `FCALL`, `FCALL_RO` (powered by Blood's pure sandboxed Lua 5.1 VM)
- **Generic & Keyspace (30)**: `DEL`, `UNLINK`, `EXISTS`, `TYPE`, `KEYS`, `SCAN`, `RANDOMKEY`, `RENAME`, `RENAMENX`, `MOVE`, `COPY`, `TOUCH`, `EXPIRE`, `PEXPIRE`, `EXPIREAT`, `PEXPIREAT`, `TTL`, `PTTL`, `EXPIRETIME`, `PEXPIRETIME`, `PERSIST`, `DUMP`, `RESTORE`, `RESTORE-ASKING`, `OBJECT` (all 5 subcommands), `MEMORY` (all 6 subcommands), `SORT`, `SORT_RO`, `MIGRATE`, `WAIT`, `WAITAOF`
- **Cluster & Sentinel (5)**: `CLUSTER` (CRC16 `KEYSLOT`/`COUNTKEYSINSLOT`/`GETKEYSINSLOT` + all 28 subcommands), `ASKING`, `READONLY`, `READWRITE`, `SENTINEL` (all 21 subcommands)
- **ACL, Server & Connection (37)**: `ACL` (all 13 subcommands), `AUTH`, `PING`, `ECHO`, `QUIT`, `SELECT` (16 DBs: `0`–`15`), `HELLO` (RESP2 & RESP3), `RESET`, `CLIENT` (all 18 subcommands), `COMMAND` (all 7 subcommands), `INFO`, `CONFIG` (all 5 subcommands), `TIME`, `DBSIZE`, `FLUSHDB`, `FLUSHALL`, `SWAPDB`, `ROLE`, `LASTSAVE`, `SAVE`, `BGSAVE`, `BGREWRITEAOF`, `SLOWLOG` (all 4 subcommands), `LATENCY` (all 7 subcommands), `MODULE` (all 5 subcommands), `DEBUG`, `FAILOVER`, `PSYNC`, `SYNC`, `REPLCONF`, `LOLWUT`, `MONITOR`, `REPLICAOF`, `SLAVEOF`, `SHUTDOWN`

---

## Architecture (Blood Workspace + DDD)

`bleeds` uses a Blood workspace ([`workspace.blood`](workspace.blood)) hosting [`apps/bleeds`](apps/bleeds) organized in **Domain-Driven Design (DDD)** layers with strict Blood lexicon and dead-code gating ([`blood-lint.json`](blood-lint.json) enables `{"lexicon": true}`, `make lint` runs `blood lint --dead --entry bleeds.main`):

```text
bleeds/
├── workspace.blood
├── blood-lint.json
├── package.lock
├── apps/bleeds/
│   ├── package.blood
│   ├── main.blood                        # Composition root (Env wiring, AOF replay, provide layers)
│   ├── domain/                           # Pure domain layer (zero I/O, zero needs)
│   │   ├── model.blood                   # Refinement types (Port, DbIndex), Value, Stream/Bitfield types, Error (Show), LCS
│   │   ├── glob.blood                    # Iterative O(N*M) binary-safe Redis glob matcher
│   │   └── domain_tests.blood
│   ├── repositories/                     # Persistence & storage repositories
│   │   ├── keyspace.blood                # Multi-DB Store (16 DBs), Clock expiration, strings, WATCH revisions
│   │   ├── collections.blood             # List, Hash, Set, and Sorted Set repository operations
│   │   ├── bitops.blood                  # BITCOUNT, BITPOS, BITOP, BITFIELD/BITFIELD_RO
│   │   ├── geo.blood                     # WGS84 52-bit geohash & Haversine geospatial engine
│   │   ├── hll.blood                     # Sparse & dense HyperLogLog (MurmurHash64A + Ertl estimator)
│   │   ├── streams.blood                 # Streams, monotonic IDs, trimming, consumer groups & PEL
│   │   ├── journal.blood                 # service Journal (AOF port) + Journal.None / Journal.Aof adapters
│   │   └── *_tests.blood
│   ├── services/                         # Application / domain services
│   │   ├── commands.blood                # ClientSession, MULTI/EXEC/WATCH, command dispatcher
│   │   ├── bitops_commands.blood         # Bitmap & Bitfield command handlers
│   │   ├── zset_commands.blood           # Full ZSet, Geospatial, and HyperLogLog handlers
│   │   ├── stream_commands.blood         # All 14 Stream & Consumer Group handlers
│   │   ├── generic_commands.blood        # SCAN/HSCAN/SSCAN/ZSCAN, SORT, DUMP/RESTORE, OBJECT, MEMORY, server admin
│   │   ├── blocking.blood                # BLPOP/BRPOP/BLMOVE/BLMPOP/BZPOP*/BZMPOP/XREAD* blocking logic
│   │   ├── pubsub.blood                  # Pub/Sub broker & keyspace notification dispatcher
│   │   ├── scripting.blood               # Sandboxed Lua 5.1 EVAL/EVALSHA/SCRIPT/FUNCTION/FCALL bridge
│   │   ├── acl_commands.blood            # ACL multi-user auth & all 13 ACL subcommands
│   │   ├── cluster_commands.blood        # CRC16 CLUSTER, SENTINEL, MODULE, DEBUG, COMMAND introspection
│   │   └── commands_tests.blood
│   └── infrastructure/                   # External interface adapters
│       ├── resp.blood                    # Binary-safe RESP2 & RESP3 streaming codec
│       ├── server.blood                  # Non-blocking kqueue/epoll TCP Server with FIFO blocking & Pub/Sub fanout
│       ├── resp_tests.blood
│       └── integration_tests.blood       # Full-stack SimHost integration tests (lowest-level OS I/O mocked)
└── tests/e2e/                            # Black-box E2E (redis-py, redis-cli, 22 official Redis 7.2.7 Tcl suites)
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

Run all **22 passing official Redis `7.2.7` Tcl test suites** (`printver`, `quit`, `protocol`, `keyspace`, `expire`, `dump`, `scan`, `sort`, `bitops`, `bitfield`, `geo`, `hyperloglog`, `pubsub`, `lazyfree`, `type/string`, `type/incr`, `type/list`, `type/list-2`, `type/list-3`, `type/set`, `type/hash`, `type/zset`) directly with one command (requires `tclsh` and `git`):

```sh
make test-redis-official
```
