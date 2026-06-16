#!/usr/bin/env python3
"""
Local server cho Transcript Cleaner.
- Serve index.html (qua http://localhost → tránh origin 'null' của file://)
- Proxy POST /api/chat → GreenNode AI Platform, key được nhúng server-side (đọc từ .env)
  → trang gọi same-origin, không vướng CORS, key không lộ ra browser.

Chạy:  python3 server.py   (mặc định cổng 8000)
Mở:    http://localhost:8000
"""
import json
import os
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from functools import partial

GREENNODE_URL = "https://maas-llm-aiplatform-hcm.api.vngcloud.vn/v1/chat/completions"
ROOT = os.path.dirname(os.path.abspath(__file__))


def load_key():
    path = os.path.join(ROOT, ".env")
    key = os.environ.get("LLM_API_KEY", "")
    if not key and os.path.exists(path):
        with open(path, "r") as f:
            for line in f:
                line = line.strip()
                if line.startswith("LLM_API_KEY="):
                    key = line.split("=", 1)[1].strip().strip('"')
    return key


API_KEY = load_key()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # quiet

    def _send_json(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path.rstrip("/") != "/api/chat":
            self.send_error(404)
            return
        if not API_KEY:
            self._send_json(500, {"error": {"message": "Server thiếu LLM_API_KEY (.env)."}})
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            payload = self.rfile.read(length)
            req = urllib.request.Request(
                GREENNODE_URL,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {API_KEY}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = resp.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")
            try:
                obj = json.loads(detail)
            except Exception:
                obj = {"error": {"message": detail or str(e)}}
            self._send_json(e.code, obj)
        except Exception as e:
            self._send_json(502, {"error": {"message": f"Proxy error: {e}"}})


def main():
    import sys
    from http.server import SimpleHTTPRequestHandler

    # Cổng: arg > env PORT > 8080 (AgentBase yêu cầu 8080)
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", 8080))
    host = os.environ.get("HOST", "0.0.0.0")

    # Kết hợp: static file server + /api/chat proxy + /health
    class Combined(Handler, SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path.rstrip("/") == "/health":
                self._send_json(200, {"status": "ok"})
                return
            SimpleHTTPRequestHandler.do_GET(self)

    handler = partial(Combined, directory=ROOT)
    httpd = ThreadingHTTPServer((host, port), handler)
    masked = (API_KEY[:6] + "…") if API_KEY else "(MISSING!)"
    print(f"Transcript Cleaner đang chạy:  http://{host}:{port}")
    print(f"GreenNode key: {masked}")
    print("Nhấn Ctrl+C để dừng.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng.")


if __name__ == "__main__":
    main()
