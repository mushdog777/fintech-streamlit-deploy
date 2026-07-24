"""
app.py
SEC 공시 분석 프로토타입 - Streamlit 진입점.
services/ 계층의 테스트 통과된 함수만 호출한다. 새로운 데이터 처리 로직은 여기서 추가하지 않는다.
"""

import os
import sys

# frontend/ 및 그 하위 services/ 경로를 sys.path에 추가하여 패키지 탐색 순서 확보
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)
services_dir = os.path.join(current_dir, "services")
if services_dir not in sys.path:
    sys.path.insert(0, services_dir)

import altair as alt
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from services import edgar_search, form4_parser, sentiment_client, thirteenf_parser, yahoo_finance

# 다이버징 팔레트(취득=파랑 / 처분=빨강) — dataviz 스킬의 검증된 diverging pair
COLOR_ACQUIRED = "#2a78d6"
COLOR_DISPOSED = "#e34948"
COLOR_BASELINE = "#c3c2b7"

# 매수/매도 게이지 색(참고 이미지의 TradingView 관행 그대로 — 초록=매수/빨강=매도).
# 이 팔레트는 감성분석 게이지 전용이며, 위 다이버징 팔레트와는 별개다.
SIGNAL_COLORS = {
    "Strong Buy": "#2e7d32",
    "Buy": "#66bb6a",
    "Neutral": "#7a7a7a",
    "Sell": "#ef5350",
    "Strong Sell": "#c62828",
}


def render_sentiment_gauge(score: float) -> go.Figure:
    """FinBERT 감성 점수(-1~1)를 참고 이미지 스타일의 5구간 게이지로 그린다."""
    fig = go.Figure(
        go.Indicator(
            mode="gauge",
            value=score,
            gauge={
                "shape": "angular",
                "axis": {"range": [-1, 1], "tickvals": [-1, -0.6, -0.2, 0.2, 0.6, 1], "ticktext": [""] * 6},
                "bar": {"color": "rgba(0,0,0,0)"},
                "steps": [
                    {"range": [-1, -0.6], "color": SIGNAL_COLORS["Strong Sell"]},
                    {"range": [-0.6, -0.2], "color": "#ef9a9a"},
                    {"range": [-0.2, 0.2], "color": "#e0e0e0"},
                    {"range": [0.2, 0.6], "color": "#a5d6a7"},
                    {"range": [0.6, 1], "color": SIGNAL_COLORS["Strong Buy"]},
                ],
                "threshold": {"line": {"color": "#1d1d1f", "width": 4}, "thickness": 0.9, "value": score},
            },
        )
    )
    fig.update_layout(height=240, margin=dict(l=30, r=30, t=10, b=10))
    return fig

st.set_page_config(page_title="SEC 공시 분석", layout="wide")

# 가벼운 스타일 다듬기 (Streamlit 위젯 구조는 그대로 두고 CSS만 얹는다).
# DESIGN-apple.md의 색/타이포/radius/그림자 철학을 UI 크롬(버튼·카드·헤더)에 적용한다.
# 전면 풀블리드 제품 타일·글로벌 네비바·configurator 칩·floating sticky bar는
# 마케팅 사이트 전용 구조라 이 데이터 대시보드에는 대응되는 화면 요소가 없어 제외했다.
# 차트 마크 색(COLOR_ACQUIRED/COLOR_DISPOSED)은 dataviz 스킬로 접근성 검증된 값이라
# 애플 팔레트로 바꾸지 않고 그대로 둔다 — 데이터 인코딩과 브랜드 크롬은 별개로 취급.
st.markdown(
    """
    <style>
    .stApp {
        --apple-primary: #0066cc;      /* Action Blue */
        --apple-primary-dark: #2997ff; /* Sky Link Blue, 다크 서피스용 */
        --apple-ink: #1d1d1f;
        --apple-parchment: #f5f5f7;
        --apple-hairline: #e0e0e0;
        --apple-muted: #7a7a7a;
        font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        color: var(--apple-ink);
    }

    /* 헤드라인: SF Pro Display 느낌 — weight 600 + 살짝 좁힌 자간. weight 500은 쓰지 않는다. */
    h1, h2, h3 { font-weight: 600; letter-spacing: -0.02em; }

    /* 본문: 17px/1.47 — 애플 특유의 "읽는" 속도 (기본 16px보다 한 단계 여유롭게) */
    p, li, .stMarkdown { font-size: 17px; line-height: 1.47; }

    /* 카드류: 그림자 없이 hairline 보더 + lg(18px) 라운드만 — 그림자는 제품 사진 전용이라는 원칙을 따라 UI 크롬에는 쓰지 않는다 */
    [data-testid="stMetric"] {
        background: var(--apple-parchment);
        border: 1px solid var(--apple-hairline);
        border-radius: 18px;
        padding: 1rem 1.1rem;
        box-shadow: none;
    }
    [data-testid="stMetricLabel"] { color: var(--apple-muted); }

    [data-testid="stExpander"] {
        border: 1px solid var(--apple-hairline);
        border-radius: 18px;
        box-shadow: none;
    }

    [data-testid="stDataFrame"] {
        border: 1px solid var(--apple-hairline);
        border-radius: 18px;
        overflow: hidden;
        box-shadow: none;
    }

    /* 버튼: 시그니처 필(pill) 라디우스 + active 시 scale(0.95) — 애플 전체에서 쓰는 유일한 마이크로 인터랙션 */
    .stButton > button {
        border-radius: 9999px;
        border: 1px solid var(--apple-primary);
        color: var(--apple-primary);
        background: transparent;
        font-weight: 400;
        box-shadow: none;
        transition: transform 120ms ease, background-color 150ms ease, color 150ms ease;
    }
    .stButton > button:hover {
        background-color: var(--apple-primary);
        color: #ffffff;
    }
    .stButton > button:active {
        transform: scale(0.95);
    }

    @media (prefers-color-scheme: dark) {
        .stApp {
            --apple-primary: #2997ff;   /* 다크 서피스에서는 Sky Link Blue로 전환 */
            --apple-ink: #ffffff;
            --apple-parchment: #272729;
            --apple-hairline: #333333;
            --apple-muted: #cccccc;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("SEC 공시 분석")

if "selected_company" not in st.session_state:
    st.session_state.selected_company = None

# --- 1. 기업 검색 -----------------------------------------------------------
st.header("1. 기업/티커 검색")
query = st.text_input("기업명 또는 티커를 입력하세요 (예: Apple, AAPL)")

if query:
    try:
        matches = edgar_search.search_company(query)
    except edgar_search.EdgarError as e:
        st.error(f"검색 실패: {e}")
        matches = []

    if not matches:
        st.info("검색 결과가 없습니다.")
    else:
        options = {f"{m['title']} ({m['ticker']})": m for m in matches}
        picked_label = st.selectbox("검색 결과에서 기업을 선택하세요", list(options.keys()))
        st.session_state.selected_company = options[picked_label]

company = st.session_state.selected_company

# --- 2. 공시 목록 및 상세 ----------------------------------------------------
if company:
    st.header(f"2. {company['title']} 공시 목록")
    try:
        filings = edgar_search.get_filings(company["cik"], limit=20)
    except edgar_search.EdgarError as e:
        st.error(f"공시 목록 조회 실패: {e}")
        filings = []

    if not filings:
        st.info("공시 내역이 없습니다.")
    else:
        filing_labels = {
            f"{f['filing_date']} · {f['form']} · {f['accession_number']}": f for f in filings
        }
        picked_filing_label = st.selectbox("공시를 선택하면 상세 내용을 볼 수 있습니다", list(filing_labels.keys()))
        picked_filing = filing_labels[picked_filing_label]

        st.markdown(f"[SEC 원문 열기]({picked_filing['document_url']})")

        is_form4 = picked_filing["form"].split("/")[0] in ("3", "4", "5")
        preview_expanded = not is_form4

        # --- 3. 임원·주요주주 지분변동(Form 3/4/5) 요약 + 취득/처분 차트 ------
        if is_form4:
            st.header("3. 임원·주요주주 지분변동 요약")
            try:
                parsed = form4_parser.get_form4_summary(
                    company["cik"], picked_filing["accession_number"], picked_filing["primary_document"]
                )
            except (edgar_search.EdgarError, form4_parser.Form4Error) as e:
                st.error(f"Form 4 조회 실패: {e}")
                parsed = None

            if parsed:
                summary = parsed["summary"]
                st.write(summary["text"])
                st.info(f"📊 매수/매도 참고 해석: {summary['interpretation']}")
                c1, c2, c3 = st.columns(3)
                c1.metric("취득(A) 주식 수", f"{summary['acquired_shares']:,.0f}")
                c2.metric("처분(D) 주식 수", f"{summary['disposed_shares']:,.0f}")
                c3.metric("순변동", f"{summary['net_shares']:+,.0f}")
                st.caption(
                    f"이 중 실제 시장 매수/매도(P/S)만 보면 매수 {summary['market_acquired_shares']:,.0f}주, "
                    f"매도 {summary['market_disposed_shares']:,.0f}주 "
                    f"(시장성 순변동 {summary['market_net_shares']:+,.0f}주)"
                )

                tx_rows = [
                    {
                        "거래일": t["date"],
                        "구분": "취득" if t["acquired_disposed"] == "A" else "처분",
                        "signed_shares": (t["shares"] or 0) * (1 if t["acquired_disposed"] == "A" else -1),
                        "증권": t["security"],
                        "코드": f"{t['code']} ({t['code_label']})",
                        "주식수": t["shares"],
                        "주당가격": t["price_per_share"],
                        "거래 후 보유수량": t["shares_owned_after"],
                    }
                    for t in parsed["transactions"]
                ]
                if tx_rows:
                    df = pd.DataFrame(tx_rows).reset_index().rename(columns={"index": "거래#"})
                    baseline = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=COLOR_BASELINE).encode(y="y")
                    bars = (
                        alt.Chart(df)
                        .mark_bar(size=28)
                        .encode(
                            x=alt.X("거래#:O", title="거래 순번", axis=alt.Axis(labelAngle=0)),
                            y=alt.Y("signed_shares:Q", title="주식 수 (취득 +, 처분 -)"),
                            color=alt.Color(
                                "구분:N",
                                scale=alt.Scale(domain=["취득", "처분"], range=[COLOR_ACQUIRED, COLOR_DISPOSED]),
                                legend=alt.Legend(title=None),
                            ),
                            tooltip=["거래일", "구분", "코드", "주식수", "주당가격", "거래 후 보유수량"],
                        )
                    )
                    st.altair_chart(baseline + bars, use_container_width=True)
                    st.caption(
                        "코드가 P/S(시장 매수/매도)가 아닌 거래(M=파생상품 행사, F=세금 원천징수 등)도 "
                        "취득/처분 방향에 포함됩니다 — 정확한 사유는 표의 '코드' 열을 확인하세요."
                    )
                    st.dataframe(df.drop(columns=["signed_shares"]), use_container_width=True)

                st.subheader("최근 내부자 거래 동향")
                st.caption("공시 1건보다 최근 여러 건의 방향이 겹치는지(군집 매매)가 매수/매도 판단에 더 참고가 됩니다.")
                if st.button("최근 10건 내부자 거래 조회"):
                    trend_rows = form4_parser.get_insider_activity_trend(company["cik"], filings, limit=10)
                    if not trend_rows:
                        st.info("최근 내부자 거래 신고가 없습니다.")
                    else:
                        st.write(form4_parser.summarize_trend(trend_rows))
                        trend_df = pd.DataFrame(trend_rows)
                        trend_df["구분"] = trend_df["net_shares"].apply(lambda v: "순매수" if v >= 0 else "순매도")
                        trend_df["label"] = trend_df["filing_date"] + " · " + trend_df["owner"]
                        trend_baseline = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=COLOR_BASELINE).encode(y="y")
                        trend_bars = (
                            alt.Chart(trend_df)
                            .mark_bar(size=28)
                            .encode(
                                x=alt.X("label:N", title="신고일 · 신고인", sort=None, axis=alt.Axis(labelAngle=-40)),
                                y=alt.Y("net_shares:Q", title="순변동 주식 수 (취득 +, 처분 -)"),
                                color=alt.Color(
                                    "구분:N",
                                    scale=alt.Scale(domain=["순매수", "순매도"], range=[COLOR_ACQUIRED, COLOR_DISPOSED]),
                                    legend=alt.Legend(title=None),
                                ),
                                tooltip=["filing_date", "owner", "form", "acquired_shares", "disposed_shares", "net_shares", "market_net_shares"],
                            )
                        )
                        st.altair_chart(trend_baseline + trend_bars, use_container_width=True)
                        st.dataframe(trend_df.drop(columns=["구분", "label"]), use_container_width=True)

        preview_text = None
        with st.expander("공시 원문 보기" if is_form4 else "공시 미리보기", expanded=preview_expanded):
            try:
                preview_text = edgar_search.get_filing_text(picked_filing["document_url"], max_chars=200_000)
                # URL 확장자가 아니라 실제 응답 내용으로 판단한다 — SEC는 "*.xml" 경로도
                # (예: xslF345X06/form4.xml) 서버에서 XSLT로 변환해 실제로는 HTML을 돌려준다.
                # inline XBRL 문서(10-Q/10-K 등)는 <html> 앞에 XML 선언과 주석이 붙으므로
                # startswith가 아니라 앞부분 어딘가에 <html 태그가 있는지로 판단해야 한다.
                if "<html" in preview_text[:2000].lower():
                    components.html(preview_text, height=600, scrolling=True)
                else:
                    st.code(preview_text, language="xml")
            except edgar_search.EdgarError as e:
                st.error(f"공시 원문 조회 실패: {e}")

        # --- 4. 감성분석 매수/매도 신호 (다국어 Sentiment + Yahoo Finance 종합) ----
        st.header("4. 종합 투자 신호 분석")
        st.caption(
            "SEC 공시 본문 감성분석 + Yahoo Finance 애널리스트 컨센서스를 결합하여 종합 매수/매도 신호를 산출합니다."
        )

        if not preview_text:
            st.info("공시 원문을 먼저 불러와야 감성분석을 실행할 수 있습니다.")
        elif st.button("종합 투자 신호 분석 실행"):
            ticker = company.get("ticker", "").strip()

            # ── 4-A. SEC 공시 감성분석 ──────────────────────────────────────────
            plain_text = sentiment_client.strip_html(preview_text)
            sec_result = None
            with st.spinner("공시 본문 감성분석 중..."):
                try:
                    sec_result = sentiment_client.analyze_sentiment(plain_text)
                except sentiment_client.SentimentServiceError as e:
                    st.error(str(e))

            # ── 4-B. Yahoo Finance 애널리스트 의견 조회 ──────────────────────────
            yf_result = None
            if ticker:
                with st.spinner(f"Yahoo Finance에서 {ticker} 애널리스트 데이터 조회 중..."):
                    yf_result = yahoo_finance.get_analyst_summary(ticker)
            else:
                st.warning("티커 정보가 없어 Yahoo Finance 애널리스트 데이터를 불러올 수 없습니다.")

            # ── 4-C. 종합 신호 계산 ─────────────────────────────────────────────
            if sec_result:
                sec_score = sec_result["score"]
                yf_score = yf_result["consensus_score"] if yf_result else None

                if yf_score is not None:
                    combined_score = sec_score * 0.5 + yf_score * 0.5
                    analysis_label = "SEC 공시 감성 50% + Yahoo Finance 애널리스트 50%"
                else:
                    combined_score = sec_score
                    analysis_label = "SEC 공시 감성 100% (Yahoo Finance 데이터 없음)"

                # 5구간 신호 매핑
                if combined_score >= 0.6:
                    combined_signal = "Strong Buy"
                elif combined_score >= 0.2:
                    combined_signal = "Buy"
                elif combined_score >= -0.2:
                    combined_signal = "Neutral"
                elif combined_score >= -0.6:
                    combined_signal = "Sell"
                else:
                    combined_signal = "Strong Sell"

                # ── 4-D. 종합 게이지 렌더링 ───────────────────────────────────
                st.subheader("종합 투자 신호")
                st.caption(analysis_label)
                st.plotly_chart(render_sentiment_gauge(combined_score), use_container_width=True)
                signal_color = SIGNAL_COLORS.get(combined_signal, "#7a7a7a")
                st.markdown(
                    f"<div style='text-align:center'><span style='background:{signal_color}22;"
                    f"color:{signal_color};padding:8px 20px;border-radius:9999px;font-weight:700;font-size:1.1rem'>"
                    f"⚡ {combined_signal}</span></div>",
                    unsafe_allow_html=True,
                )
                st.write("")

                # ── 4-E. 개별 점수 비교 ────────────────────────────────────────
                col1, col2 = st.columns(2)
                with col1:
                    st.metric(
                        "📄 SEC 공시 감성 점수",
                        f"{sec_score:+.3f}",
                        delta=sec_result["signal"],
                    )
                    st.caption(f"긍정 {sec_result['positive']:.1%} · 부정 {sec_result['negative']:.1%}")
                with col2:
                    if yf_result:
                        st.metric(
                            "📊 Yahoo 애널리스트 점수",
                            f"{yf_score:+.3f}",
                            delta=yf_result["consensus_label"],
                        )
                        st.caption(f"총 {yf_result['counts']['total']}명 의견")
                    else:
                        st.metric("📊 Yahoo 애널리스트 점수", "N/A")

                # ── 4-F. Yahoo Finance 상세 ────────────────────────────────────
                if yf_result:
                    with st.expander(f"Yahoo Finance 애널리스트 상세 ({ticker})", expanded=True):
                        # 추천 분포
                        counts = yf_result["counts"]
                        total = counts["total"]
                        rec_data = {
                            "등급": ["⭐⭐ Strong Buy", "⭐ Buy", "〰 Hold", "🔻 Sell", "🔻🔻 Strong Sell"],
                            "건수": [
                                counts["strongBuy"], counts["buy"], counts["hold"],
                                counts["sell"], counts["strongSell"]
                            ],
                            "비율": [
                                f"{counts['strongBuy']/total:.0%}",
                                f"{counts['buy']/total:.0%}",
                                f"{counts['hold']/total:.0%}",
                                f"{counts['sell']/total:.0%}",
                                f"{counts['strongSell']/total:.0%}",
                            ],
                        }
                        st.dataframe(rec_data, use_container_width=True)

                        # 목표주가
                        tp = yf_result["target_price"]
                        if tp.get("mean"):
                            st.write("")
                            p1, p2, p3, p4 = st.columns(4)
                            p1.metric("현재가", f"${tp.get('current', 'N/A'):.2f}" if tp.get('current') else "N/A")
                            p2.metric("목표 최저", f"${tp['low']:.1f}" if tp.get('low') else "N/A")
                            p3.metric("목표 평균", f"${tp['mean']:.1f}" if tp.get('mean') else "N/A")
                            p4.metric("목표 최고", f"${tp['high']:.1f}" if tp.get('high') else "N/A")

                        # 최근 업그레이드/다운그레이드
                        if yf_result["recent_actions"]:
                            st.write("")
                            st.caption("최근 애널리스트 의견 변경")
                            action_rows = []
                            for a in yf_result["recent_actions"]:
                                direction = {"up": "⬆ 상향", "down": "⬇ 하향", "main": "➡ 유지", "init": "🆕 개시", "reit": "↩ 재확인"}.get(a["action"], a["action"])
                                action_rows.append({
                                    "날짜": a["date"],
                                    "증권사": a["firm"],
                                    "변경": direction,
                                    "이전": a["from_grade"] or "-",
                                    "현재": a["to_grade"] or "-",
                                    "목표가": f"${a['price_target']:.0f}" if a.get("price_target") else "-",
                                })
                            st.dataframe(action_rows, use_container_width=True)

                st.caption("⚠️ 참고용 신호입니다. 투자 결정은 반드시 본인의 판단 하에 이루어져야 합니다.")

        # --- 5. 13F 보유내역 (실험적) --------------------------------------
        if picked_filing["form"].startswith("13F"):
            st.header("5. 13F 기관투자자 보유내역")
            st.warning(
                "⚠️ 실험적 기능: CUSIP→Ticker 매핑 정확도가 실측 기준 미달(목표 98%)입니다. "
                "매핑되지 않은 종목은 '매핑 확인 필요'로 표시됩니다."
            )
            if st.button("13F 보유내역 조회"):
                try:
                    holdings = thirteenf_parser.get_13f_holdings(
                        company["cik"], picked_filing["accession_number"]
                    )
                except (edgar_search.EdgarError, thirteenf_parser.ThirteenFError) as e:
                    st.error(f"13F 조회 실패: {e}")
                    holdings = []

                if holdings:
                    mapped = sum(1 for h in holdings if h["mapping_status"] == "매핑 완료")
                    st.caption(f"총 {len(holdings)}건 중 {mapped}건 매핑 완료 ({mapped/len(holdings)*100:.1f}%)")
                    rows = [
                        {
                            "종목명": h.get("nameOfIssuer"),
                            "CUSIP": h.get("cusip"),
                            "Ticker": h.get("ticker") or "-",
                            "매핑 상태": h["mapping_status"],
                            "매핑 출처": h["mapping_source"],
                            "평가액($1000)": h.get("value"),
                            "보유수량": h.get("sshPrnamt"),
                        }
                        for h in holdings
                    ]
                    st.dataframe(rows, use_container_width=True)
