#!/usr/bin/env python3
"""Comprehensive live HTTP/1.1 test suite for h0-http (REST API, KV, static files, security, concurrency)."""
import concurrent.futures
import http.client
import json
import os
import subprocess
import sys
import tempfile

BIN = sys.argv[1] if len(sys.argv) > 1 else "./h0-http"


def req(port, method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        headers = {}
        if body is not None:
            data = body.encode("utf-8") if isinstance(body, str) else body
            headers["Content-Length"] = str(len(data))
        else:
            data = None
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, dict(resp.getheaders()), raw
    finally:
        conn.close()


def main():
    passed = 0

    def check(name, cond, detail=""):
        nonlocal passed
        if not cond:
            raise AssertionError(f"FAIL [{name}]: {detail}")
        passed += 1

    with tempfile.TemporaryDirectory() as www:
        with open(os.path.join(www, "index.html"), "w", encoding="utf-8") as f:
            f.write("<h1>Hello from h0-http</h1>")
        with open(os.path.join(www, "app.js"), "w", encoding="utf-8") as f:
            f.write("console.log('h0');")
        with open(os.path.join(www, "style.css"), "w", encoding="utf-8") as f:
            f.write("body{color:#ff4e7f}")

        proc = subprocess.Popen([BIN, "0", "--root", www], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            port = int(proc.stdout.readline().decode().strip())
            check("Bound port", 1 <= port <= 65535, port)

            # 1. Health & Security Headers
            st, hdrs, body = req(port, "GET", "/api/health")
            check("GET /api/health 200", st == 200, (st, body))
            check("Health JSON", json.loads(body) == {"status": "ok", "engine": "h0-http", "version": "0.1.0"}, body)
            check("X-Content-Type-Options", hdrs.get("X-Content-Type-Options") == "nosniff", hdrs)
            check("X-Frame-Options", hdrs.get("X-Frame-Options") == "DENY", hdrs)

            # 2. REST KV CRUD
            st, _, body = req(port, "GET", "/api/kv/missing")
            check("KV missing 404", st == 404, st)

            st, _, body = req(port, "PUT", "/api/kv/greeting", "hello-h0-native")
            check("KV PUT 200", st == 200 and json.loads(body) == {"ok": True, "bytes": 15}, (st, body))

            st, _, body = req(port, "GET", "/api/kv/greeting")
            check("KV GET 200", st == 200 and body == b"hello-h0-native", (st, body))

            st, _, body = req(port, "POST", "/api/kv/greeting", "updated-value")
            check("KV overwrite POST", st == 200 and json.loads(body)["bytes"] == 13, (st, body))
            st, _, body = req(port, "GET", "/api/kv/greeting")
            check("KV GET updated", st == 200 and body == b"updated-value", (st, body))

            st, _, body = req(port, "DELETE", "/api/kv/greeting")
            check("KV DELETE 200", st == 200 and json.loads(body) == {"deleted": True}, (st, body))
            st, _, _ = req(port, "GET", "/api/kv/greeting")
            check("KV gone after DELETE", st == 404, st)

            # 3. Static Files & MIME types
            st, hdrs, body = req(port, "GET", "/")
            check("Static / -> index.html", st == 200 and b"Hello from h0-http" in body, (st, body))
            check("MIME text/html", "text/html" in hdrs.get("Content-Type", ""), hdrs)

            st, hdrs, body = req(port, "GET", "/app.js")
            check("Static /app.js", st == 200 and b"console.log" in body and "javascript" in hdrs.get("Content-Type", ""), (st, hdrs))

            st, hdrs, body = req(port, "GET", "/style.css")
            check("Static /style.css", st == 200 and "text/css" in hdrs.get("Content-Type", ""), (st, hdrs))

            st, _, _ = req(port, "GET", "/does-not-exist.txt")
            check("Static 404", st == 404, st)

            # 4. Path Traversal Defense
            for evil in ("/../etc/passwd", "/%2e%2e/secret", "/%2E%2E/secret", "/sub/../../etc/hosts"):
                st, _, _ = req(port, "GET", evil)
                check(f"Traversal blocked {evil}", st == 400, st)

            # 5. Method Not Allowed
            st, _, _ = req(port, "DELETE", "/index.html")
            check("405 on static DELETE", st == 405, st)

            # 6. Metrics & Concurrency (16 concurrent clients)
            def worker(i):
                s, _, b = req(port, "GET", "/api/health")
                return s == 200 and b'"ok"' in b

            with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
                results = list(ex.map(worker, range(64)))
            check("64 concurrent requests (16 workers)", all(results), sum(results))

            st, _, body = req(port, "GET", "/api/metrics")
            m = json.loads(body)
            check("Metrics requests >= 70", st == 200 and m["requests"] >= 70 and m["uptime_ms"] >= 0, m)

        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()

    print(f"ALL {passed} NATIVE H0-HTTP TESTS PASSED (REST KV, Static MIME, Traversal Defense, 16-Client Concurrency)!")


if __name__ == "__main__":
    main()
