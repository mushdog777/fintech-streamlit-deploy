"""
mock_sec_server.py
SEC EDGAR의 실제 정책(초당 10건 초과 시 429, User-Agent 헤더 누락 시 403)을
그대로 재현한 로컬 모의 서버. 샌드박스 네트워크에서 sec.gov에 직접 접근할
수 없으므로, 동일 정책을 가진 로컬 서버를 대상으로 트래픽 제어 로직을 검증한다.
"""

import time
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_lock = threading.Lock()
_window_start = time.time()
_window_count = 0
WINDOW_SEC = 1.0
LIMIT_PER_WINDOW = 10  # SEC 실제 한도


class MockSECHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # 콘솔 노이즈 방지

    def do_GET(self):
        global _window_start, _window_count

        ua = self.headers.get("User-Agent")
        if not ua:
            self.send_response(403)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"error":"Forbidden: User-Agent header required"}')
            return

        with _lock:
            now = time.time()
            if now - _window_start >= WINDOW_SEC:
                _window_start = now
                _window_count = 0
            _window_count += 1
            over_limit = _window_count > LIMIT_PER_WINDOW

        if over_limit:
            self.send_response(429)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"error":"Too Many Requests"}')
            return

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(f'{{"status":"ok","servedAt":{time.time()}}}'.encode())


def run(port=8532):
    server = ThreadingHTTPServer(("127.0.0.1", port), MockSECHandler)
    print(f"mock SEC server (python) listening on :{port}")
    server.serve_forever()


if __name__ == "__main__":
    run()
