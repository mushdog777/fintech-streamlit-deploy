"""
services/edgar_search.py
SEC EDGAR 공시 검색/조회 서비스.

PoC-1(files/PoC1_python_rate_limiter.py)에서 검증된 슬롯 예약(TokenBucketSerializer)
방식을 참고해 독립적으로 재구현했다 (PoC 코드 import/수정 금지 원칙).
PoC-1은 샌드박스 제약으로 로컬 mock 서버 대상 검증만 했으나, 이 서비스는 실제
data.sec.gov / www.sec.gov 엔드포인트를 직접 호출한다.
"""

import json
import threading
import time
import urllib.error
import urllib.request

USER_AGENT = "sec-analyzer-poc quickandfast50@gmail.com"  # SEC 정책상 연락처 포함 필수
RATE_LIMIT_PER_SEC = 9  # PoC-1 기준값 (SEC 실제 한도 10건보다 낮춘 안전 마진)
SAFETY_MARGIN_MS = 20  # PoC-1 기준값
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"


class EdgarError(Exception):
    """SEC EDGAR 요청 실패를 화면 레이어에 전달하기 위한 예외."""


class _SlotReservation:
    """PoC-1의 락 기반 슬롯 예약과 동일한 방식으로 재구현한 스로틀러."""

    def __init__(self, rate_per_sec: int = RATE_LIMIT_PER_SEC, safety_margin_ms: int = SAFETY_MARGIN_MS):
        self._min_interval = (1.0 / rate_per_sec) + (safety_margin_ms / 1000.0)
        self._next_allowed_at = time.monotonic()
        self._lock = threading.Lock()

    def wait_for_slot(self):
        with self._lock:
            now = time.monotonic()
            my_slot = max(now, self._next_allowed_at)
            self._next_allowed_at = my_slot + self._min_interval
        wait = my_slot - now
        if wait > 0:
            time.sleep(wait)


_bucket = _SlotReservation()
_ticker_cache: list[dict] | None = None
_ticker_cache_lock = threading.Lock()


def _get_json(url: str) -> dict:
    _bucket.wait_for_slot()
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise EdgarError(f"SEC EDGAR 요청 실패: HTTP {e.code}") from e
    except urllib.error.URLError as e:
        raise EdgarError(f"SEC EDGAR 연결 실패: {e.reason}") from e


def _load_ticker_map() -> list[dict]:
    global _ticker_cache
    with _ticker_cache_lock:
        if _ticker_cache is None:
            raw = _get_json(TICKERS_URL)
            _ticker_cache = list(raw.values())  # [{cik_str, ticker, title}, ...]
        return _ticker_cache


def search_company(query: str, limit: int = 10) -> list[dict]:
    """기업명 또는 티커로 검색해 [{cik, ticker, title}] 목록을 반환한다."""
    query = query.strip().upper()
    if not query:
        return []
    results = []
    for entry in _load_ticker_map():
        if query == entry["ticker"].upper() or query in entry["title"].upper():
            results.append({
                "cik": str(entry["cik_str"]).zfill(10),
                "ticker": entry["ticker"],
                "title": entry["title"],
            })
        if len(results) >= limit:
            break
    return results


def get_filings(cik: str, limit: int = 20) -> list[dict]:
    """CIK로 최근 공시 목록을 조회한다."""
    cik = str(cik).zfill(10)
    data = _get_json(f"https://data.sec.gov/submissions/CIK{cik}.json")
    recent = data.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    dates = recent.get("filingDate", [])
    accessions = recent.get("accessionNumber", [])
    primary_docs = recent.get("primaryDocument", [])

    filings = []
    for i in range(min(limit, len(forms))):
        acc_no_dashless = accessions[i].replace("-", "")
        filings.append({
            "form": forms[i],
            "filing_date": dates[i],
            "accession_number": accessions[i],
            "primary_document": primary_docs[i],
            "document_url": (
                f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
                f"{acc_no_dashless}/{primary_docs[i]}"
            ),
        })
    return filings


def get_filing_text(document_url: str, max_chars: int = 5000) -> str:
    """공시 상세 화면 미리보기용으로 문서 내용 앞부분을 가져온다."""
    _bucket.wait_for_slot()
    req = urllib.request.Request(document_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read(max_chars + 1)
            text = raw.decode("utf-8", errors="replace")
            return text[:max_chars]
    except urllib.error.HTTPError as e:
        raise EdgarError(f"공시 문서 요청 실패: HTTP {e.code}") from e
    except urllib.error.URLError as e:
        raise EdgarError(f"공시 문서 연결 실패: {e.reason}") from e
