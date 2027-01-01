#!/usr/bin/env python3
"""Black-box E2E test suite for Bleeds using official redis-py and raw TCP sockets.

Supports two execution modes:
- Remote / Docker container mode: set `REDIS_HOST` (and optional `REDIS_PORT`, default 6379)
  to test an already-running `bleeds-server` container over the network.
- Local binary mode (default when `REDIS_HOST` is unset): spawns `./bleeds` on an ephemeral
  port and additionally verifies `SIGKILL` AOF crash recovery across process restarts.
"""

import os
import signal
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import redis


REPO_ROOT = Path(__file__).resolve().parents[2]
BINARY = REPO_ROOT / "bin" / "bleeds"
REMOTE_HOST = os.environ.get("REDIS_HOST")
REMOTE_PORT = int(os.environ.get("REDIS_PORT", "6379"))


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def start_bleeds(port: int, aof_path: str | None = None) -> subprocess.Popen[bytes]:
    env = os.environ.copy()
    env["PORT"] = str(port)
    env["HOST"] = "127.0.0.1"
    if aof_path is not None:
        env["BLEEDS_AOF_PATH"] = aof_path
    else:
        env.pop("BLEEDS_AOF_PATH", None)
    proc = subprocess.Popen(
        [str(BINARY)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        try:
            client = redis.Redis(host="127.0.0.1", port=port, socket_timeout=1.0)
            if client.ping():
                client.close()
                return proc
        except redis.RedisError:
            time.sleep(0.02)
    proc.kill()
    raise RuntimeError(f"bleeds did not start on port {port}")


class TestBleedsEndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        self.proc: subprocess.Popen[bytes] | None = None
        if REMOTE_HOST:
            self.host = REMOTE_HOST
            self.port = REMOTE_PORT
        else:
            self.host = "127.0.0.1"
            self.port = find_free_port()
            self.proc = start_bleeds(self.port)
        self.client = redis.Redis(host=self.host, port=self.port, decode_responses=True)
        self.raw_client = redis.Redis(host=self.host, port=self.port, decode_responses=False)
        self.client.flushall()

    def tearDown(self) -> None:
        self.client.close()
        self.raw_client.close()
        if self.proc is not None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def test_strings_binary_safety_and_counters(self) -> None:
        self.assertTrue(self.client.ping())
        self.assertEqual(self.client.echo("bleeds"), "bleeds")
        self.assertTrue(self.client.set("greeting", "hello"))
        self.assertEqual(self.client.get("greeting"), "hello")
        self.assertEqual(self.client.append("greeting", " world"), 11)
        self.assertEqual(self.client.getrange("greeting", 0, 4), "hello")
        self.assertEqual(self.client.setrange("greeting", 6, "blood"), 11)
        self.assertEqual(self.client.get("greeting"), "hello blood")

        # Binary-safe bytes containing NUL and non-UTF8 octets
        payload = b"\x00\xff\xfe\r\nhello\x00"
        self.assertTrue(self.raw_client.set(b"bin:\x00key", payload))
        self.assertEqual(self.raw_client.get(b"bin:\x00key"), payload)

        # Atomic integer & float increments
        self.assertEqual(self.client.incr("counter"), 1)
        self.assertEqual(self.client.incrby("counter", 41), 42)
        self.assertEqual(self.client.decrby("counter", 2), 40)
        self.assertAlmostEqual(float(self.client.incrbyfloat("price", 2.5)), 2.5)

    def test_expiration_and_keyspace(self) -> None:
        self.assertTrue(self.client.set("ephemeral", "v", px=250))
        self.assertGreater(self.client.pttl("ephemeral"), 0)
        time.sleep(0.35)
        self.assertIsNone(self.client.get("ephemeral"))
        self.assertEqual(self.client.ttl("ephemeral"), -2)

        self.client.mset({"user:1": "a", "user:2": "b", "item:1": "c"})
        self.assertEqual(sorted(self.client.keys("user:*")), ["user:1", "user:2"])
        self.assertEqual(self.client.exists("user:1", "user:2", "missing"), 2)
        self.assertEqual(self.client.delete("user:1", "missing"), 1)

    def test_collections_list_hash_set_zset(self) -> None:
        # List
        self.assertEqual(self.client.rpush("tasks", "t1", "t2", "t3"), 3)
        self.assertEqual(self.client.lpush("tasks", "t0"), 4)
        self.assertEqual(self.client.lrange("tasks", 0, -1), ["t0", "t1", "t2", "t3"])
        self.assertEqual(self.client.lpop("tasks"), "t0")
        self.assertEqual(self.client.rpop("tasks"), "t3")

        # Hash
        self.assertEqual(self.client.hset("profile", mapping={"name": "Ada", "age": "36"}), 2)
        self.assertEqual(self.client.hincrby("profile", "age", 1), 37)
        self.assertEqual(self.client.hgetall("profile"), {"name": "Ada", "age": "37"})

        # Set
        self.assertEqual(self.client.sadd("s1", "a", "b", "c"), 3)
        self.assertEqual(self.client.sadd("s2", "b", "c", "d"), 3)
        self.assertEqual(self.client.sinter("s1", "s2"), {"b", "c"})
        self.assertEqual(self.client.sunion("s1", "s2"), {"a", "b", "c", "d"})
        self.assertEqual(self.client.sdiff("s1", "s2"), {"a"})

        # Sorted Set
        self.assertEqual(self.client.zadd("scores", {"bob": 20.0, "alice": 10.0, "carol": 30.0}), 3)
        self.assertEqual(
            self.client.zrange("scores", 0, -1, withscores=True),
            [("alice", 10.0), ("bob", 20.0), ("carol", 30.0)],
        )
        self.assertEqual(self.client.zrank("scores", "bob"), 1)
        self.assertEqual(self.client.zrevrank("scores", "bob"), 1)

    def test_pipeline_and_watch_transactions(self) -> None:
        pipe = self.client.pipeline(transaction=True)
        pipe.set("tx:a", "1")
        pipe.incr("tx:a")
        pipe.get("tx:a")
        self.assertEqual(pipe.execute(), [True, 2, "2"])

        # WATCH optimistic locking aborts EXEC on external modification
        self.client.set("balance", "100")
        other = redis.Redis(host=self.host, port=self.port, decode_responses=True)
        try:
            with self.client.pipeline() as watched:
                watched.watch("balance")
                other.set("balance", "50")
                watched.multi()
                watched.set("balance", "200")
                with self.assertRaises(redis.WatchError):
                    watched.execute()
            self.assertEqual(self.client.get("balance"), "50")
        finally:
            other.close()

    def test_raw_pipelining_and_inline(self) -> None:
        with socket.create_connection((self.host, self.port), timeout=2.0) as sock:
            sock.sendall(
                b"PING\r\n"
                b"*3\r\n$3\r\nSET\r\n$1\r\nk\r\n$1\r\nv\r\n"
                b"*2\r\n$3\r\nGET\r\n$1\r\nk\r\n"
                b"QUIT\r\n"
                b"*3\r\n$3\r\nSET\r\n$4\r\nlate\r\n$1\r\n1\r\n"
            )
            data = b""
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                data += chunk
            self.assertEqual(data, b"+PONG\r\n+OK\r\n$1\r\nv\r\n+OK\r\n")
        self.assertIsNone(self.client.get("late"))

    def test_bitmaps_bitfield_geo_and_hyperloglog(self) -> None:
        # Bitmaps & Bitfield
        self.client.set("bm", "foobar")
        self.assertEqual(self.client.bitcount("bm"), 26)
        self.assertEqual(self.client.bitpos("bm", 1), 1)
        self.client.set("bm2", "abcdef")
        self.assertEqual(self.client.bitop("AND", "bm_out", "bm", "bm2"), 6)
        bf = self.client.bitfield("bf_key")
        bf.set("u8", 0, 100).incrby("u8", 0, 50).get("u8", 0)
        self.assertEqual(bf.execute(), [0, 150, 150])

        # Geospatial
        self.assertEqual(
            self.client.geoadd("cities", [13.361389, 38.115556, "Palermo", 15.087269, 37.502669, "Catania"]),
            2,
        )
        dist = float(self.client.geodist("cities", "Palermo", "Catania", unit="km"))
        self.assertGreater(dist, 160.0)
        self.assertLess(dist, 170.0)
        self.assertEqual(
            self.client.geosearch("cities", longitude=15, latitude=37, radius=200, unit="km", sort="ASC"),
            ["Catania", "Palermo"],
        )

        # HyperLogLog
        self.assertEqual(self.client.pfadd("hll:a", "u1", "u2", "u3"), 1)
        self.assertEqual(self.client.pfadd("hll:b", "u3", "u4", "u5"), 1)
        self.assertEqual(self.client.pfcount("hll:a"), 3)
        self.client.pfmerge("hll:merged", "hll:a", "hll:b")
        self.assertEqual(self.client.pfcount("hll:merged"), 5)

    def test_streams_consumer_groups_and_blocking(self) -> None:
        id1 = self.client.xadd("events", {"kind": "signup", "user": "ada"})
        id2 = self.client.xadd("events", {"kind": "login", "user": "ada"})
        self.assertEqual(self.client.xlen("events"), 2)
        self.assertEqual(len(self.client.xrange("events", "-", "+")), 2)

        self.client.xgroup_create("events", "workers", id="0")
        msgs = self.client.xreadgroup("workers", "c1", {"events": ">"}, count=2)
        self.assertEqual(len(msgs[0][1]), 2)
        self.assertEqual(self.client.xack("events", "workers", id1, id2), 2)

        # Blocking BLPOP woken up by second connection
        import threading

        received: list[object] = []

        def waiter() -> None:
            w = redis.Redis(host=self.host, port=self.port, decode_responses=True)
            try:
                received.append(w.blpop("jobs", timeout=2))
            finally:
                w.close()

        thread = threading.Thread(target=waiter)
        thread.start()
        time.sleep(0.08)
        self.client.rpush("jobs", "payload-1")
        thread.join(timeout=3.0)
        self.assertEqual(received, [("jobs", "payload-1")])

    def test_pubsub_and_lua_scripting_and_functions(self) -> None:
        # Live Pub/Sub across two TCP connections
        sub = redis.Redis(host=self.host, port=self.port, decode_responses=True)
        ps = sub.pubsub()
        try:
            ps.subscribe("news")
            sub_msg = ps.get_message(timeout=1.0)
            self.assertIsNotNone(sub_msg)
            self.assertEqual(self.client.publish("news", "hello-pubsub"), 1)
            msg = ps.get_message(timeout=1.0)
            self.assertEqual(msg["data"], "hello-pubsub")
        finally:
            ps.close()
            sub.close()

        # Sandboxed Lua 5.1 EVAL / EVALSHA / SCRIPT LOAD
        sha = self.client.script_load("redis.call('SET', KEYS[1], ARGV[1]); return redis.call('GET', KEYS[1])")
        self.assertEqual(self.client.script_exists(sha), [True])
        self.assertEqual(self.client.evalsha(sha, 1, "lua:k", "from-lua"), "from-lua")

        # Redis Functions (FUNCTION LOAD / FCALL)
        lib = "#!lua name=mylib\nredis.register_function('greet', function(KEYS, ARGV) return 'hi ' .. ARGV[1] end)\n"
        self.assertEqual(self.client.function_load(lib, replace=True), "mylib")
        self.assertEqual(self.client.fcall("greet", 0, "bleeds"), "hi bleeds")

        # SORT & DUMP / RESTORE
        self.client.rpush("nums", "30", "10", "20")
        self.assertEqual(self.client.sort("nums"), ["10", "20", "30"])
        dumped = self.raw_client.dump(b"lua:k")
        self.assertIsNotNone(dumped)
        self.raw_client.restore(b"lua:copy", 0, dumped, replace=True)
        self.assertEqual(self.client.get("lua:copy"), "from-lua")

        # ACL, CLUSTER KEYSLOT, XSETID, COMMAND COUNT
        self.assertEqual(self.client.execute_command("ACL", "WHOAMI"), "default")
        self.assertEqual(self.client.execute_command("CLUSTER", "KEYSLOT", "foo"), 12182)
        self.assertEqual(self.client.execute_command("CLUSTER", "KEYSLOT", "{foo}bar"), 12182)
        self.assertEqual(self.client.command_count(), 242)
        self.client.xadd("xset_stream", {"f": "1"}, id="1-1")
        self.assertTrue(self.client.execute_command("XSETID", "xset_stream", "5-0"))


@unittest.skipIf(REMOTE_HOST is not None, "Local process restart test skipped in remote container mode")
class TestBleedsPersistence(unittest.TestCase):
    def test_aof_survives_sigkill_without_resurrecting_expired_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            aof_file = str(Path(tmpdir) / "bleeds.aof")
            port = find_free_port()
            proc = start_bleeds(port, aof_path=aof_file)
            try:
                client = redis.Redis(host="127.0.0.1", port=port, decode_responses=True)
                client.set("durable", "survived", ex=60)
                client.set("ephemeral", "must-expire", px=200)
                client.rpush("items", "one", "two")
                client.hset("meta", "owner", "bleeds")
                client.close()
                proc.send_signal(signal.SIGKILL)
                proc.wait(timeout=2.0)
            finally:
                if proc.poll() is None:
                    proc.kill()

            # Wait past ephemeral TTL before restarting
            time.sleep(0.35)

            port2 = find_free_port()
            proc2 = start_bleeds(port2, aof_path=aof_file)
            try:
                client2 = redis.Redis(host="127.0.0.1", port=port2, decode_responses=True)
                self.assertEqual(client2.get("durable"), "survived")
                self.assertGreater(client2.ttl("durable"), 0)
                self.assertIsNone(client2.get("ephemeral"))
                self.assertEqual(client2.lrange("items", 0, -1), ["one", "two"])
                self.assertEqual(client2.hget("meta", "owner"), "bleeds")
                client2.close()
            finally:
                proc2.terminate()
                proc2.wait(timeout=2.0)


if __name__ == "__main__":
    unittest.main()
