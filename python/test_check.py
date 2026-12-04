"""Offline tests: python3 -m unittest discover -s python"""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import check as c


class Mock(BaseHTTPRequestHandler):
    """A tiny JSON-RPC server: the method name picks the reply."""

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        m = req["method"]
        if m == "getSlot":
            code, body = 200, {"jsonrpc": "2.0", "id": 1, "result": 123}
        elif m == "limited":
            code, body = 429, {"error": "Too many requests"}
        elif m == "paid":
            code, body = 200, {"jsonrpc": "2.0", "id": 1, "error": {"code": -1, "message": "available for paid plans only"}}
        elif m == "key":
            code, body = 200, {"jsonrpc": "2.0", "id": 1, "result": self.headers.get("x-api-key")}
        else:
            code, body = 401, {"error": "Unauthorized"}
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Mock)
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_classify(self):
        self.assertEqual(c.classify(429), "rate-limited")
        self.assertEqual(c.classify(200, "Too many requests for a specific RPC call"), "rate-limited")
        self.assertEqual(c.classify(403), "blocked")
        self.assertEqual(c.classify(401, "Unauthorized"), "blocked")
        self.assertEqual(c.classify(200, "Method 'getProgramAccounts' is available for paid plans only"), "not-allowed")
        self.assertEqual(c.classify(200, "Too many accounts requested"), "not-allowed")
        self.assertEqual(c.classify(None, "timed out"), "unreachable")
        self.assertEqual(c.classify(500, "boom"), "error")

    def test_resolve_header_query_and_missing_key(self):
        ep = {"http": "https://a.example", "ws": "wss://a.example", "auth": {"type": "header", "name": "x-api-key", "env": "K"}}
        self.assertIsNone(c.resolve(ep, {}))
        self.assertEqual(c.resolve(ep, {"K": "s"}), ("https://a.example", "wss://a.example", {"x-api-key": "s"}))
        ep = {"http": "https://b.example/", "ws": "wss://b.example/", "auth": {"type": "query", "name": "api-key", "env": "K"}}
        self.assertEqual(c.resolve(ep, {"K": "s"}), ("https://b.example/?api-key=s", "wss://b.example/?api-key=s", {}))
        self.assertEqual(c.resolve({"http": "https://c", "auth": None}, {}), ("https://c", None, {}))

    def test_redact_hides_keys_but_not_the_shared_free_key(self):
        self.assertEqual(c.redact("https://x.example/?api-key=secret"), "https://x.example/?api-key=***")
        self.assertEqual(c.redact("https://x.example/?api_key=FREE"), "https://x.example/?api_key=FREE")
        self.assertEqual(c.redact("https://x.example"), "https://x.example")

    def test_ws_frames_roundtrip(self):
        for n in (0, 5, 125, 126, 300, 70000):
            payload = bytes(range(256)) * (n // 256) + bytes(range(n % 256))
            frame = c.encode_frame(payload, 0x1, b"\x01\x02\x03\x04")
            self.assertEqual(c.decode_frame(frame), (0x1, payload, len(frame)))
            self.assertIsNone(c.decode_frame(frame[:-1]) if n else None)

    def test_server_frame_unmasked(self):
        self.assertEqual(c.decode_frame(b"\x81\x02hi" + b"rest"), (0x1, b"hi", 4))

    def test_median(self):
        self.assertEqual(c.median([3, 1, 2]), 2)
        self.assertEqual(c.median([4, 1, 2, 3]), 2.5)
        self.assertIsNone(c.median([]))

    def test_apply_slot_lag_per_network(self):
        rs = [{"status": "ok", "network": "mainnet"}, {"status": "ok", "network": "mainnet"},
              {"status": "blocked", "network": "mainnet"}, {"status": "ok", "network": "devnet"}]
        c.apply_slot_lag(rs, [100, 97, 5000])
        self.assertEqual([r.get("slot_lag") for r in rs], [0, 3, None, 0])

    def test_rpc_against_mock(self):
        self.assertEqual(c.rpc(self.url, "getSlot")[0], 123)
        self.assertEqual(c.rpc(self.url, "key", [], {"x-api-key": "abc"})[0], "abc")
        for method, kind in (("limited", "rate-limited"), ("paid", "not-allowed"), ("nope", "blocked")):
            with self.assertRaises(c.RpcError) as e:
                c.rpc(self.url, method)
            self.assertEqual(e.exception.kind, kind)

    def test_unreachable(self):
        with self.assertRaises(c.RpcError) as e:
            c.rpc("http://127.0.0.1:9/", "getSlot", timeout=2)
        self.assertEqual(e.exception.kind, "unreachable")

    def test_needs_key_skips_network(self):
        r = c.check_endpoint({"id": "x", "name": "x", "network": "mainnet", "http": "https://x",
                              "auth": {"type": "header", "name": "x-api-key", "env": "NO_SUCH_KEY_SET"}})
        self.assertEqual(r["status"], "needs-key")

    def test_markdown_table(self):
        r = {"http": "https://x.example/?api-key=s", "network": "mainnet", "status": "ok", "latency_ms": 50,
             "slot_lag": 0, "ws": "ok", "ws_ms": 300, "methods": {"getProgramAccounts": "blocked"}, "version": "4.4.2"}
        md = c.to_markdown([r], "2026-12-04 06:00 UTC")
        self.assertIn("| `https://x.example/?api-key=***` | mainnet | up | 50 | 0 | yes (300 ms) | blocked |", md)
        self.assertEqual(md.count("\n|"), 3)

    def test_endpoints_file_is_valid(self):
        eps = c.load_endpoints()
        self.assertEqual(len({e["id"] for e in eps}), len(eps))
        for e in eps:
            self.assertIn(e["network"], ("mainnet", "devnet", "testnet"))
            self.assertTrue(e["http"].startswith("https://"))
            self.assertTrue(e["ws"] is None or e["ws"].startswith("wss://"))


if __name__ == "__main__":
    unittest.main()
