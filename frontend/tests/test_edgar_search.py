"""
실제 SEC EDGAR API를 호출하는 테스트 (더미데이터 없음).
네트워크 연결이 필요하다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services import edgar_search


def test_search_company_by_ticker_finds_apple():
    results = edgar_search.search_company("AAPL")
    assert any(r["ticker"] == "AAPL" and r["title"].upper().startswith("APPLE") for r in results), results


def test_search_company_by_name_finds_apple():
    results = edgar_search.search_company("Apple Inc")
    assert any(r["ticker"] == "AAPL" for r in results), results


def test_search_company_empty_query_returns_empty():
    assert edgar_search.search_company("") == []


def test_get_filings_returns_real_apple_filings():
    results = edgar_search.search_company("AAPL")
    cik = results[0]["cik"]
    filings = edgar_search.get_filings(cik, limit=5)
    assert len(filings) == 5
    for f in filings:
        assert f["form"]
        assert f["filing_date"]
        assert f["document_url"].startswith("https://www.sec.gov/Archives/edgar/data/")


def test_get_filing_text_returns_nonempty_preview():
    results = edgar_search.search_company("AAPL")
    cik = results[0]["cik"]
    filings = edgar_search.get_filings(cik, limit=1)
    text = edgar_search.get_filing_text(filings[0]["document_url"], max_chars=500)
    assert len(text) > 0


def test_invalid_cik_raises_edgar_error():
    try:
        edgar_search.get_filings("0000000000")
    except edgar_search.EdgarError:
        return
    raise AssertionError("EdgarError가 발생해야 한다")


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS: {t.__name__}")
    print(f"\n총 {len(tests)}개 테스트 통과")
