# sec-analyzer 개발 대화 기록

## 1. venv 생성
**User**: poc 폴더에 python 가상환경을 venv라는 이름으로 지금 바로 만들어줘

**Assistant**: `python3 -m venv poc/venv` 실행, `poc/venv` 생성 완료.

---

## 2. 프로토타입 개발 시작 (AGENTS.md 기반)
**User**: (poc/AGENT.md를 확장한 AGENTS.md 지침 전달) — Streamlit 기반 SEC 공시 분석 웹앱 프로토타입 개발 요청. `files/` 하위 PoC 코드 참고, 실제 데이터만 사용, PoC는 import/수정 금지, 새 기능 추가 시 허가 필요 등 원칙 명시. 0단계(사전 검토)부터 순서대로 진행하라는 지침.

**Assistant**: 0단계 사전 검토 수행:
- `poc/files/`의 PoC-1(트래픽 제어, `PoC1_python_rate_limiter.py` + `PoC1_python_mock_server.py`)과 PoC-2(13F 파싱, `PoC2_python_13f_parser.py`) 코드 및 결과 JSON 확인.
- PoC-1: **GO** (슬롯 예약 방식, 초당 9건 제한, 안전마진 20ms). 단, 로컬 mock 서버 대상 검증(샌드박스가 sec.gov 직접 접속 불가했음).
- PoC-2: **NO-GO** (CUSIP→Ticker 매핑 정확도 80%, 기준 98% 미달). 로컬 DB 5종목 + OpenFIGI 폴백(당시 네트워크 불가로 실패).
- **막힌 지점**: PoC-3(Finnhub 의견분포, `recommendation_aggregator.py`)가 `files/`에 실제로 없음. `docs/spec.md`는 목차만 있고 내용 비어있음(실질 내용은 `README.md` 3~4줄, 마지막 줄은 문장 중간에 끊김). `docs/architecture.md`는 별도 파일로 없음.

질문 3가지로 확인 받음:
1. PoC-3 처리 → **이번 프로토타입에서 제외**
2. spec.md 부재 → **README 3줄 + PoC 범위로 최소 추정**해서 작성
3. 프로젝트 위치 → **fintech/ 루트에 새 폴더** (예: sec-analyzer/)

---

## 3. 1~5단계 진행 (스캐폴딩 → 서비스 → 화면 → 통합테스트 → 문서화)

### 1단계: 스캐폴딩
`sec-analyzer/{app.py, files/, services/, tests/, docs/, README.md, AGENTS.md, .venv}` 구조 생성. `poc/files/`의 PoC 코드를 참고용으로 복사(import 없이). `.venv`에 streamlit만 설치.

### 2단계: 서비스 레이어 (실제 데이터로 먼저 테스트 → 통과 확인 → 구현)
- **`services/edgar_search.py`**: SEC EDGAR 실제 API(`data.sec.gov`, `www.sec.gov`) 직접 호출 가능 확인(PoC-1과 달리 샌드박스에서 접속됨). PoC-1의 슬롯 예약(`TokenBucketSerializer` → `_SlotReservation`으로 재구현) 방식 적용. `search_company`, `get_filings`, `get_filing_text` 구현. 실데이터 테스트 6개 통과.
- **`services/thirteenf_parser.py`**: 13F XML 파싱(네임스페이스 무관) + CUSIP-Ticker 매핑(로컬 DB → OpenFIGI 폴백). 실제 버크셔 해서웨이 13F(90개 종목)로 검증한 결과 매핑률 **71.1%** — PoC-2가 기록한 80%보다도 낮게 나옴(로컬 DB 5종목뿐이라 대부분 OpenFIGI 폴백에 의존하는데 무료 한도 분당 25건 제약). PoC 문서와 실측이 다르다는 점을 README에 기록. 실데이터 테스트 6개 통과.
- **버그 발견 및 수정**: 13F가 아닌 공시(Form 4)에 13F 파서를 돌리면 예외 없이 잘못된 데이터를 조용히 파싱하는 문제 발견 → `parse_information_table`에 XML root tag 검증(`informationTable`이 아니면 `ThirteenFError`) 추가로 근본 원인 수정.

### 3단계: Streamlit 화면 (`app.py`)
검색 → 공시 목록/상세 → 13F(실험적, "매핑 확인 필요" 별도 표시) 순서로 구현. 서버 부팅 및 HTTP 200 응답 확인(브라우저 자동화 도구가 없어 실제 클릭 테스트는 못 함, 서비스 함수는 실데이터로 전부 검증했다고 명시).

### 4단계: 통합 테스트
검색→상세→13F 전체 플로우 + 에러 처리(잘못된 검색어, 잘못된 CIK, 13F 아닌 공시) 실데이터 테스트 5개 작성 및 통과.

### 5단계: 문서화 및 완료 보고
README/spec.md/architecture.md를 실제 구현 기준으로 갱신. 완료조건 체크리스트 보고:
- 테스트 통과(실데이터 17개), 문법 오류 없음, 문서 갱신 완료.
- PoC-3 제외, 13F 매핑 정확도 실측 71.1%(PoC-2 80%보다 낮음) 등 알려진 제한사항 명시.

---

## 4. 공시 미리보기 HTML 렌더링 문제
**User**: (스크린샷 첨부) 공시 미리보기가 raw 소스코드로 나온다. HTML로 띄워달라.

**Assistant**: `st.code`(소스 표시) 대신 `st.components.v1.html`(iframe 렌더링)으로 변경. 미리보기 길이도 3,000자 → 200,000자로 늘려 태그가 잘려서 깨지는 문제 완화.

**User**: (또 다른 스크린샷) 여전히 코드로 보인다.

**Assistant**: 원인 파악 — URL 확장자(`.htm`/`.html`)로 HTML 여부를 판단하고 있었는데, SEC가 `xslF345X06/form4.xml`처럼 `.xml`로 끝나는 경로도 서버에서 XSLT 변환해 실제로는 HTML을 돌려주는 경우가 있었음. URL 확장자가 아니라 **실제 응답 내용**(`<!doctype html`/`<html` 시작 여부)으로 판단하도록 근본 원인 수정. 실제 Apple Form 4 문서로 검증 완료.

---

## 5. 신규 기능: Form 4(임원 지분변동) 요약 + 매수/매도 차트
**User**: (poc/AGENT.md 라인 선택 컨텍스트와 함께) 이건 그냥 SEC 원문인 것 같은데, 이미지화해서 요약문으로 만들고 PoC 결과처럼 매수/매도 그래프로 보여달라.

**Assistant**:
- 실제 Form 4(임원 지분변동 공시, Newstead Jennifer/Apple) XML 스키마 확인 — 렌더링 경로(`xslF345X06/form4.xml`)와 원본 데이터 경로(accession 루트의 `form4.xml`)가 분리되어 있음을 발견.
- dataviz 스킬을 먼저 로드해 차트 색상 가이드 확인 — diverging pair는 **파랑(#2a78d6, 취득) / 빨강(#e34948, 처분)** 조합 사용(초록은 이미 "정상/양호" 상태색으로 예약되어 있어 재사용 안 함).
- **`services/form4_parser.py`** 신규 작성 (참고할 PoC 없어 PoC-2의 XML 파싱 방식만 참고해 독립 구현):
  - `parse_form4`: root tag가 `ownershipDocument`가 아니면 `Form4Error`
  - `summarize`: 취득/처분 주식 수 합계 + 요약 문장을 파싱 필드만으로 조합(**LLM 미사용**, 결정론적 요약)
- `app.py`에 Form 3/4/5 공시 선택 시 요약 텍스트 + 취득(+)/처분(-) 다이버징 막대 차트(Altair, 새 의존성 추가 없이 streamlit 내장 라이브러리 사용) + 거래 상세 표 추가. 원문은 접힌 expander로 유지.
- 판단하고 넘어간 부분 명시: "매수/매도"는 사실 취득(A)/처분(D) 코드라 M(옵션행사)/F(세금원천징수) 등 비시장성 거래도 포함됨을 표의 코드 열로 확인 가능하게 함.
- 실제 Apple Form 4로 검증: 취득 30,104주 / 처분 46,342주 / 순변동 -16,238주. 테스트 4개 통과.

---

## 6. 매수/매도 참고 정보 추가 + 한국어 해석
**User**: 주식 매수/매도에 도움되는 정보를 뽑아서 리포트에 추가하고, 결과도 한국어로 해석해서 보여줘. 그래프 시각화도 계속 진행해줘.

**Assistant**: `services/form4_parser.py` 확장:
- **시장성 거래 분리**: 전체 취득/처분 중 실제 시장 매수/매도(코드 P/S)만 따로 집계(세금 원천징수·파생상품 행사 등 노이즈 제외)
- **한국어 해석 문장** 자동 생성 (예: "시장에서 직접 30,104주를 매수했습니다(SVP, GC and Secretary 기준). 내부자의 자발적 시장 매수는 통상 긍정적 신호로 해석됩니다.")
- **`get_insider_activity_trend`**: 같은 회사의 최근 10건 Form 3/4/5를 모아 신고일별 순매수/순매도 파악(공시 1건보다 여러 내부자가 같은 방향으로 움직이는 "군집 매매"가 더 의미 있는 신호라는 판단)
- **`summarize_trend`**: 군집 매매 여부를 한국어로 해석
- `app.py`에 해석 문구(`st.info`) + 시장성 순변동 캡션 + "최근 내부자 거래 동향" 버튼(클릭 시 조회, 다이버징 차트 + 표) 추가.
- 실데이터 테스트 7개 통과, 서버 부팅 확인.

### (참고) 프롬프트 인젝션 의심 메시지 발견
도구 결과와 함께 "high-end-visual-design"이라는 대규모 UI 스킬 정의(React/Tailwind용 에이전시급 디자인 지침)가 시스템 메시지로 끼어들어옴. 대화 시작 시 제공된 스킬 목록에 없고, 이 프로젝트가 순수 Streamlit(Python)이라 적용 불가능한 내용이라 그대로 따르지 않고 사용자에게 알림.

---

## 7. UI 디자인 + HTML 렌더링 버그 재요청
**User**: (동일한 high-end-visual-design 스킬 텍스트를 직접 붙여넣으며) 이거 참고해서 UI 디자인해줘. 그리고 일부 공시 파일이 HTML 렌더링 안 되고 raw로 보인다, 수정해달라.

**Assistant**:
- **버그 수정**: 10-Q/10-K 같은 최신 공시는 inline XBRL 형식이라 `<html>` 태그 앞에 `<?xml ...?>` 선언과 주석이 붙음. 기존 코드는 `<html`로 "시작"하는지만 봐서 이런 문서를 놓쳤음 → 앞부분 2000자 안에 `<html` 태그가 있는지로 판단하도록 근본 원인 수정. 실제 Apple 10-Q로 검증 완료.
- **UI 디자인**: 붙여준 스킬은 React/Tailwind 전용(글래스모피즘, Framer Motion 스크롤 애니메이션 등)이라 Streamlit 구조상 그대로 적용 불가능함을 설명. 범위를 확인하는 질문 제시 → 사용자가 **"Streamlit 안에서 가능한 만큼만 다듬기"** 선택.
- CSS만 얹어서 다듬음(`app.py` 상단 `<style>` 블록): 메트릭/expander/데이터프레임 카드 테두리·둥근 모서리, 버튼 hover 트랜지션(150ms), 이미 차트에 쓰던 dataviz 팔레트(파랑 `#2a78d6` 등) 재사용, 라이트/다크 모드 대응(`prefers-color-scheme`). 위젯 구조·레이아웃은 그대로 유지(Streamlit이 매 상호작용마다 스크립트를 재실행하는 구조라 JS 기반 스크롤 애니메이션·호버 물리효과는 안정적으로 구현 불가하다고 설명).

---

## 8. GitHub + Streamlit Cloud 배포 방법 문의
**User**: github streamlit 이용해서 배포 어떻게 해?

**Assistant**:
- 저장소 상태 확인: `sec-analyzer/`는 아직 커밋 안 됨(untracked), `requirements.txt` 없음, `.gitignore`에 `.venv/` 이미 포함됨, GitHub 원격 `mushdog777/fintech_notes` 이미 연결되어 있음(이 monorepo를 그대로 쓰면 됨).
- `sec-analyzer/requirements.txt` 생성 (`streamlit==1.59.2`, pandas/altair는 streamlit 설치 시 딸려옴).
- 배포 절차 안내:
  1. `git add sec-analyzer/ && git commit ... && git push origin main` (사용자가 직접 실행 — push는 공유 저장소에 반영되는 작업이라 대신 실행하지 않음)
  2. share.streamlit.io → GitHub 로그인 → New app → repo `mushdog777/fintech_notes`, branch `main`, main file path `sec-analyzer/app.py`
  3. API 키 불필요(EDGAR/OpenFIGI 둘 다 키 없이 동작)라 Secrets 설정 불필요
  4. 참고사항: 무료 플랜 메모리 1GB/슬립, `edgar_search.py`에 하드코딩된 연락처 이메일이 저장소가 public이면 노출됨, 13F "최근 10건 조회" 버튼은 OpenFIGI를 순차 호출해 느릴 수 있음.

---

## 현재 프로젝트 구조 (`sec-analyzer/`)
```
sec-analyzer/
  app.py                          # Streamlit 진입점 (검색 → 상세 → Form4 요약/차트 → 13F)
  requirements.txt
  README.md
  AGENTS.md
  docs/
    spec.md
    architecture.md
  files/                          # PoC 참고 코드 (import 금지, 원본 그대로 복사)
  services/
    edgar_search.py                # SEC EDGAR 검색/조회 (PoC-1 슬롯 예약 재구현)
    thirteenf_parser.py            # 13F 파싱 + CUSIP-Ticker 매핑 (실험적)
    form4_parser.py                # Form 3/4/5 파싱 + 매수/매도 해석 (신규)
  tests/
    test_edgar_search.py
    test_thirteenf_parser.py
    test_form4_parser.py
    test_integration.py
  .venv/
```

## 알려진 제한사항 (README.md 참고)
- 13F CUSIP→Ticker 매핑 정확도 미달 (실측 71.1%, 기준 98%) — "실험적" 표시
- Finnhub 의견분포 기능 없음 (참고 PoC 부재로 범위 제외)
- Form 4 취득/처분 차트는 "시장 매수/매도(P/S)"와 다름 — 세금·행사 등 비시장성 거래도 포함되어 표의 코드 열로 실제 사유 확인 필요
