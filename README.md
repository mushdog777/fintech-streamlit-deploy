# sec-analyzer

미국 상장기업의 SEC 공시를 조회·분석하는 Streamlit 프로토타입.

## 실행 방법
```bash
python3 -m venv .venv        # 이미 생성되어 있으면 생략
./.venv/bin/pip install streamlit
./.venv/bin/streamlit run app.py
```
브라우저에서 `http://localhost:8501` 접속.

## 기능
1. 기업명/티커 검색 (SEC EDGAR `company_tickers.json` 기반)
2. 공시 목록 조회 및 상세(원문 미리보기, HTML은 실제 렌더링)
3. 임원·주요주주 지분변동(Form 3/4/5) 요약 + 취득/처분 다이버징 차트 + 매수/매도 참고 해석 + 최근 10건 내부자 거래 동향 — LLM 미사용, 파싱된 필드로 결정론적 요약 생성
4. 13F 기관투자자 보유내역 조회 — **실험적 기능** (아래 제한사항 참고)

## 테스트 실행
모두 실제 SEC EDGAR / OpenFIGI API를 호출하는 실데이터 테스트다. 더미데이터는 사용하지 않는다.
```bash
./.venv/bin/python tests/test_edgar_search.py
./.venv/bin/python tests/test_form4_parser.py
./.venv/bin/python tests/test_thirteenf_parser.py
./.venv/bin/python tests/test_integration.py
```

## 알려진 제한사항
- **13F CUSIP→Ticker 매핑 정확도 미달**: PoC-2는 80%(기준 98%)였고, 실제 버크셔
  해서웨이 13F(90개 종목)로 재검증한 결과 71.1%였다(로컬 DB 5종목 + OpenFIGI
  무료 한도 분당 25건 제약). 그래서 13F 기능은 화면에 "실험적" 배지로 표시하고,
  매핑 실패 종목은 "매핑 확인 필요"로 별도 표시한다. 로컬 DB 확장 또는 OpenFIGI
  유료 API 키 없이는 정식 기능으로 승격하지 않는다.
- **애널리스트 의견 분포(Finnhub) 기능 없음**: 참고할 PoC 코드(`recommendation_aggregator.py`)가
  `poc/files/`에 존재하지 않아 이번 프로토타입 범위에서 제외했다.
- **SEC EDGAR 요청 제어**: PoC-1의 슬롯 예약 방식(초당 9건, 안전마진 20ms)을
  그대로 재구현했다. PoC-1은 로컬 mock 서버 대상으로만 검증했지만, 이 서비스는
  실제 `data.sec.gov` / `www.sec.gov`를 직접 호출하며 정상 동작을 확인했다.
- **Form 4 취득/처분 차트는 "시장 매수/매도"와 다르다**: transactionCode가 P(시장 매수)/S(시장 매도)가
  아닌 경우(M=파생상품 행사, F=세금 원천징수, A=단순 부여 등)도 취득(A)/처분(D) 방향에 포함된다.
  차트/표의 "코드" 열로 실제 사유를 확인해야 한다. 색상은 관행적인 초록/빨강 대신
  dataviz 스킬이 검증한 diverging 파랑(#2a78d6)/빨강(#e34948) 조합을 사용했다(둘 다 "따뜻함/차가움"이 대비되어 CVD 안전).
