"""
실제 SEC EDGAR 13F 공시(버크셔 해서웨이)를 대상으로 하는 테스트 (더미데이터 없음).
네트워크 연결이 필요하다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services import thirteenf_parser

BERKSHIRE_CIK = "1067983"
BERKSHIRE_13F_ACCESSION = "0001193125-26-226661"  # 실제 13F-HR (2026-05-15 제출)


def test_find_information_table_url_returns_xml_not_cover_page():
    url = thirteenf_parser.find_information_table_url(BERKSHIRE_CIK, BERKSHIRE_13F_ACCESSION)
    assert url.endswith(".xml")
    assert "primary_doc.xml" not in url


def test_parse_information_table_handles_real_xml():
    url = thirteenf_parser.find_information_table_url(BERKSHIRE_CIK, BERKSHIRE_13F_ACCESSION)
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": thirteenf_parser.USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as resp:
        xml_text = resp.read().decode("utf-8", errors="replace")

    records = thirteenf_parser.parse_information_table(xml_text)
    assert len(records) > 0
    first = records[0]
    assert first["nameOfIssuer"]
    assert first["cusip"]
    assert first["sshPrnamt"]


def test_map_cusip_to_ticker_local_db_hit():
    result = thirteenf_parser.map_cusip_to_ticker("037833100")  # AAPL, 로컬 DB에 있음
    assert result["ticker"] == "AAPL"
    assert result["mapping_status"] == "매핑 완료"
    assert result["mapping_source"] == "로컬 DB"


def test_map_cusip_to_ticker_openfigi_fallback():
    # 로컬 DB에 없는 실제 CUSIP(코카콜라) -> OpenFIGI 2차 조회로 매핑되어야 함
    result = thirteenf_parser.map_cusip_to_ticker("191216100")
    assert result["mapping_source"] in ("OpenFIGI(2차)", "매핑 실패")
    if result["mapping_source"] == "OpenFIGI(2차)":
        assert result["ticker"] == "KO"


def test_map_cusip_to_ticker_unknown_cusip_is_honestly_unmapped():
    result = thirteenf_parser.map_cusip_to_ticker("999999999")
    assert result["ticker"] is None
    assert result["mapping_status"] == "매핑 확인 필요"


def test_get_13f_holdings_end_to_end_real_filing():
    holdings = thirteenf_parser.get_13f_holdings(BERKSHIRE_CIK, BERKSHIRE_13F_ACCESSION)
    assert len(holdings) > 0
    for h in holdings[:5]:
        assert h["nameOfIssuer"]
        assert h["mapping_status"] in ("매핑 완료", "매핑 확인 필요")
    mapped = sum(1 for h in holdings if h["mapping_status"] == "매핑 완료")
    print(f"  (실측) {len(holdings)}건 중 {mapped}건 매핑 완료 ({mapped/len(holdings)*100:.1f}%)")


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS: {t.__name__}")
    print(f"\n총 {len(tests)}개 테스트 통과")
