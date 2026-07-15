"""
4단계: 통합 테스트 — 검색 -> 상세 -> 13F 전체 플로우를 실제 데이터로 확인하고,
에러 상황(잘못된 CIK, 존재하지 않는 검색어, 정보 테이블 없는 accession)이
예외로 정직하게 드러나는지 확인한다. app.py는 이 예외들을 st.error로 보여준다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services import edgar_search, thirteenf_parser


def test_full_flow_search_to_filing_detail_real_data():
    matches = edgar_search.search_company("AAPL")
    assert matches
    cik = matches[0]["cik"]

    filings = edgar_search.get_filings(cik, limit=10)
    assert filings

    text = edgar_search.get_filing_text(filings[0]["document_url"], max_chars=1000)
    assert len(text) > 0


def test_full_flow_search_to_13f_holdings_real_data():
    matches = edgar_search.search_company("Berkshire Hathaway")
    cik = matches[0]["cik"]

    filings = edgar_search.get_filings(cik, limit=50)
    thirteenf_filings = [f for f in filings if f["form"].startswith("13F")]
    assert thirteenf_filings, "버크셔 최근 공시 중 13F가 있어야 한다"

    holdings = thirteenf_parser.get_13f_holdings(cik, thirteenf_filings[0]["accession_number"])
    assert holdings
    assert all("mapping_status" in h for h in holdings)


def test_error_handling_unknown_query_returns_empty_not_exception():
    assert edgar_search.search_company("this-company-does-not-exist-zzz") == []


def test_error_handling_invalid_cik_raises_edgar_error():
    try:
        edgar_search.get_filings("0000000001")
    except edgar_search.EdgarError:
        return
    raise AssertionError("존재하지 않는 CIK는 EdgarError를 발생시켜야 한다")


def test_error_handling_non_13f_accession_raises_thirteenf_error():
    # AAPL의 Form 4 등 일반 공시는 13F 정보 테이블이 아니므로 ThirteenFError가 나야 정직한 처리다.
    # (find_information_table_url의 크기 휴리스틱은 후보를 "찾기"만 하고, 실제로 13F
    # 스키마인지는 parse_information_table의 root tag 검증에서 걸러진다)
    matches = edgar_search.search_company("AAPL")
    cik = matches[0]["cik"]
    filings = edgar_search.get_filings(cik, limit=20)
    non_13f = next(f for f in filings if not f["form"].startswith("13F"))
    try:
        thirteenf_parser.get_13f_holdings(cik, non_13f["accession_number"])
    except thirteenf_parser.ThirteenFError:
        return
    raise AssertionError("13F가 아닌 공시는 ThirteenFError를 발생시켜야 한다")


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS: {t.__name__}")
    print(f"\n총 {len(tests)}개 테스트 통과")
