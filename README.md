# sec-analyzer (SEC 공시 분석 프로토타입)

미국 상장기업의 SEC 공시를 실시간으로 조회하고 투자 의사결정을 보조하기 위해 분석·시각화하는 Streamlit 기반의 프로토타입 애플리케이션입니다.

---

## 1. 프로젝트 개요
본 프로젝트는 미국 증권거래위원회(SEC) EDGAR 시스템의 공시 데이터를 수집 및 분석하여 투자자에게 유용한 통찰을 제공하는 웹 애플리케이션입니다. 특히 SEC EDGAR API의 트래픽 제한 정책을 엄격히 준수하면서 내부자 거래(Form 3/4/5), 기관 보유 지분(13F) 정보와 AI 기반 공시 감성 분석 결과를 신속하고 가독성 높게 전달하는 것을 목표로 합니다.

## 2. 해결하고 싶은 문제
- **정보의 비대칭성 및 가독성 문제**: 미국 SEC 공시는 방대하고 복잡한 XML/HTML 구조로 이루어져 있어 일반 투자자가 핵심 정보(임원의 지분 변동, 기관 포트폴리오의 실질적 변화 등)를 즉각 파악하기 어렵습니다.
- **EDGAR API 호출 제한(Rate Limiting)**: SEC는 초당 최대 10회 요청 제한 정책을 두고 있으며, 이를 위반할 경우 IP가 차단됩니다. 본 서비스는 다중 요청 상황에서도 안전 마진을 적용하여 안정적으로 수집할 수 있도록 설계되었습니다.
- **화면과 무거운 AI 백엔드의 격리**: 자연어 처리 모델(ProsusAI/finbert)의 가중치 로딩 및 추론 연산이 무겁기 때문에, 화면 레이어(`frontend/`)와 감성분석 백엔드 레이어(`backend/`)를 격리하여 최적의 성능을 낼 수 있도록 설계했습니다.

## 3. 사용자 시나리오
1. **기업 검색**: 사용자가 관심 있는 미국 기업의 티커(e.g., TSLA, AAPL) 또는 기업명을 검색하여 해당 기업의 CIK를 획득하고 최근 공시 목록을 가져옵니다.
2. **내부자 거래 동향 파악**: Form 4 공시를 선택하면 복잡한 XML을 해석하여 내부자의 주식 취득/처분 동향을 한눈에 볼 수 있는 다이버징 막대 차트와 한국어 요약 및 매수/매도 해석을 확인합니다.
3. **포트폴리오 분석(실험적)**: 버크셔 해서웨이와 같은 주요 기관의 13F 공시를 조회하여 보유 종목 현황을 파악하고, CUSIP 코드를 티커로 매핑하여 종목 정보를 확인합니다.
4. **감성 분석 확인**: 공시 원문의 텍스트에 대해 FinBERT 감성 분석을 실행하여 5단계 게이지로 표현된 긍정/부정 투자 심리 신호를 확인합니다. (감성분석 백엔드는 화면 로딩 시 자동으로 백그라운드 구동됩니다.)

## 4. 필수 기능
- **기업명/티커 검색**: SEC EDGAR `company_tickers.json`을 캐싱하여 빠른 자동완성 및 검색을 지원합니다.
- **공시 목록 조회 및 상세 렌더링**: 최근 제출된 공시 리스트를 보여주고, HTML 원문을 안전하게 인라인 렌더링합니다.
- **내부자 지분변동(Form 3/4/5) 결정론적 요약**: 내부자 취득/처분 거래를 다이버징 차트 및 해석 문장으로 가시화합니다 (LLM 미사용).
- **13F 기관 보유내역 파싱 (실험적)**: CUSIP→Ticker 매핑을 수행하며, 실패 시 "매핑 확인 필요" 배지를 부착합니다.
- **AI 기반 감성분석 (FinBERT)**: Streamlit 화면 구동 시 백그라운드로 uvicorn 감성분석 서비스가 자동 연동되어 긍정/부정 톤 분석 스코어와 게이지 차트를 실시간으로 제공합니다.

## 5. 기술스택
- **Frontend / Main Application**: Streamlit, Python 3
- **AI Backend Service**: FastAPI, Uvicorn, ProsusAI/finbert (HuggingFace Transformers), PyTorch
- **Data Parsing & Visualization**: BeautifulSoup4, Pandas, Plotly / Diverging Bar Charts
- **External API**: SEC EDGAR API, OpenFIGI API (CUSIP-Ticker mapping 폴백용)

## 6. 프로젝트 구조
```
sec-analyzer/
  ├── frontend/               # 화면 레이어 격리 디렉터리
  │     ├── app.py            # Streamlit 메인 화면 및 렌더링
  │     ├── services/         # SEC 조회, 파싱, API 클라이언트 (트래픽 제어 및 Auto-Start 포함)
  │     ├── tests/            # 프론트엔드 서비스 레이어 단위 테스트
  │     └── requirements.txt  # 프론트엔드 전용 의존성
  ├── backend/                # AI 감성 분석 독립 백엔드 디렉터리
  │     ├── main.py           # FastAPI 라우터 및 FinBERT 분석 로직
  │     ├── download_model.py # FinBERT 모델 로컬 캐시 유틸리티
  │     ├── tests/            # 백엔드 FastAPI 서비스 단위 테스트
  │     └── requirements.txt  # 백엔드 전용 의존성
  ├── files/                  # 기존 PoC 검증용 파이썬 코드 (수정/직접 import 금지)
  ├── docs/                   # 상세 사양 및 시스템 설계 문서
  │   ├── spec.md
  │   └── architecture.md
  ├── requirements.txt        # 통합 배포 가상환경용 의존성 (Streamlit 배포 시 자동 감지)
  ├── AGENTS.md               # 에이전트 작업 원칙 및 가이드라인
  └── README.md               # 프로젝트 개요 및 매뉴얼
```

---

## 실행 방법

### 1) SEC 분석 화면 (Streamlit) 및 백엔드 통합 실행
Streamlit이 구동되면서 감성분석 백엔드 서비스(FastAPI)를 백그라운드 프로세스로 **자동 기동**합니다. 따라서 별도로 두 개의 터미널을 열 필요 없이 아래 명령 하나만으로 전체 서비스가 정상 동작합니다.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run frontend/app.py
```
접속 주소: `http://localhost:8501`

*주의: 감성분석 기능 최초 호출 시 약 440MB의 FinBERT 모델 가중치를 HuggingFace에서 자동으로 다운로드합니다.*

## 테스트 실행

모든 테스트는 실제 데이터 및 모델을 기반으로 구동되며 더미 데이터는 사용하지 않습니다.

```bash
# 프론트엔드 및 서비스 레이어 테스트
./.venv/bin/python frontend/tests/test_edgar_search.py
./.venv/bin/python frontend/tests/test_form4_parser.py
./.venv/bin/python frontend/tests/test_thirteenf_parser.py
./.venv/bin/python frontend/tests/test_integration.py
./.venv/bin/python frontend/tests/test_sentiment_client.py # uvicorn 자동 시작 검증 포함

# 감성분석 백엔드 서비스 단독 테스트
./.venv/bin/python backend/tests/test_main.py
```

## 알려진 제한사항
- **13F CUSIP-Ticker 매핑 정확도**: PoC 단계 실측 매핑 성공률은 약 80%로 타겟(98%)에 미치지 못합니다. 이로 인해 13F 기능은 UI상에 **[실험적 기능]** 배지가 붙으며, 매핑에 실패한 종목은 **"매핑 확인 필요"**로 표기됩니다.
- **Finnhub 애널리스트 의견 분포 배제**: PoC 검증 코드가 제공되지 않아 프로토타입 개발 범위에서 제외되었습니다.
- **SEC EDGAR 요청 제어**: 초당 최대 9건(안전마진 20ms 추가)으로 통합 제한이 작동하여 안전하게 통신합니다.
- **감성분석 로컬 네트워킹 제약**: 일부 클라우드/샌드박스 개발 환경에서는 Hugging Face API 도메인 연결이 차단될 수 있습니다. 이 경우 모델 가중치 사전 다운로드가 필요합니다.
