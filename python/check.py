#!/usr/bin/env python3
"""Solana RPC endpoint checker: latency, slot lag, WebSocket and method support.

Standard library only (Python 3.9+).

  python3 python/check.py                       # every mainnet endpoint in endpoints.json
  python3 python/check.py --network all         # mainnet, devnet and testnet
  python3 python/check.py --url https://...     # your own endpoint(s)
  python3 python/check.py --markdown RESULTS.md # write the results table

Endpoints that need a key are checked only when their key is set, for example NLN_API_KEY.
"""
from __future__ import annotations

import argparse
import base64
import http.client
import json
import os
import socket
import ssl
import statistics
import struct
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = "solana-rpc-endpoints/1.0"
TIMEOUT = 15

# Probes for the methods that free endpoints most often block or limit.
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
SMALL_MINT = "7xeCGuvvBwYNU3ybpzLvmMM89qzzfdt2EgDKE79Wpump"  # a Token-2022 mint with a few hundred holders

METHODS = {
    "getProgramAccounts": ("getProgramAccounts", [TOKEN_2022, {
        "encoding": "base64", "dataSlice": {"offset": 0, "length": 0},
        "filters": [{"memcmp": {"offset": 0, "bytes": SMALL_MINT}}]}]),
    "getTokenLargestAccounts": ("getTokenLargestAccounts", [USDC]),
    "getSignaturesForAddress": ("getSignaturesForAddress", [TOKEN_PROGRAM, {"limit": 1}]),
    "getRecentPrioritizationFees": ("getRecentPrioritizationFees", [[TOKEN_PROGRAM]]),
}
MAINNET_ONLY = {"getProgramAccounts", "getTokenLargestAccounts"}


# ---------------------------------------------------------------- endpoints

def load_endpoints(path: Path = ROOT / "endpoints.json") -> list[dict]:
    return json.loads(path.read_text())["endpoints"]


def resolve(ep: dict, env: dict | None = None) -> tuple[str, str | None, dict] | None:
    """Return (http_url, ws_url, headers) with the key applied, or None if the key is missing."""
    env = os.environ if env is None else env
    auth = ep.get("auth")
    http, ws, headers = ep["http"], ep.get("ws"), {}
    if not auth:
        return http, ws, headers
    key = env.get(auth["env"])
    if not key:
        return None
    if auth["type"] == "header":
        headers[auth["name"]] = key
    elif auth["type"] == "query":
        http = add_query(http, auth["name"], key)
        ws = add_query(ws, auth["name"], key) if ws else None
    return http, ws, headers


def add_query(url: str, name: str, value: str) -> str:
    parts = urllib.parse.urlsplit(url)
    q = urllib.parse.parse_qsl(parts.query) + [(name, value)]
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(q)))


def redact(url: str) -> str:
    """Hide keys in URLs before printing them."""
    parts = urllib.parse.urlsplit(url)
    q = [(k, "***" if k.lower() in ("api-key", "api_key", "apikey", "key", "token") and v != "FREE" else v)
         for k, v in urllib.parse.parse_qsl(parts.query)]
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(q, safe="*")))


# ---------------------------------------------------------------- JSON-RPC

class RpcError(Exception):
    def __init__(self, kind: str, detail: str):
        super().__init__(f"{kind}: {detail}")
        self.kind, self.detail = kind, detail


def classify(status: int | None, body: str = "") -> str:
    """Name the failure the way a developer would describe it."""
    b = body.lower()
    if status == 429 or "too many requests" in b or "rate limit" in b:
        return "rate-limited"
    if status in (401, 403) or "unauthorized" in b or "api key" in b or "forbidden" in b:
        return "blocked"
    if "paid plan" in b or "upgrade" in b or "not available" in b or "disabled" in b or "not supported" in b \
            or "method not found" in b or "too many accounts" in b or "excluded from account secondary indexes" in b:
        return "not-allowed"
    if status is None:
        return "unreachable"
    return "error"


_local = threading.local()


def _conn(u: urllib.parse.SplitResult, timeout: float) -> http.client.HTTPConnection:
    """One kept-alive connection per host and thread, like a real client, so latency excludes the TLS handshake."""
    pool = getattr(_local, "pool", None) or {}
    _local.pool = pool
    key = (u.scheme, u.hostname, u.port)
    c = pool.get(key)
    if c is None:
        cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
        c = pool[key] = cls(u.hostname, u.port, timeout=timeout)
    c.timeout = timeout
    return c


def rpc(url: str, method: str, params: list | None = None, headers: dict | None = None,
        timeout: float = TIMEOUT) -> tuple[object, float]:
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []}).encode()
    u = urllib.parse.urlsplit(url)
    path = (u.path or "/") + (f"?{u.query}" if u.query else "")
    hdrs = {"Content-Type": "application/json", "User-Agent": USER_AGENT, **(headers or {})}
    for attempt in (1, 2):  # a kept-alive socket the server already closed gets one fresh retry
        c = _conn(u, timeout)
        t0 = time.perf_counter()
        try:
            c.request("POST", path, body, hdrs)
            resp = c.getresponse()
            raw = resp.read().decode("utf-8", "replace")
            break
        except (http.client.RemoteDisconnected, http.client.CannotSendRequest, BrokenPipeError,
                ConnectionResetError) as e:
            c.close()
            _local.pool.pop((u.scheme, u.hostname, u.port), None)
            if attempt == 2:
                raise RpcError("unreachable", str(e)[:200]) from None
        except (OSError, ssl.SSLError, http.client.HTTPException) as e:
            c.close()
            _local.pool.pop((u.scheme, u.hostname, u.port), None)
            raise RpcError("unreachable", str(e)[:200]) from None
    ms = (time.perf_counter() - t0) * 1000
    if resp.status >= 400:
        raise RpcError(classify(resp.status, raw[:300]), f"HTTP {resp.status} {raw[:300].strip()}")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise RpcError("error", f"not JSON: {raw[:120]}") from None
    if "error" in data:
        err = data["error"]
        msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        raise RpcError(classify(200, msg), msg[:200])
    return data.get("result"), ms


# ---------------------------------------------------------------- WebSocket (minimal RFC 6455 client)

def encode_frame(payload: bytes, opcode: int = 0x1, mask: bytes | None = None) -> bytes:
    """A single masked client frame."""
    mask = mask if mask is not None else os.urandom(4)
    head = bytes([0x80 | opcode])
    n = len(payload)
    if n < 126:
        head += bytes([0x80 | n])
    elif n < 1 << 16:
        head += bytes([0x80 | 126]) + struct.pack("!H", n)
    else:
        head += bytes([0x80 | 127]) + struct.pack("!Q", n)
    return head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


def decode_frame(buf: bytes) -> tuple[int, bytes, int] | None:
    """Parse one frame from buf. Return (opcode, payload, bytes_used) or None if incomplete."""
    if len(buf) < 2:
        return None
    opcode, b1 = buf[0] & 0x0F, buf[1]
    masked, n, i = b1 & 0x80, b1 & 0x7F, 2
    if n == 126:
        if len(buf) < 4:
            return None
        n, i = struct.unpack("!H", buf[2:4])[0], 4
    elif n == 127:
        if len(buf) < 10:
            return None
        n, i = struct.unpack("!Q", buf[2:10])[0], 10
    key = b""
    if masked:
        if len(buf) < i + 4:
            return None
        key, i = buf[i:i + 4], i + 4
    if len(buf) < i + n:
        return None
    data = buf[i:i + n]
    if masked:
        data = bytes(b ^ key[j % 4] for j, b in enumerate(data))
    return opcode, data, i + n


def ws_first_slot(url: str, headers: dict | None = None, timeout: float = 10) -> float:
    """Connect, send slotSubscribe, return ms until the first slotNotification."""
    u = urllib.parse.urlsplit(url)
    port = u.port or (443 if u.scheme == "wss" else 80)
    t0 = time.perf_counter()
    try:
        sock = socket.create_connection((u.hostname, port), timeout=timeout)
        if u.scheme == "wss":
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
        key = base64.b64encode(os.urandom(16)).decode()
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        lines = [f"GET {path} HTTP/1.1", f"Host: {u.hostname}", "Upgrade: websocket", "Connection: Upgrade",
                 f"Sec-WebSocket-Key: {key}", "Sec-WebSocket-Version: 13", f"User-Agent: {USER_AGENT}"]
        lines += [f"{k}: {v}" for k, v in (headers or {}).items()]
        sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                raise RpcError("unreachable", "connection closed during handshake")
            buf += chunk
        head, buf = buf.split(b"\r\n\r\n", 1)
        status = head.split(b"\r\n", 1)[0].decode("latin-1")
        if " 101 " not in status + " ":
            code = int(status.split()[1]) if len(status.split()) > 1 and status.split()[1].isdigit() else None
            raise RpcError(classify(code, status), status)
        sock.sendall(encode_frame(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "slotSubscribe"}).encode()))
        while time.perf_counter() - t0 < timeout:
            frame = decode_frame(buf)
            if frame is None:
                chunk = sock.recv(65536)
                if not chunk:
                    raise RpcError("unreachable", "connection closed")
                buf += chunk
                continue
            opcode, data, used = frame
            buf = buf[used:]
            if opcode == 0x9:
                sock.sendall(encode_frame(data, 0xA))
            elif opcode == 0x8:
                raise RpcError("error", "server closed the connection")
            elif opcode == 0x1:
                msg = json.loads(data)
                if "error" in msg:
                    raise RpcError(classify(200, str(msg["error"])), str(msg["error"])[:200])
                if msg.get("method") == "slotNotification":
                    return (time.perf_counter() - t0) * 1000
        raise RpcError("error", "no slot notification within timeout")
    except (OSError, ssl.SSLError) as e:
        raise RpcError("unreachable", str(e)[:200]) from None
    finally:
        try:
            sock.sendall(encode_frame(b"", 0x8))
            sock.close()
        except Exception:
            pass


# ---------------------------------------------------------------- checks

def median(xs: list[float]) -> float | None:
    return statistics.median(xs) if xs else None


def check_endpoint(ep: dict, samples: int = 5, do_ws: bool = True) -> dict:
    r = {"id": ep["id"], "name": ep["name"], "network": ep["network"], "http": ep["http"], "status": "ok",
         "error": None, "latency_ms": None, "min_ms": None, "version": None, "health": None, "slot": None,
         "ws_ms": None, "ws": None, "methods": {}}
    res = resolve(ep)
    if res is None:
        r["status"] = "needs-key"
        r["error"] = f"set {ep['auth']['env']} to check"
        return r
    http, ws, headers = res
    times = []
    for _ in range(samples):
        try:
            slot, ms = rpc(http, "getSlot", [{"commitment": "confirmed"}], headers)
            times.append(ms)
            r["slot"] = slot
        except RpcError as e:
            r["status"], r["error"] = e.kind, e.detail
            return r
        time.sleep(0.15)
    r["latency_ms"], r["min_ms"] = round(median(times)), round(min(times))
    for key, method in (("version", "getVersion"), ("health", "getHealth")):
        try:
            res_, _ = rpc(http, method, [], headers)
            r[key] = res_.get("solana-core") if isinstance(res_, dict) else res_
        except RpcError as e:
            r[key] = e.kind
    for name, (method, params) in METHODS.items():
        if name in MAINNET_ONLY and ep["network"] != "mainnet":
            continue
        try:
            rpc(http, method, params, headers, timeout=30)
            r["methods"][name] = "ok"
        except RpcError as e:
            r["methods"][name] = e.kind
            r.setdefault("details", {})[name] = e.detail
        time.sleep(0.15)
    if do_ws:
        if not ws:
            r["ws"] = "none"
        else:
            try:
                r["ws_ms"] = round(ws_first_slot(ws, headers))
                r["ws"] = "ok"
            except RpcError as e:
                r["ws"] = e.kind
                r.setdefault("details", {})["ws"] = e.detail
    return r


def apply_slot_lag(results: list[dict], slots: list[int | None]) -> None:
    """slots[i] is the processed slot of the i-th live result, read at the same moment.
    Lag is how far each endpoint is behind the highest slot on its network."""
    live = [r for r in results if r["status"] == "ok"]
    for net in {r["network"] for r in live}:
        same = [(r, s) for r, s in zip(live, slots) if r["network"] == net and s is not None]
        top = max((s for _, s in same), default=None)
        for r, s in same:
            r["slot_lag"] = top - s


def current_slots(endpoints: list[dict]) -> list[int | None]:
    def now(ep):
        res = resolve(ep)
        try:
            return rpc(res[0], "getSlot", [{"commitment": "processed"}], res[2])[0]
        except (RpcError, TypeError):
            return None

    with ThreadPoolExecutor(max_workers=max(1, len(endpoints))) as pool:
        return list(pool.map(now, endpoints))


def run(endpoints: list[dict], samples: int, do_ws: bool) -> list[dict]:
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda ep: check_endpoint(ep, samples, do_ws), endpoints))
    live = [ep for ep, r in zip(endpoints, results) if r["status"] == "ok"]
    apply_slot_lag(results, current_slots(live))
    return results


# ---------------------------------------------------------------- output

def mark(v: str | None) -> str:
    return {"ok": "yes", None: "-", "none": "-"}.get(v, v)


def to_markdown(results: list[dict], when: str) -> str:
    cols = ["Endpoint", "Network", "Status", "Median ms", "Slot lag", "WebSocket", *METHODS.keys(), "Version"]
    out = [f"Measured {when} from one machine. Latency depends on where you run it, so run the checker yourself.", "",
           "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in results:
        ws = f"yes ({r['ws_ms']} ms)" if r.get("ws") == "ok" else mark(r.get("ws"))
        row = [f"`{redact(r['http'])}`", r["network"], r["status"] if r["status"] != "ok" else "up",
               str(r["latency_ms"] or "-"), str(r.get("slot_lag", "-")), ws,
               *[mark(r["methods"].get(m)) for m in METHODS], str(r["version"] or "-")]
        out.append("| " + " | ".join(row) + " |")
    return "\n".join(out) + "\n"


def to_text(results: list[dict]) -> str:
    lines = []
    for r in results:
        if r["status"] != "ok":
            lines.append(f"{r['status']:<12} {redact(r['http'])}  {r['error'] or ''}")
            continue
        m = " ".join(f"{k}={mark(v)}" for k, v in r["methods"].items())
        ws = f"{r['ws_ms']}ms" if r.get("ws") == "ok" else mark(r.get("ws"))
        lines.append(f"{'up':<12} {redact(r['http'])}\n"
                     f"             median {r['latency_ms']} ms, min {r['min_ms']} ms, slot lag {r.get('slot_lag', '-')},"
                     f" ws {ws}, v{r['version']}\n             {m}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--network", default="mainnet", choices=["mainnet", "devnet", "testnet", "all"])
    p.add_argument("--url", action="append", help="check this HTTP endpoint instead (repeatable)")
    p.add_argument("--ws", help="WebSocket URL for --url (single endpoint)")
    p.add_argument("--samples", type=int, default=5, help="getSlot calls for the latency median (default 5)")
    p.add_argument("--no-ws", action="store_true", help="skip the WebSocket check")
    p.add_argument("--json", action="store_true", help="print JSON")
    p.add_argument("--markdown", metavar="FILE", help="write a Markdown table to FILE")
    a = p.parse_args(argv)

    if a.url:
        eps = [{"id": f"url{i}", "name": u, "network": "mainnet", "http": u, "ws": a.ws if len(a.url) == 1 else None,
                "auth": None} for i, u in enumerate(a.url)]
    else:
        eps = [e for e in load_endpoints() if a.network == "all" or e["network"] == a.network]
    results = run(eps, a.samples, not a.no_ws)
    when = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if a.markdown:
        Path(a.markdown).write_text(to_markdown(results, when))
    print(json.dumps(results, indent=2) if a.json else to_text(results))
    return 0 if any(r["status"] == "ok" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
