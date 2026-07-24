"""
실제 SEC Form 4(임원 지분변동) 공시를 대상으로 하는 테스트 (더미데이터 없음).
네트워크 연결이 필요하다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services import edgar_search, form4_parser

AAPL_CIK = "320193"


def _find_real_form4():
    filings = edgar_search.get_filings(AAPL_CIK, limit=40)
    return next(f for f in filings if f["form"] == "4")


def test_get_raw_xml_url_strips_xsl_render_prefix():
    url = form4_parser.get_raw_xml_url(AAPL_CIK, "0001140361-26-025622", "xslF345X06/form4.xml")
    assert url.endswith("/form4.xml")
    assert "xslF345X06" not in url


def test_parse_form4_real_filing():
    filing = _find_real_form4()
    url = form4_parser.get_raw_xml_url(AAPL_CIK, filing["accession_number"], filing["primary_document"])
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": form4_parser.USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as resp:
        xml_text = resp.read().decode("utf-8", errors="replace")

    parsed = form4_parser.parse_form4(xml_text)
    assert parsed["issuer"]["ticker"] == "AAPL"
    assert parsed["reporting_owner"]["name"]
    assert len(parsed["transactions"]) > 0
    for tx in parsed["transactions"]:
        assert tx["acquired_disposed"] in ("A", "D")


def test_summarize_totals_match_transactions():
    filing = _find_real_form4()
    parsed = form4_parser.get_form4_summary(AAPL_CIK, filing["accession_number"], filing["primary_document"])
    summary = parsed["summary"]
    expected_acquired = sum(t["shares"] or 0 for t in parsed["transactions"] if t["acquired_disposed"] == "A")
    expected_disposed = sum(t["shares"] or 0 for t in parsed["transactions"] if t["acquired_disposed"] == "D")
    assert summary["acquired_shares"] == expected_acquired
    assert summary["disposed_shares"] == expected_disposed
    assert summary["net_shares"] == expected_acquired - expected_disposed
    assert parsed["issuer"]["ticker"] in summary["text"]


def test_summarize_includes_market_vs_nonmarket_breakdown():
    filing = _find_real_form4()
    parsed = form4_parser.get_form4_summary(AAPL_CIK, filing["accession_number"], filing["primary_document"])
    summary = parsed["summary"]
    assert "interpretation" in summary and summary["interpretation"]
    assert summary["market_net_shares"] == summary["market_acquired_shares"] - summary["market_disposed_shares"]
    # 시장성 거래(P/S) 합계는 항상 전체(취득/처분) 이하여야 한다
    assert summary["market_acquired_shares"] <= summary["acquired_shares"]
    assert summary["market_disposed_shares"] <= summary["disposed_shares"]


def test_get_insider_activity_trend_real_data():
    filings = edgar_search.get_filings(AAPL_CIK, limit=100)
    rows = form4_parser.get_insider_activity_trend(AAPL_CIK, filings, limit=5)
    assert len(rows) > 0
    for r in rows:
        assert r["filing_date"]
        assert r["owner"]
        assert r["form"].split("/")[0] in ("3", "4", "5")

    text = form4_parser.summarize_trend(rows)
    assert str(len(rows)) in text


def test_summarize_trend_empty_rows():
    assert "없습니다" in form4_parser.summarize_trend([])


def test_non_form4_xml_raises_form4_error():
    # 13F 정보 테이블 XML을 Form4 파서에 넣으면 정직하게 실패해야 한다
    matches = edgar_search.search_company("Berkshire Hathaway")
    cik = matches[0]["cik"]
    filings = edgar_search.get_filings(cik, limit=50)
    thirteenf = next(f for f in filings if f["form"].startswith("13F"))

    import urllib.request
    from services import thirteenf_parser
    xml_url = thirteenf_parser.find_information_table_url(cik, thirteenf["accession_number"])
    req = urllib.request.Request(xml_url, headers={"User-Agent": form4_parser.USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as resp:
        xml_text = resp.read().decode("utf-8", errors="replace")

    try:
        form4_parser.parse_form4(xml_text)
    except form4_parser.Form4Error:
        return
    raise AssertionError("13F XML을 넣으면 Form4Error가 발생해야 한다")


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS: {t.__name__}")
    print(f"\n총 {len(tests)}개 테스트 통과")
