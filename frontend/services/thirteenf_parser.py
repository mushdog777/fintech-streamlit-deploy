"""
services/thirteenf_parser.py
13F 기관투자자 보유내역(Information Table) 파싱 + CUSIP-Ticker 매핑 서비스.

**실험적 기능** — PoC-2(files/PoC2_python_13f_parser.py)에서 CUSIP-Ticker 매핑
정확도가 80%로 기준(98%)에 미달했다. 화면 레이어는 이 기능에 "실험적" 배지를
표시하고, 매핑 실패 종목은 status="매핑 확인 필요"로 구분해서 보여줘야 한다.

PoC-2의 네임스페이스 무관 파싱 방식과 로컬 DB + OpenFIGI 폴백 구조를 참고해
독립적으로 재구현했다 (PoC 코드 import/수정 금지 원칙). SEC EDGAR 호출은
edgar_search 모듈의 공용 슬롯 예약(_bucket)을 함께 사용해, 두 서비스가 합쳐서도
초당 요청 제한을 넘지 않도록 한다.
"""

import json
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

from services.edgar_search import USER_AGENT, EdgarError, _bucket, _get_json

OPENFIGI_URL = "https://api.openfigi.com/v3/mapping"

# PoC-2에서 검증된 로컬 CUSIP-Ticker 매핑(실제 공개 CUSIP). 이 DB만으로는 정확도
# 기준(98%)을 못 채우므로 OpenFIGI 폴백으로 보완하고, 그래도 실패하면 정직하게
# "매핑 확인 필요"로 남긴다 — 가짜 값으로 채우지 않는다.
LOCAL_CUSIP_TICKER_DB = {
    "037833100": "AAPL",
    "594918104": "MSFT",
    "023135106": "AMZN",
    "02079K305": "GOOGL",
    "88160R101": "TSLA",
}


class ThirteenFError(Exception):
    """13F 정보 테이블을 찾거나 파싱하는 과정의 실패를 화면 레이어에 전달한다."""


def find_information_table_url(cik: str, accession_number: str) -> str:
    """13F 제출물의 파일 목록에서 정보 테이블 XML을 찾는다.

    표지 문서(primary_doc.xml)를 제외한 .xml 파일 중 가장 큰 것을 정보 테이블로
    판단한다 (제출 소프트웨어마다 파일명이 제각각이라 이름으로는 특정 불가).
    """
    cik_int = str(int(cik))
    acc_nodash = accession_number.replace("-", "")
    index = _get_json(f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/index.json")
    items = index.get("directory", {}).get("item", [])
    candidates = [
        item for item in items
        if item["name"].lower().endswith(".xml") and item["name"] != "primary_doc.xml"
    ]
    if not candidates:
        raise ThirteenFError("13F 정보 테이블(XML)을 찾을 수 없음")
    candidates.sort(key=lambda item: int(item.get("size") or 0), reverse=True)
    return f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{candidates[0]['name']}"


def parse_information_table(xml_text: str) -> list[dict]:
    """네임스페이스 프리픽스 유무와 무관하게 infoTable 항목들을 파싱한다."""
    root = ET.fromstring(xml_text)
    root_tag = root.tag.rsplit("}", 1)[-1]
    if root_tag != "informationTable":
        raise ThirteenFError(f"13F 정보 테이블이 아닙니다 (root tag: {root_tag})")

    records = []
    for info_table in root:
        record = {}
        for field in info_table:
            tag = field.tag.rsplit("}", 1)[-1]
            if tag == "shrsOrPrnAmt":
                for sub in field:
                    record[sub.tag.rsplit("}", 1)[-1]] = sub.text
            else:
                record[tag] = field.text
        records.append(record)
    return records


def _openfigi_lookup(cusip: str) -> str | None:
    """로컬 DB에 없는 CUSIP을 OpenFIGI로 2차 조회. 실패 시 None(정직하게 실패 표시)."""
    body = json.dumps([{"idType": "ID_CUSIP", "idValue": cusip}]).encode()
    req = urllib.request.Request(
        OPENFIGI_URL, data=body, headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read())
        entries = (payload[0] or {}).get("data") or []
        if not entries:
            return None
        us_entries = [e for e in entries if e.get("exchCode") == "US"]
        chosen = us_entries[0] if us_entries else entries[0]
        return chosen.get("ticker")
    except Exception:
        return None


def map_cusip_to_ticker(cusip: str) -> dict:
    """CUSIP 하나를 매핑한다. status는 화면 표시용("매핑 완료"/"매핑 확인 필요")."""
    ticker = LOCAL_CUSIP_TICKER_DB.get(cusip)
    if ticker:
        return {"ticker": ticker, "mapping_source": "로컬 DB", "mapping_status": "매핑 완료"}

    ticker = _openfigi_lookup(cusip)
    if ticker:
        return {"ticker": ticker, "mapping_source": "OpenFIGI(2차)", "mapping_status": "매핑 완료"}

    return {"ticker": None, "mapping_source": "매핑 실패", "mapping_status": "매핑 확인 필요"}


def get_13f_holdings(cik: str, accession_number: str) -> list[dict]:
    """13F 보유내역을 조회·파싱하고 각 레코드에 CUSIP-Ticker 매핑 결과를 채운다."""
    xml_url = find_information_table_url(cik, accession_number)

    _bucket.wait_for_slot()
    req = urllib.request.Request(xml_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_text = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raise EdgarError(f"13F 정보 테이블 요청 실패: HTTP {e.code}") from e
    except urllib.error.URLError as e:
        raise EdgarError(f"13F 정보 테이블 연결 실패: {e.reason}") from e

    records = parse_information_table(xml_text)
    for record in records:
        record.update(map_cusip_to_ticker(record.get("cusip")))
    return records
