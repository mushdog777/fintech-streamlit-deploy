# TASK.md (작업 관리 및 진행 현황판)

본 문서는 미국 SEC 공시 분석기 프로토타입 개발에 있어 계획된 작업 단위 및 실시간 진행 현황을 트래킹하는 보드입니다.

---

## 1. 마일스톤 및 진척도 요약

- **전체 진척도**: 🟢 100% (프론트/백 격리 및 배포 자동화 완료)
- **현재 진행 단계**: 전체 로컬 테스트 및 백엔드 의존성 구동 성공 완료

| 구분 | 작업 내용 | 진척도 | 상태 | 담당자 |
| :--- | :--- | :--- | :--- | :--- |
| **Phase 1** | 프로젝트 초기 문서화 템플릿 구축 | 100% | `COMPLETED` | Antigravity |
| **Phase 2** | 서비스 레이어 및 SEC API 연동 안정화 | 100% | `COMPLETED` | Antigravity |
| **Phase 3** | Form 4 파싱 및 시각화 기능 구현 | 100% | `COMPLETED` | Antigravity |
| **Phase 4** | 13F 파싱 및 CUSIP 매핑(실험적) 구현 | 100% | `COMPLETED` | Antigravity |
| **Phase 5** | FinBERT 감성분석 마이크로서비스 배포 및 연동 | 100% | `COMPLETED` | Antigravity |
| **Phase 6** | 프론트엔드/백엔드 격리 및 배포 자동화 (Auto-Start) | 100% | `COMPLETED` | Antigravity |

---

## 2. 세부 작업 관리 (WBS)

### Phase 1: 문서화 및 템플릿 설계
- [x] **README.md 개편**: 프로젝트 개요, 해결 과제, 사용자 시나리오, 필수 스택, 프로젝트 구조 정의
- [x] **SPEC.md 생성**: MVP 개발 스펙, 타겟 사용자, 필수 기능 명세, 제외 범위 문서화
- [x] **DESIGN.md 생성**: Apple 디자인 컬러 팔레트, Stitch Design 모듈 가이드, Awesome Design 사양 명시
- [x] **ARCHITECTURE.md 생성**: 2-Tier 마이크로서비스 설계, 데이터 모델 및 흐름도 수립
- [x] **AGENTS.md 개편**: AI 에이전트 행동 지침, 금지사항, 소스코드 관리 규칙 정의
- [x] **TASK.md 구축**: 작업 단위 정의 및 진척 보드 생성 (본 문서)

### Phase 2: 인프라 및 트래픽 제한 (EDGAR API)
- [x] SEC EDGAR API 통합 요청 제한(`_SlotReservation` 싱글톤 패턴) 구현 검증
- [x] 요청 지연 안전 마진(20ms) 및 초당 최대 9회 제한 제어 검증
- [x] `frontend/tests/test_edgar_search.py` 통합 속도 제어 동작 테스트 통과

### Phase 3: Form 3/4/5 내부자 지분 변동 시각화
- [x] XML 구조 파싱 모듈 구현 (`form4_parser.py`) 및 오류 예외 처리 구현
- [x] 취득(A)/처분(D) 내역 기반의 Diverging Bar Chart 시각화 (Plotly) 연동
- [x] 시장성 거래(P/S 코드)와 비시장성 거래 분리 집계 및 한국어 분석 요약문 자동화
- [x] 최근 10건 내부자 거래 동향 군집 매매 여부 요약 기능 구현 및 `test_form4_parser.py` 완료

### Phase 4: 13F 기관 포트폴리오 파싱 및 매핑
- [x] 13F XML 정보 테이블 파싱 모듈 구현 (`thirteenf_parser.py`)
- [x] CUSIP-Ticker 매핑 정확도 향상을 위한 로컬 DB 조회 및 OpenFIGI API 폴백 메커니즘 구축
- [x] 매핑 실패 종목 "매핑 확인 필요" 배지 노출 및 실험적 기능 안내 UI 컴포넌트 렌더링
- [x] `frontend/tests/test_thirteenf_parser.py` 동작 검증 완료

### Phase 5: FinBERT 공시 감성 분석 서비스
- [x] FastAPI 기반의 독립 분석 마이크로서비스 (`backend/`) 설정
- [x] `ProsusAI/finbert` 모델 가중치 사전 다운로드 및 CPU 추론 전처리 로직 설계
- [x] Streamlit-FastAPI HTTP 통신 클라이언트 (`sentiment_client.py`) 연동
- [x] 5단계 임계치별 투자 신호 도출 로직 및 UI 반원 게이지 시각화 구현
- [x] `test_sentiment_client.py` 및 `backend/tests/test_main.py` 검증 완료

### Phase 6: 프론트엔드/백엔드 격리 및 배포 자동화
- [x] **디렉터리 폴더 격리**: `frontend/app.py`, `frontend/services/`, `backend/main.py` 구조 구축 완료
- [x] **Auto-Start 기능 탑재**: `frontend/services/sentiment_client.py` 내에 포트 8901 모니터링 및 uvicorn 서브프로세스 기동 연동 완료
- [x] **의존성 병합**: `requirements.txt`에 화면 및 AI 백엔드용 의존성 전체 병합 완료하여 배포 인프라 지원
