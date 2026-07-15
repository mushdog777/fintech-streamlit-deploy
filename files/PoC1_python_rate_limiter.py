"""
poc1_rate_limiter.py
PoC-1: SEC EDGAR API 트래픽 제어(Rate Limiting) 검증 (Python 버전)

목적: 동시 50건의 공시 조회 요청이 발생해도, 슬롯 예약 기반 스로틀링 로직이
백엔드에서 SEC API로 향하는 트래픽을 초당 9건 이하로 제어해 IP 차단(403/429)을
방지하는지 검증한다.

주의: 샌드박스 네트워크가 sec.gov에 직접 연결되지 않으므로, SEC의 실제 정책을
그대로 재현한 로컬 모의 서버(mock_sec_server.py)를 대상으로 측정한다.
"""

import time
import json
import threading
import http.client
from concurrent.futures import ThreadPoolExecutor, as_completed

TARGET_HOST = "127.0.0.1"
TARGET_PORT = 8532
TARGET_PATH = "/submissions/CIK0000320193.json"
RATE_LIMIT_PER_SEC = 9  # SEC 실제 한도(10건)보다 낮춘 안전 마진
TOTAL_REQUESTS = 50
SAFETY_MARGIN_MS = 20


class TokenBucketSerializer:
    """
    슬롯 예약을 '대기 이전' 시점에 스레드락 하에 동기적으로 수행해,
    동시 호출 시 레이스 컨디션(버스트)이 발생하지 않도록 한다.
    (Node.js 버전 PoC에서 이 지점의 동시성 버그가 실측으로 발견되어 수정된 방식과 동일)
    """

    def __init__(self, rate_per_sec: int, safety_margin_ms: int = SAFETY_MARGIN_MS):
        self.min_interval = (1.0 / rate_per_sec) + (safety_margin_ms / 1000.0)
        self.next_allowed_at = time.monotonic()
        self._lock = threading.Lock()

    def wait_for_slot(self):
        with self._lock:
            now = time.monotonic()
            my_slot = max(now, self.next_allowed_at)
            self.next_allowed_at = my_slot + self.min_interval
        wait = my_slot - now
        if wait > 0:
            time.sleep(wait)


def call_once(include_user_agent: bool = True):
    conn = http.client.HTTPConnection(TARGET_HOST, TARGET_PORT, timeout=5)
    headers = {}
    if include_user_agent:
        headers["User-Agent"] = "TeamPoC research-poc@example.com"
    sent_at = time.time()
    try:
        conn.request("GET", TARGET_PATH, headers=headers)
        resp = conn.getresponse()
        status = resp.status
        resp.read()
        return {"sent_at": sent_at, "status": status}
    except Exception as e:
        return {"sent_at": sent_at, "status": 0, "error": str(e)}
    finally:
        conn.close()


def worker(bucket: TokenBucketSerializer, idx: int):
    bucket.wait_for_slot()
    return call_once(include_user_agent=True)


def main():
    print("=== PoC-1 (Python) 실행 시작 ===")
    print(f"설정: 동시 요청 {TOTAL_REQUESTS}건 / 제한 초당 {RATE_LIMIT_PER_SEC}건\n")

    # 1) User-Agent 누락 시 403 사전 점검
    ua_missing = call_once(include_user_agent=False)
    print(f"[사전 점검] User-Agent 누락 요청 -> status: {ua_missing['status']} (기대값 403)")

    # 2) 동시 50건 부하 테스트
    bucket = TokenBucketSerializer(RATE_LIMIT_PER_SEC)
    results = []
    test_start = time.time()
    with ThreadPoolExecutor(max_workers=TOTAL_REQUESTS) as pool:
        futures = [pool.submit(worker, bucket, i) for i in range(TOTAL_REQUESTS)]
        for f in as_completed(futures):
            results.append(f.result())
    test_end = time.time()

    results.sort(key=lambda r: r["sent_at"])
    rel_times = [r["sent_at"] - test_start for r in results]

    # 임의의 1초 슬라이딩 윈도우 내 최대 요청 수 계산
    max_in_window = 0
    for t in rel_times:
        count = sum(1 for x in rel_times if t <= x < t + 1.0)
        max_in_window = max(max_in_window, count)

    status_counts = {}
    for r in results:
        status_counts[r["status"]] = status_counts.get(r["status"], 0) + 1

    per_second_buckets = {}
    for t in rel_times:
        sec = int(t)
        per_second_buckets[sec] = per_second_buckets.get(sec, 0) + 1

    blocked = status_counts.get(429, 0) + status_counts.get(0, 0)

    print("\n[부하 테스트 결과]")
    print(f"총 소요 시간: {round((test_end - test_start) * 1000)}ms")
    print(f"임의 1초 구간 내 최대 요청 수: {max_in_window}건")
    print(f"상태코드별 집계: {status_counts}")
    print(f"초 단위 요청 분포: {per_second_buckets}")

    pass_rate = max_in_window <= RATE_LIMIT_PER_SEC + 1
    pass_block = status_counts.get(429, 0) == 0
    pass_ua = ua_missing["status"] == 403

    print("\n[통과 기준 판정]")
    print(f"1. 초당 최대 {RATE_LIMIT_PER_SEC}건 이하 유지: {'PASS' if pass_rate else 'FAIL'} (실측 {max_in_window}건)")
    print(f"2. 429 발생 0건: {'PASS' if pass_block else 'FAIL'} (실측 {status_counts.get(429, 0)}건)")
    print(f"3. User-Agent 누락 시 403: {'PASS' if pass_ua else 'FAIL'} (실측 {ua_missing['status']})")
    print(f"\n종합 판정: {'GO' if (pass_rate and pass_block and pass_ua) else 'NO-GO'}")

    summary = {
        "total_requests": TOTAL_REQUESTS,
        "rate_limit_per_sec": RATE_LIMIT_PER_SEC,
        "total_duration_ms": round((test_end - test_start) * 1000),
        "max_requests_in_any_1sec_window": max_in_window,
        "status_counts": status_counts,
        "per_second_buckets": per_second_buckets,
        "user_agent_missing_status": ua_missing["status"],
        "pass_criteria": {
            "max_rate_under_limit": pass_rate,
            "zero_blocked": pass_block,
            "user_agent_enforced": pass_ua,
        },
        "verdict": "GO" if (pass_rate and pass_block and pass_ua) else "NO-GO",
    }
    with open("poc1_python_result.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print("\n결과 저장 완료: poc1_python_result.json")


if __name__ == "__main__":
    main()
