# ARCHITECTURE.md (시스템 아키텍처 설계서)

## 1. 시스템 구성 (System Composition)
본 서비스는 높은 반응성의 UI 프레임워크인 **Streamlit**과 무거운 딥러닝 추론(FinBERT)을 격리한 **FastAPI** 마이크로서비스 백엔드로 구성된 2-Tier 아키텍처입니다.
사용자는 단일 프로세스(`streamlit run frontend/app.py`)만 구동해도, 프론트엔드가 백엔드 uvicorn 인프라를 자동으로 감지하여 백그라운드 구동합니다.

```mermaid
graph TD
    User([사용자])
    
    subgraph Frontend Layout (frontend/)
        Streamlit[app.py : Streamlit UI]
        Services[services/ : Python Service Layer]
        SlotLimiter[_SlotReservation : SEC API 트래픽 제어]
        AutoStart[Auto-Start Agent : ensure_backend_running]
        
        Streamlit --> Services
        Services --> SlotLimiter
        Services --> AutoStart
    end

    subgraph Backend Layout (backend/)
        FastAPI[main.py : FastAPI]
        FinBERT[ProsusAI/finbert Local Cache]
        
        FastAPI --> FinBERT
    end

    subgraph External APIs
        SEC[SEC EDGAR API]
        FIGI[OpenFIGI API]
    end

    SlotLimiter -->|HTTPS, Limit: 9/sec| SEC
    AutoStart -->|Subprocess Launch, Port 8901| FastAPI
    Services -->|HTTP, Port: 8901| FastAPI
    Services -->|HTTPS, Fallback CUSIP mapping| FIGI
```

---

## 2. 프론트엔드 & 백엔드 구조

### 2.1. 웹 애플리케이션 프론트엔드 (frontend/)
- **`frontend/app.py`**: 단일 진입점으로서 UI 레이아웃, 검색 폼, 탭 전환, 데이터 시각화(Plotly) 렌더링을 책임집니다. 최상단에 `sys.path` 수동 조절 스니펫을 포함하여 경로 독립성을 확보했습니다.
- **`frontend/services/` (비즈니스 서비스 레이어)**:
  - **`edgar_search.py`**: SEC API 연동 및 `_SlotReservation` 싱글톤을 이용한 통합 속도 제한 처리.
  - **`form4_parser.py`**: 내부자 거래 Form 3/4/5의 복잡한 XML 파싱 및 한국어 요약 생성.
  - **`thirteenf_parser.py`**: 13F XML 파싱 및 CUSIP 매핑 처리.
  - **`sentiment_client.py`**: FastAPI 백엔드와의 HTTP 연동 클라이언트 및 **Auto-Start uvicorn** 기능 구현.

### 2.2. AI 분석 백엔드 (backend/)
- **`backend/main.py`**:
  - `ProsusAI/finbert` 모델 가중치를 서버 로드 시점에 메모리에 적재하여 캐싱합니다.
  - 공시 원문을 입력받아 HTML 태그 스트리핑 전처리 후 긍정/부정/중립 스코어를 즉시 반환하는 추론 API 엔드포인트(`POST /sentiment`)를 노출합니다.
- **`backend/download_model.py`**:
  - 모델 및 토크나이저 가중치 파일을 HuggingFace Hub로부터 로컬 디렉터리에 사전 다운로드하여 오프라인/폐쇄망 구동 환경을 대비합니다.

---

## 3. 데이터 동작 방식 (Data Flow)

### 3.1. 백엔드 자동 시작 및 감성 분석
1. 사용자가 Streamlit 웹에 접속 (`streamlit run frontend/app.py`).
2. 감성분석 클라이언트(`sentiment_client.py`) 로딩 시 로컬 8901 포트의 소켓 통신 개방 상태를 파악.
3. 포트가 닫혀 있다면, `sys.executable`을 활용해 백그라운드 서브프로세스로 `backend/main.py`를 실행.
4. FastAPI 인스턴스가 활성화되면 감성 점수 추론 대기 상태 완료.
5. 사용자가 공시 분석 요청을 하면, 백엔드로 공시 텍스트가 전송되어 분석 결과를 반환받음.

### 3.2. Form 4 내부자 지분 변동 요약
1. 사용자가 Form 4 공시 행을 선택.
2. `form4_parser.py`가 XML의 `ownershipDocument` 노드를 파싱하여 `relationship`, `transactionAmounts`, `postTransactionAmounts` 필드 추출.
3. 취득(A) 및 처분(D) 주식 수를 집계하고, 실제 시장 거래(P/S 코드) 여부를 파악하여 한국어 해석문 도출 및 다이버징 막대 차트 데이터 생성.
4. Streamlit이 Plotly 차트와 요약 텍스트를 카드 레이아웃에 렌더링.

---

## 4. 외부 API 연동 명세

### 4.1. SEC EDGAR API
- **URL**: `https://data.sec.gov/` 및 `https://www.sec.gov/Archives/edgar/data/`
- **제약 조건**: HTTP User-Agent 헤더 명시 필수 (예: `YourName YourEmail@domain.com`), 초당 최대 10회 요청 제한 준수 필수 (안전마진 적용 9회 제어).

### 4.2. OpenFIGI API
- **URL**: `https://api.openfigi.com/v3/mapping`
- **역할**: 13F CUSIP 번호를 미국 주식 Ticker로 매핑하기 위한 폴백 수단 (분당 최대 25회 요청 제한).
