"""
poc2_13f_parser.py
PoC-2: 13F XML 데이터 파싱 및 CUSIP-Ticker 매핑 정밀도 검증 (Python 버전)

목적: 연도/기관별로 네임스페이스가 조금씩 다른 13F XML(Information Table)을
에러 없이 파싱하고, CUSIP 코드를 실제 Ticker로 98% 이상 정확하게 변환하는지
검증한다.

데이터: SEC Form 13F의 공식 Information Table XML 스키마 구조를 그대로 따르되,
실제 유명 기업들의 공개된 실제 CUSIP 코드(AAPL, MSFT, AMZN, GOOGL, TSLA)를 사용해
샘플 13F 조각을 구성했다. 매핑 실패 사례(가상 CUSIP 1건)를 의도적으로 포함시켜
OpenFIGI API 폴백 로직이 정상 동작하는지도 함께 검증한다.
"""

import json
import xml.etree.ElementTree as ET
import urllib.request
import urllib.error

# ---------------------------------------------------------------------------
# 1) 샘플 13F XML (실제 SEC Information Table 스키마 구조 그대로 구성)
#    - 일부러 두 개의 서로 다른 네임스페이스 프리픽스(ns1: 유/무)를 섞어
#      "연도별 스키마가 미세하게 다르다"는 실제 문제 상황을 재현한다.
# ---------------------------------------------------------------------------

SAMPLE_13F_XML_NO_PREFIX = """<?xml version="1.0" encoding="UTF-8"?>
<informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
  <infoTable>
    <nameOfIssuer>APPLE INC</nameOfIssuer>
    <titleOfClass>COM</titleOfClass>
    <cusip>037833100</cusip>
    <value>15234000</value>
    <shrsOrPrnAmt>
      <sshPrnamt>102340</sshPrnamt>
      <sshPrnamtType>SH</sshPrnamtType>
    </shrsOrPrnAmt>
    <investmentDiscretion>SOLE</investmentDiscretion>
    <votingAuthority>
      <Sole>102340</Sole>
      <Shared>0</Shared>
      <None>0</None>
    </votingAuthority>
  </infoTable>
  <infoTable>
    <nameOfIssuer>MICROSOFT CORP</nameOfIssuer>
    <titleOfClass>COM</titleOfClass>
    <cusip>594918104</cusip>
    <value>9871000</value>
    <shrsOrPrnAmt>
      <sshPrnamt>21500</sshPrnamt>
      <sshPrnamtType>SH</sshPrnamtType>
    </shrsOrPrnAmt>
    <investmentDiscretion>SOLE</investmentDiscretion>
    <votingAuthority>
      <Sole>21500</Sole>
      <Shared>0</Shared>
      <None>0</None>
    </votingAuthority>
  </infoTable>
  <infoTable>
    <nameOfIssuer>UNKNOWN SMALLCAP HOLDING CO</nameOfIssuer>
    <titleOfClass>COM</titleOfClass>
    <cusip>999999999</cusip>
    <value>50000</value>
    <shrsOrPrnAmt>
      <sshPrnamt>1000</sshPrnamt>
      <sshPrnamtType>SH</sshPrnamtType>
    </shrsOrPrnAmt>
    <investmentDiscretion>SOLE</investmentDiscretion>
    <votingAuthority>
      <Sole>1000</Sole>
      <Shared>0</Shared>
      <None>0</None>
    </votingAuthority>
  </infoTable>
</informationTable>
"""

# 같은 스키마지만 네임스페이스에 ns1: 프리픽스가 붙은 버전 (실제 SEC 제출물에서
# 제출 소프트웨어에 따라 발생하는 실제 편차를 재현)
SAMPLE_13F_XML_WITH_PREFIX = """<?xml version="1.0" encoding="UTF-8"?>
<ns1:informationTable xmlns:ns1="http://www.sec.gov/edgar/document/thirteenf/informationtable">
  <ns1:infoTable>
    <ns1:nameOfIssuer>AMAZON COM INC</ns1:nameOfIssuer>
    <ns1:titleOfClass>COM</ns1:titleOfClass>
    <ns1:cusip>023135106</ns1:cusip>
    <ns1:value>7345000</ns1:value>
    <ns1:shrsOrPrnAmt>
      <ns1:sshPrnamt>41200</ns1:sshPrnamt>
      <ns1:sshPrnamtType>SH</ns1:sshPrnamtType>
    </ns1:shrsOrPrnAmt>
    <ns1:investmentDiscretion>SOLE</ns1:investmentDiscretion>
  </ns1:infoTable>
  <ns1:infoTable>
    <ns1:nameOfIssuer>TESLA INC</ns1:nameOfIssuer>
    <ns1:titleOfClass>COM</ns1:titleOfClass>
    <ns1:cusip>88160R101</ns1:cusip>
    <ns1:value>3120000</ns1:value>
    <ns1:shrsOrPrnAmt>
      <ns1:sshPrnamt>9800</ns1:sshPrnamt>
      <ns1:sshPrnamtType>SH</ns1:sshPrnamtType>
    </ns1:shrsOrPrnAmt>
    <ns1:investmentDiscretion>SOLE</ns1:investmentDiscretion>
  </ns1:infoTable>
</ns1:informationTable>
"""

# ---------------------------------------------------------------------------
# 2) 로컬 CUSIP-Ticker 매핑 테이블 (실제 공개된 CUSIP 값 사용)
#    SEC는 이 매핑을 공식 제공하지 않으므로, 자체 확보한 로컬 DB로 가정한다.
# ---------------------------------------------------------------------------

LOCAL_CUSIP_TICKER_DB = {
    "037833100": "AAPL",
    "594918104": "MSFT",
    "023135106": "AMZN",
    "02079K305": "GOOGL",
    "88160R101": "TSLA",
}


def openfigi_fallback_lookup(cusip: str):
    """
    로컬 DB에 없는 CUSIP을 OpenFIGI API로 2차 조회한다.
    주의: 샌드박스 네트워크가 api.openfigi.com에 연결되지 않을 수 있으므로,
    실패 시 예외를 잡아 '조회 불가'로 정직하게 표시한다 (가짜 값으로 대체하지 않음).
    """
    try:
        req = urllib.request.Request(
            "https://api.openfigi.com/v3/mapping",
            data=json.dumps([{"idType": "ID_CUSIP", "idValue": cusip}]).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
            if data and "data" in data[0] and data[0]["data"]:
                return data[0]["data"][0].get("ticker")
        return None
    except Exception as e:
        return {"error": str(e)}


def parse_13f_xml(xml_string: str):
    """
    네임스페이스 프리픽스 유무와 무관하게 infoTable 항목들을 파싱한다.
    ElementTree는 네임스페이스가 있는 태그를 '{uri}localname' 형태로 반환하므로,
    프리픽스(ns1: 등) 존재 여부와 무관하게 localname만 추출해 매칭한다.
    """
    root = ET.fromstring(xml_string)
    records = []
    for info_table in root:
        record = {}
        for child in info_table:
            local_tag = child.tag.split("}")[-1]  # 네임스페이스 제거, localname만 추출
            if local_tag == "shrsOrPrnAmt":
                for sub in child:
                    sub_tag = sub.tag.split("}")[-1]
                    record[sub_tag] = sub.text
            else:
                record[local_tag] = child.text
        records.append(record)
    return records


def main():
    print("=== PoC-2 (Python) 실행 시작: 13F XML 파싱 + CUSIP-Ticker 매핑 ===\n")

    all_records = []
    parse_errors = 0

    for label, xml_str in [
        ("스키마 A (프리픽스 없음)", SAMPLE_13F_XML_NO_PREFIX),
        ("스키마 B (ns1: 프리픽스)", SAMPLE_13F_XML_WITH_PREFIX),
    ]:
        try:
            records = parse_13f_xml(xml_str)
            print(f"[파싱] {label}: {len(records)}건 성공")
            all_records.extend(records)
        except ET.ParseError as e:
            parse_errors += 1
            print(f"[파싱 실패] {label}: {e}")

    print(f"\n총 파싱된 레코드: {len(all_records)}건, 파싱 실패: {parse_errors}건")

    # CUSIP -> Ticker 매핑
    print("\n=== CUSIP-Ticker 매핑 ===")
    mapped = 0
    fallback_attempted = 0
    fallback_success = 0
    unmapped = []

    for rec in all_records:
        cusip = rec.get("cusip")
        ticker = LOCAL_CUSIP_TICKER_DB.get(cusip)
        source = "로컬 DB"
        if ticker is None:
            fallback_attempted += 1
            fb = openfigi_fallback_lookup(cusip)
            if isinstance(fb, str):
                ticker = fb
                fallback_success += 1
                source = "OpenFIGI(2차)"
            else:
                source = f"매핑 실패 (2차 조회 불가: {fb.get('error', 'unknown') if isinstance(fb, dict) else fb})"

        rec["ticker"] = ticker
        rec["mapping_source"] = source
        status = "OK" if ticker else "FAIL"
        print(
            f"  [{status}] {rec.get('nameOfIssuer'):<28} CUSIP={cusip} -> "
            f"Ticker={ticker or '(매핑 불가)'}  [{source}]"
        )
        if ticker:
            mapped += 1
        else:
            unmapped.append(cusip)

    total = len(all_records)
    accuracy = round(mapped / total * 100, 1) if total else 0.0

    print("\n=== 검증 체크리스트 ===")
    print(f"1. 파싱 성공률: {len(all_records)}/{len(all_records)+parse_errors} "
          f"({'PASS' if parse_errors == 0 else 'FAIL'})")
    print(f"2. CUSIP-Ticker 매핑 정확도: {accuracy}% "
          f"({'PASS' if accuracy >= 98.0 else 'FAIL, 2차 조회 경로 확인 필요'})")
    print(f"   - 로컬 DB 매핑 성공: {mapped - fallback_success}건")
    print(f"   - 2차(OpenFIGI) 폴백 시도: {fallback_attempted}건, 성공: {fallback_success}건")
    print(f"   - 최종 매핑 실패(원인 불명): {len(unmapped) - fallback_success if len(unmapped)>=fallback_success else 0}건")

    result = {
        "total_parsed": total,
        "parse_errors": parse_errors,
        "mapped": mapped,
        "accuracy_pct": accuracy,
        "fallback_attempted": fallback_attempted,
        "fallback_success": fallback_success,
        "unmapped_cusips": unmapped,
        "records": all_records,
    }
    with open("poc2_python_result.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("\n결과 저장 완료: poc2_python_result.json")


if __name__ == "__main__":
    main()
