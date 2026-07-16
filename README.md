# sec-analyzer

미국 상장기업의 SEC 공시를 조회·분석하는 Streamlit 프로토타입.

## 구조
- `app.py` (Streamlit, `.venv`): 화면. SEC 조회/파싱 서비스는 직접 호출하고, 감성분석은 `sentiment_service`를 HTTP로 호출한다.
- `sentiment_service/` (FastAPI, 자체 `.venv`): `ProsusAI/finbert`(Encoder, CPU 추론)를 얹은 별도 프로세스. torch/transformers가 무거워서 Streamlit 앱의 가상환경과 분리했다.

## 실행 방법
```bash
# 1) SEC 분석 화면
python3 -m venv .venv        # 이미 생성되어 있으면 생략
./.venv/bin/pip install -r requirements.txt
./.venv/bin/streamlit run app.py       # http://localhost:8501

# 2) 감성분석 서비스 (별도 터미널, 감성분석 기능을 쓸 때만 필요)
cd sentiment_service
python3 -m venv .venv        # 이미 생성되어 있으면 생략
./.venv/bin/pip install -r requirements.txt
./.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8901
```
sentiment_service는 첫 실행 시 Hugging Face에서 FinBERT 가중치(~440MB)를 내려받는다.

## 기능
1. 기업명/티커 검색 (SEC EDGAR `company_tickers.json` 기반)
2. 공시 목록 조회 및 상세(원문 미리보기, HTML은 실제 렌더링)
3. 임원·주요주주 지분변동(Form 3/4/5) 요약 + 취득/처분 다이버징 차트 + 매수/매도 참고 해석 + 최근 10건 내부자 거래 동향 — LLM 미사용, 파싱된 필드로 결정론적 요약 생성
4. **감성분석 매수/매도 신호** (`sentiment_service` 필요): 공시 원문을 `ProsusAI/finbert`(Encoder)로 분석해 양성/중립/부정 확률을 구하고, `양성-부정` 점수를 5단계(Strong Sell~Strong Buy) 게이지로 표시. 참고용 기능이며 아래 제한사항 참고
5. 13F 기관투자자 보유내역 조회 — **실험적 기능** (아래 제한사항 참고)

## 테스트 실행
모두 실제 데이터/실제 모델로 도는 테스트다. 더미데이터는 사용하지 않는다.
```bash
./.venv/bin/python tests/test_edgar_search.py
./.venv/bin/python tests/test_form4_parser.py
./.venv/bin/python tests/test_thirteenf_parser.py
./.venv/bin/python tests/test_integration.py
./.venv/bin/python tests/test_sentiment_client.py    # sentiment_service가 떠 있어야 함

# sentiment_service 자체 테스트 (FinBERT를 in-process로 로딩, 별도 서버 불필요)
cd sentiment_service && ./.venv/bin/python tests/test_main.py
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
- **감성분석(`sentiment_service`)은 개발 샌드박스에서 huggingface.co 접속이 막혀 있어 이 환경에서는
  실제 FinBERT 추론을 끝까지 검증하지 못했다.** `curl https://huggingface.co`가 연결 자체가 안 됨(sec.gov/openfigi.com은 정상 연결).
  코드·테스트는 작성해뒀고 네트워크에 막히지 않는 부분(`score_to_signal` 임계값 로직, `strip_html`)은 실제로 통과했다.
  huggingface.co에 접속 가능한 환경(개발자 로컬 PC 등)에서 `sentiment_service`를 처음 띄우면 FinBERT 가중치를
  내려받은 뒤 정상 동작해야 하며, 그 환경에서 `sentiment_service/tests/test_main.py`와 `tests/test_sentiment_client.py`로
  재검증이 필요하다.
- **매수/매도 임계값은 튜닝 전 시작값이다**: 감성 점수(`양성 확률 - 음성 확률`) 구간을 5단계로 나눈
  임계값(`sentiment_service/main.py`의 `SIGNAL_THRESHOLDS`)은 라벨된 데이터로 검증하지 않은 대략적인 값이다.
