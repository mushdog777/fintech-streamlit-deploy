# 시스템 아키텍처

- user -> streamlit 화면(app.py) -> 서비스 로직(services/) -> 결과 화면 표시

## 서비스 레이어
- `services/edgar_search.py`: SEC EDGAR 공시 검색/조회. PoC-1의 슬롯 예약(`_SlotReservation`, 초당 9건/안전마진 20ms) 방식을 재구현.
  - `search_company(query)`: `company_tickers.json` 캐시에서 이름/티커 검색
  - `get_filings(cik)`: `data.sec.gov/submissions/CIK##########.json`에서 최근 공시 목록 조회
  - `get_filing_text(document_url)`: 공시 원문 미리보기
  - 모든 SEC 호출은 공용 `_bucket`(슬롯 예약)을 거친다 — `thirteenf_parser.py`도 이 인스턴스를 공유해 두 서비스 합산 요청이 제한을 넘지 않게 한다.
- `services/form4_parser.py`: Form 3/4/5(임원 지분변동) XML 파싱 + 결정론적 요약 (신규 기능, 참고 PoC 없음).
  - `get_raw_xml_url(...)`: 렌더링 경로(xslF345X0N/formN.xml)를 원본 데이터 경로(accession 루트의 formN.xml)로 변환
  - `parse_form4(xml_text)`: root tag가 `ownershipDocument`가 아니면 `Form4Error`
  - `summarize(parsed)`: 취득/처분 주식 수 합계 + 요약 문장을 파싱 필드만으로 조합 (LLM 미사용)
- `services/thirteenf_parser.py`: 13F XML 파싱 + CUSIP-Ticker 매핑 (**실험적**, 매핑 정확도 미달).
  - `find_information_table_url(cik, accession)`: 제출물 파일 목록에서 정보 테이블 XML 후보(표지 문서 제외 최대 크기 XML)를 찾는다
  - `parse_information_table(xml_text)`: 네임스페이스 무관 파싱. root tag가 `informationTable`이 아니면 `ThirteenFError` (13F가 아닌 공시를 잘못 골랐을 때의 방어)
  - `map_cusip_to_ticker(cusip)`: 로컬 DB → OpenFIGI 폴백 → 실패 시 정직하게 `mapping_status="매핑 확인 필요"`
  - `get_13f_holdings(cik, accession)`: 위 세 함수를 조합한 엔드투엔드 조회

## 디렉터리 구조
```
sec-analyzer/
  app.py
  files/             # 기존 PoC 파이썬 코드 위치 (참고 전용, 수정·import 금지)
  services/          # SEC 조회, 파싱, 매핑 서비스 로직
  tests/             # 서비스 로직별 실제 데이터 기반 테스트
  docs/
    spec.md
    architecture.md
  README.md
  AGENTS.md
  .venv
```
