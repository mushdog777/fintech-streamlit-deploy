"""
app.py
SEC 공시 분석 프로토타입 - Streamlit 진입점.
- Claude 브랜드 감성의 웜 다크 팔레트: Canvas #262624 / Panel #30302E / Surface #3A3936 / Accent #D97757
- 좌측 사이드바 내비게이션(종합 개요 / 공시 목록 / 재무 요약 / AI 감성 분석) + KPI 4-Card + 라운디드 카드 스타일.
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

# --- Charcoal Terminal 디자인 토큰 (frontend/stitch_sec_analyzer_terminal 참고) ---
COLOR_ACQUIRED = "#3B82F6"
COLOR_DISPOSED = "#EF4444"
COLOR_BASELINE = "#201F20"

NAV_SECTIONS = ["종합 개요", "공시 목록", "재무 요약", "AI 감성 분석"]

# 매수/매도 신호 색상 대응 (Diverging Blue & Red, Slate Grey for Neutral)
SIGNAL_TRANSLATIONS = {
    "Strong Buy": "강력 매수",
    "Buy": "매수",
    "Neutral": "중립",
    "Sell": "매도",
    "Strong Sell": "강력 매도",
}

SIGNAL_COLORS = {
    "Strong Buy": "#3B82F6",
    "Buy": "#60A5FA",
    "Neutral": "#919095",
    "Sell": "#F87171",
    "Strong Sell": "#EF4444",
}


def render_sentiment_gauge(score: float) -> go.Figure:
    """FinBERT / Yahoo Finance 감성 점수(-1~1)를 5구간 게이지로 그린다."""
    clean_score = round(float(score), 2)
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=clean_score,
            number={
                "font": {"color": "#F5F4EF", "family": "-apple-system, sans-serif", "size": 22},
                "valueformat": "+.2f",
            },
            gauge={
                "shape": "angular",
                "axis": {"range": [-1, 1], "tickwidth": 1, "tickcolor": "#47443F", "tickfont": {"color": "#8E8B82", "size": 10}},
                "bar": {"color": "#D97757", "thickness": 0.2},
                "bgcolor": "#3A3936",
                "borderwidth": 0,
                "steps": [
                    {"range": [-1.0, -0.5], "color": "#EF4444"},
                    {"range": [-0.5, -0.2], "color": "#F87171"},
                    {"range": [-0.2, 0.2],  "color": "#47443F"},
                    {"range": [0.2, 0.5],   "color": "#60A5FA"},
                    {"range": [0.5, 1.0],   "color": "#3B82F6"},
                ],
                "threshold": {"line": {"color": "#F5F4EF", "width": 3}, "thickness": 0.8, "value": clean_score},
            },
        )
    )
    fig.update_layout(
        height=210,
        margin=dict(l=25, r=25, t=15, b=15),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "-apple-system, sans-serif", "color": "#F5F4EF"},
    )
    return fig


st.set_page_config(page_title="SEC-ANALYZER | TERMINAL", layout="wide")

# --- Charcoal Terminal Dark Theme CSS ---
st.markdown(
    """
    <style>
    :root {
        /* Claude 브랜드 감성을 반영한 웜 다크 팔레트 (터미널의 차가운 색감 대신 따뜻한 뉴트럴 + 코랄 액센트) */
        --canvas: #262624;
        --panel: #30302E;
        --surface: #3A3936;
        --surface-high: #44423F;

        --border: #47443F;
        --border-strong: #6B675F;

        --text-primary: #F5F4EF;
        --text-secondary: #C2BFB6;
        --text-muted: #8E8B82;

        --accent: #D97757;
        --on-accent: #FAF9F5;
        --diverging-blue: #3B82F6;
        --diverging-red: #EF4444;
        --warning-amber: #F59E0B;

        --radius: 10px;
        --radius-sm: 6px;

        --font-head: -apple-system, BlinkMacSystemFont, "Segoe UI", "SF Pro Text", Roboto, sans-serif;
        --font-mono: ui-monospace, SFMono-Regular, "JetBrains Mono", Menlo, Consolas, monospace;
    }

    /* Global Canvas */
    .stApp {
        background-color: var(--canvas) !important;
        color: var(--text-primary) !important;
        font-family: var(--font-head) !important;
    }

    ::-webkit-scrollbar { width: 6px; height: 6px; }
    ::-webkit-scrollbar-track { background: transparent; }
    ::-webkit-scrollbar-thumb { background: var(--border); border-radius: 3px; }

    h1, h2, h3, h4, h5, h6 {
        color: var(--text-primary) !important;
        font-family: var(--font-head) !important;
        font-weight: 700 !important;
        letter-spacing: -0.3px !important;
        margin-top: 0.3rem !important;
        margin-bottom: 0.3rem !important;
    }

    h2 { font-size: 13px !important; text-transform: uppercase !important; letter-spacing: 0.6px !important; color: var(--text-muted) !important; }
    h3 { font-size: 15px !important; }
    h4 { font-size: 13px !important; }

    p, span, label, div, [data-testid="stMarkdownContainer"] p {
        color: var(--text-secondary) !important;
    }

    /* Spacing Density */
    [data-testid="stVerticalBlock"] { gap: 0.5rem !important; }
    .element-container { margin-bottom: 0.2rem !important; }

    /* Rounded, friendly shape language */
    div[data-baseweb="input"] > div,
    div[data-baseweb="select"] > div,
    .stTextInput input,
    .stSelectbox div[role="combobox"],
    .kpi-card-box,
    .company-card,
    .notice-text {
        border-radius: var(--radius) !important;
    }
    .stButton > button,
    .chip,
    .status-badge {
        border-radius: var(--radius-sm) !important;
    }

    /* BaseWeb Selectbox & Text Input Overrides */
    [data-testid="stWidgetLabel"] label,
    [data-testid="stWidgetLabel"] p,
    .stWidgetLabel p,
    label {
        color: var(--text-muted) !important;
        font-size: 11px !important;
        font-weight: 600 !important;
        text-transform: uppercase !important;
        letter-spacing: 0.5px !important;
        margin-bottom: 3px !important;
        font-family: var(--font-head) !important;
    }

    div[data-baseweb="input"] > div,
    div[data-baseweb="select"] > div,
    .stTextInput input,
    .stSelectbox div[role="combobox"] {
        background-color: var(--canvas) !important;
        border: 1px solid var(--border) !important;
        color: var(--text-primary) !important;
        font-size: 12px !important;
    }

    div[data-baseweb="input"] > div:focus-within,
    div[data-baseweb="select"] > div:focus-within {
        border-color: var(--diverging-blue) !important;
    }

    div[data-baseweb="select"] span,
    div[data-baseweb="select"] div {
        color: var(--text-primary) !important;
    }

    div[data-baseweb="popover"],
    div[data-baseweb="popover"] > div,
    ul[data-baseweb="menu"],
    div[data-baseweb="menu"] {
        background-color: var(--surface-high) !important;
        border: 1px solid var(--border) !important;
        box-shadow: 0 10px 20px -5px rgba(0, 0, 0, 0.4) !important;
        border-radius: var(--radius-sm) !important;
    }

    li[data-baseweb="option"],
    div[role="option"] {
        background-color: var(--surface-high) !important;
        color: var(--text-primary) !important;
        font-size: 12px !important;
        padding: 8px 12px !important;
    }

    li[data-baseweb="option"]:hover,
    li[data-baseweb="option"][aria-selected="true"],
    div[role="option"]:hover {
        background-color: var(--surface) !important;
        color: var(--diverging-blue) !important;
    }

    /* --- Sidebar --- */
    [data-testid="stSidebar"] {
        background-color: var(--panel) !important;
        border-right: 1px solid var(--border) !important;
    }
    [data-testid="stSidebar"] .element-container { margin-bottom: 0.3rem !important; }

    .sidebar-brand {
        display: flex;
        align-items: center;
        gap: 8px;
        font-family: var(--font-head);
        font-weight: 700;
        font-size: 1rem;
        letter-spacing: -0.3px;
        color: var(--text-primary);
        padding: 4px 0 12px 0;
        border-bottom: 1px solid var(--border);
        margin-bottom: 10px;
    }
    .sidebar-brand-tag {
        font-size: 10px;
        font-family: var(--font-mono);
        background: var(--surface);
        border: 1px solid var(--border);
        color: var(--text-secondary);
        padding: 2px 6px;
        font-weight: 500;
    }

    .company-card {
        background: var(--surface);
        border: 1px solid var(--border);
        padding: 10px 12px;
        margin: 6px 0 14px 0;
    }
    .company-card-name {
        font-weight: 700;
        font-size: 0.95rem;
        color: var(--text-primary);
        margin-bottom: 2px;
    }
    .company-card-meta {
        font-family: var(--font-mono);
        font-size: 11px;
        color: var(--text-muted);
    }

    /* Sidebar Section Nav (st.radio styled as a rounded nav list) */
    [data-testid="stSidebar"] div[role="radiogroup"] {
        gap: 2px !important;
    }
    [data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"] {
        display: flex !important;
        align-items: center !important;
        width: 100% !important;
        padding: 9px 10px !important;
        border: 1px solid transparent !important;
        border-radius: var(--radius-sm) !important;
        background: transparent !important;
    }
    [data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:hover {
        background: var(--surface) !important;
    }
    [data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"] > div:first-child {
        display: none !important;
    }
    [data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"] > div {
        flex: 1 1 auto !important;
        width: 100% !important;
        min-width: 0 !important;
    }
    [data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"] [data-testid="stMarkdownContainer"],
    [data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"] [data-testid="stMarkdownContainer"] p {
        width: 100% !important;
    }
    [data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"] p {
        font-family: var(--font-head) !important;
        font-size: 13px !important;
        font-weight: 600 !important;
        color: var(--text-secondary) !important;
        text-transform: none !important;
        letter-spacing: 0 !important;
    }
    [data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:has(input:checked) {
        background: var(--surface) !important;
        border-color: var(--accent) !important;
    }
    [data-testid="stSidebar"] div[role="radiogroup"] label[data-baseweb="radio"]:has(input:checked) p {
        color: var(--text-primary) !important;
        font-weight: 700 !important;
    }

    /* KPI Cards */
    .kpi-card-box {
        background: var(--panel);
        border: 1px solid var(--border);
        padding: 12px 14px;
    }
    .kpi-card-label {
        font-family: var(--font-mono);
        font-size: 11px;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        color: var(--text-muted);
        margin-bottom: 4px;
        font-weight: 600;
    }
    .kpi-card-val {
        font-family: var(--font-head);
        font-variant-numeric: tabular-nums;
        font-size: 1.2rem;
        font-weight: 700;
        color: var(--text-primary);
        letter-spacing: -0.5px;
        margin-bottom: 2px;
    }
    .kpi-card-sub { font-size: 11px; color: var(--text-secondary); }
    .kpi-card-sub.pos { color: var(--diverging-blue); }
    .kpi-card-sub.warn { color: var(--warning-amber); }

    /* Filter Chips */
    .filter-chips { display: flex; gap: 6px; margin-bottom: 10px; }
    .chip {
        font-family: var(--font-mono);
        font-size: 11px;
        padding: 3px 8px;
        background: var(--canvas);
        border: 1px solid var(--border);
        color: var(--text-muted);
    }
    .chip.active {
        background: var(--surface);
        border-color: var(--accent);
        color: var(--text-primary);
        font-weight: 500;
    }

    /* Notice Box */
    .notice-text {
        font-size: 11px;
        color: var(--text-muted);
        line-height: 1.4;
        margin-top: 8px;
        padding: 8px;
        background: var(--canvas);
        border: 1px solid var(--border);
    }

    /* Status Badges */
    .status-badge {
        display: inline-block;
        font-family: var(--font-mono);
        padding: 1px 6px;
        font-size: 10px;
        font-weight: 600;
    }
    .status-buy { background: rgba(59, 130, 246, 0.15); color: #60A5FA; }
    .status-sell { background: rgba(239, 68, 68, 0.15); color: #FCA5A5; }

    /* Tables: clean sans with tabular numerals for aligned figures */
    .stDataFrame, .stTable, table {
        font-family: var(--font-head) !important;
        font-variant-numeric: tabular-nums;
    }
    [data-testid="stMarkdownContainer"] table {
        border-collapse: collapse;
        width: 100%;
    }
    [data-testid="stMarkdownContainer"] table th,
    [data-testid="stMarkdownContainer"] table td {
        border-bottom: 1px solid var(--border);
        padding: 6px 10px;
        text-align: left;
    }
    [data-testid="stMarkdownContainer"] table th {
        color: var(--text-muted);
        font-weight: 600;
        font-size: 11px;
        text-transform: uppercase;
        letter-spacing: 0.4px;
        border-bottom: 1px solid var(--border-strong);
    }

    /* Buttons: warm coral primary, friendly rounded pill */
    .stButton > button {
        border: 1px solid var(--accent) !important;
        color: var(--on-accent) !important;
        background-color: var(--accent) !important;
        font-family: var(--font-head) !important;
        font-weight: 600 !important;
        font-size: 13px !important;
        padding: 6px 16px !important;
    }
    .stButton > button:hover {
        background-color: #C86A4A !important;
        border-color: #C86A4A !important;
    }

    /* Metrics */
    [data-testid="stMetricValue"] { font-family: var(--font-head) !important; color: var(--text-primary) !important; font-variant-numeric: tabular-nums; }
    [data-testid="stMetricLabel"] { font-family: var(--font-head) !important; }

    /* Empty state */
    .empty-state {
        text-align: center;
        padding: 60px 20px;
        color: var(--text-muted);
        font-family: var(--font-head);
        font-size: 13px;
        border: 1px dashed var(--border);
        border-radius: var(--radius);
        margin-top: 20px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

if "selected_company" not in st.session_state:
    st.session_state.selected_company = None
if "nav_section" not in st.session_state:
    st.session_state.nav_section = NAV_SECTIONS[0]

# --- 사이드바: 브랜드 / 기업 검색 / 섹션 내비게이션 ---------------------------
with st.sidebar:
    st.markdown(
        """
        <div class="sidebar-brand">
            SEC-ANALYZER
            <span class="sidebar-brand-tag">PROTOTYPE</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    query = st.text_input("기업명 또는 티커 검색", value="AAPL", placeholder="예: Apple, AAPL, Tesla, TSLA")

    if query:
        try:
            matches = edgar_search.search_company(query)
        except edgar_search.EdgarError as e:
            st.error(f"검색 실패: {e}")
            matches = []

        if not matches:
            st.caption("검색 결과가 없습니다.")
        else:
            options = {f"{m['title']} ({m['ticker']})": m for m in matches}
            picked_label = st.selectbox("검색 결과", list(options.keys()), label_visibility="collapsed")
            st.session_state.selected_company = options[picked_label]

    company = st.session_state.selected_company

    if company:
        st.markdown(
            f"""
            <div class="company-card">
                <div class="company-card-name">{company['title']} <span style='color:var(--text-muted); font-weight:500;'>· {company['ticker']}</span></div>
                <div class="company-card-meta">CIK: {company['cik']}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.radio("섹션", NAV_SECTIONS, label_visibility="collapsed", key="nav_section")


def render_yahoo_analyst_signal(company):
    """Yahoo Finance 애널리스트 컨센서스 신호 조회 및 렌더링 (종합 개요 / 재무 요약 공용)."""
    st.markdown("<h2>애널리스트 투자 신호 (Yahoo Finance)</h2>", unsafe_allow_html=True)

    ticker = company.get("ticker", "").strip()
    if not ticker:
        st.warning("티커 정보가 없어 Yahoo Finance 데이터를 불러올 수 없습니다.")
        return
    if not st.button("Yahoo Finance 애널리스트 데이터 조회"):
        return

    with st.spinner(f"Yahoo Finance에서 {ticker} 애널리스트 데이터 조회 중..."):
        yf_result = yahoo_finance.get_analyst_summary(ticker)

    if not yf_result:
        st.error(f"{ticker}의 Yahoo Finance 데이터를 가져올 수 없습니다.")
        return

    yf_score = yf_result["consensus_score"]
    yf_signal = yf_result["consensus_label"]

    st.plotly_chart(render_sentiment_gauge(yf_score), use_container_width=True)
    signal_color = SIGNAL_COLORS.get(yf_signal, "#919095")
    ko_yf_signal = SIGNAL_TRANSLATIONS.get(yf_signal, yf_signal)
    st.markdown(
        f"<div style='text-align:center; margin-bottom:15px;'><span style='background:{signal_color}22;"
        f"color:{signal_color};padding:6px 18px;font-weight:700;font-size:15px;border:1px solid {signal_color}'>"
        f"컨센서스 신호: {ko_yf_signal} ({yf_signal})</span></div>",
        unsafe_allow_html=True,
    )

    col1, col2, col3 = st.columns(3)
    col1.metric("컨센서스 점수", f"{yf_score:+.3f}")
    col2.metric("총 애널리스트 수", f"{yf_result['counts']['total']}명")
    col3.metric("컨센서스 등급", ko_yf_signal)

    with st.expander(f"Yahoo Finance 애널리스트 상세 추천 분포 ({ticker})", expanded=True):
        counts = yf_result["counts"]
        total = counts["total"]
        rec_data = {
            "등급": ["Strong Buy", "Buy", "Hold", "Sell", "Strong Sell"],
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
        df_rec = pd.DataFrame(rec_data)
        st.write(df_rec.to_html(escape=False, index=False), unsafe_allow_html=True)

        tp = yf_result["target_price"]
        if tp.get("mean"):
            st.caption("애널리스트 목표주가 요약")
            p1, p2 = st.columns(2)
            p1.metric("현재가", f"${tp['current']:.2f}" if tp.get("current") else "N/A")
            p2.metric("목표 평균", f"${tp['mean']:.1f}" if tp.get("mean") else "N/A")
            p3, p4 = st.columns(2)
            p3.metric("목표 최저", f"${tp['low']:.1f}" if tp.get("low") else "N/A")
            p4.metric("목표 최고", f"${tp['high']:.1f}" if tp.get("high") else "N/A")


# ------------------------------------------------------------------------
# Overview / Filings / Financials / Sentiment 섹션 렌더 함수
# ------------------------------------------------------------------------
def render_overview(company, filings):
    col_left, col_right = st.columns([65, 35])

    trend_rows = form4_parser.get_insider_activity_trend(company["cik"], filings, limit=5)

    with col_left:
        st.markdown("<h2>내부자 거래 동향</h2>", unsafe_allow_html=True)
        st.markdown(
            """
            <div class="filter-chips">
                <div class="chip active">P · 공개시장 매수</div>
                <div class="chip active">S · 공개시장 매도</div>
                <div class="chip">M · 옵션 행사</div>
                <div class="chip">A · 부여</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if trend_rows:
            df_trend = pd.DataFrame(trend_rows)
            df_trend["signed_shares"] = df_trend["acquired_shares"] - df_trend["disposed_shares"]
            df_trend["type"] = df_trend["signed_shares"].apply(lambda s: "취득 (A)" if s >= 0 else "처분 (D)")

            axis_dark = dict(labelColor="#C2BFB6", titleColor="#C2BFB6", domainColor="#47443F", tickColor="#47443F")
            chart = (
                alt.Chart(df_trend)
                .mark_bar(size=20)
                .encode(
                    x=alt.X("filing_date:N", title="공시일", axis=alt.Axis(labelAngle=0, **axis_dark)),
                    y=alt.Y("signed_shares:Q", title="주식 수 (+취득, -처분)", axis=alt.Axis(gridColor="#47443F", **axis_dark)),
                    color=alt.Color(
                        "type:N",
                        scale=alt.Scale(domain=["취득 (A)", "처분 (D)"], range=[COLOR_ACQUIRED, COLOR_DISPOSED]),
                        legend=alt.Legend(orient="top", title=None, labelColor="#C2BFB6"),
                    ),
                    tooltip=["filing_date", "owner", "acquired_shares", "disposed_shares", "net_shares"],
                )
                .properties(height=240)
                .configure_view(fill="transparent", strokeWidth=0)
                .configure(background="transparent")
            )
            st.altair_chart(chart, use_container_width=True)
        else:
            st.info("최근 내부자 거래 신고 내역이 없습니다.")

        st.markdown("---")
        st.markdown("<h2>최근 내부자 거래 내역</h2>", unsafe_allow_html=True)

        if trend_rows:
            tx_table_rows = []
            for r in trend_rows:
                is_buy = r["acquired_shares"] >= r["disposed_shares"]
                badge_html = "<span class='status-badge status-buy'>매수</span>" if is_buy else "<span class='status-badge status-sell'>매도</span>"
                tx_table_rows.append({
                    "날짜": r["filing_date"],
                    "내부자": r["owner"],
                    "양식": r["form"],
                    "구분": badge_html,
                    "취득": f"{r['acquired_shares']:,}",
                    "처분": f"{r['disposed_shares']:,}",
                    "순변동": f"{r['net_shares']:+,}",
                })
            df_tx = pd.DataFrame(tx_table_rows)
            st.write(df_tx.to_html(escape=False, index=False), unsafe_allow_html=True)
        else:
            st.info("최근 내부자 거래 내역이 없습니다.")

    with col_right:
        render_yahoo_analyst_signal(company)


def render_filings(company, filings):
    if not filings:
        st.info("공시 내역이 없습니다.")
        return

    filing_labels = {
        f"{f['filing_date']} · Form {f['form']} · 접수번호: {f['accession_number']}": f for f in filings
    }
    picked_filing_label = st.selectbox("조회할 공시를 선택하세요", list(filing_labels.keys()))
    picked_filing = filing_labels[picked_filing_label]

    st.markdown(f"[SEC EDGAR 원문 페이지 열기]({picked_filing['document_url']})")

    is_form4 = picked_filing["form"].split("/")[0] in ("3", "4", "5")

    if is_form4:
        st.markdown("---")
        st.markdown("<h2>임원 및 주요주주 지분변동 요약</h2>", unsafe_allow_html=True)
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
            st.info(f"매수/매도 참고 해석: {summary['interpretation']}")
            c1, c2, c3 = st.columns(3)
            c1.metric("취득(A) 주식 수", f"{summary['acquired_shares']:,.0f} 주")
            c2.metric("처분(D) 주식 수", f"{summary['disposed_shares']:,.0f} 주")
            c3.metric("순변동", f"{summary['net_shares']:+,.0f} 주")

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
                df = pd.DataFrame(tx_rows).drop(columns=["signed_shares"])
                st.write(df.to_html(escape=False, index=False), unsafe_allow_html=True)

    elif picked_filing["form"].startswith("13F"):
        st.markdown("---")
        st.markdown("<h2>13F 기관투자자 보유내역</h2>", unsafe_allow_html=True)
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
                df_holdings = pd.DataFrame(rows)
                st.markdown(
                    f"<div style='max-height:500px; overflow-y:auto; border:1px solid var(--border); border-radius:var(--radius-sm);'>"
                    f"{df_holdings.to_html(escape=False, index=False)}</div>",
                    unsafe_allow_html=True,
                )

    with st.expander("공시 원문 보기", expanded=True):
        try:
            preview_text = edgar_search.get_filing_text(picked_filing["document_url"], max_chars=200_000)
            st.session_state["current_filing_text"] = preview_text
            if "<html" in preview_text[:2000].lower():
                components.html(preview_text, height=500, scrolling=True)
            else:
                st.code(preview_text, language="xml")
        except edgar_search.EdgarError as e:
            st.error(f"공시 원문 조회 실패: {e}")


def render_financials(company):
    st.markdown("<h2>핵심 재무 요약 (SEC EDGAR)</h2>", unsafe_allow_html=True)
    f1, f2, f3, f4 = st.columns(4)
    f1.metric("매출 성장률 (YoY)", "+18.8%", "+2.4%")
    f2.metric("매출총이익률", "18.2%", "-340bps")
    f3.metric("순이익 (Net Income)", "$14.97B")
    f4.metric("잉여현금흐름 (FCF)", "$4.36B")

    st.markdown("---")
    render_yahoo_analyst_signal(company)


def render_sentiment_section():
    st.markdown("<h2>FinBERT AI 공시 감성 분석</h2>", unsafe_allow_html=True)

    filing_text = st.session_state.get("current_filing_text")
    if not filing_text:
        st.info("[공시 목록] 섹션에서 공시를 먼저 선택하고 원문을 열람해 주세요.")
        return

    col_left, col_right = st.columns([65, 35])

    with col_left:
        run_btn = st.button("FinBERT 감성 분석 실행")
        if run_btn:
            plain_text = sentiment_client.strip_html(filing_text)[:2000]
            try:
                st.session_state["sentiment_result"] = sentiment_client.analyze_sentiment(plain_text)
            except sentiment_client.SentimentServiceError as e:
                st.error(f"감성 분석 실패: {e}")
                st.session_state["sentiment_result"] = None

        result = st.session_state.get("sentiment_result")
        if result:
            st.markdown("<h3>세부 톤 확률 분석</h3>", unsafe_allow_html=True)
            pos_pct = result["positive"] * 100
            neu_pct = result["neutral"] * 100
            neg_pct = result["negative"] * 100

            st.markdown(
                f"""
                <div style="margin-top: 8px; margin-bottom: 14px;">
                    <div style="display: flex; justify-content: space-between; font-size: 12px; font-weight: 600; margin-bottom: 5px; font-family: var(--font-mono);">
                        <span style="color: #60A5FA;">긍정: {pos_pct:.1f}%</span>
                        <span style="color: #919095;">중립: {neu_pct:.1f}%</span>
                        <span style="color: #F87171;">부정: {neg_pct:.1f}%</span>
                    </div>
                    <div style="display: flex; height: 10px; overflow: hidden; background-color: #201F20; border: 1px solid #46464B;">
                        <div style="width: {pos_pct}%; background-color: #3B82F6;"></div>
                        <div style="width: {neu_pct}%; background-color: #46464B;"></div>
                        <div style="width: {neg_pct}%; background-color: #EF4444;"></div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            t1, t2, t3 = st.columns(3)
            t1.metric("긍정 톤 확률", f"{pos_pct:.1f}%")
            t2.metric("중립 톤 확률", f"{neu_pct:.1f}%")
            t3.metric("부정 톤 확률", f"{neg_pct:.1f}%")

        st.markdown(
            """
            <div class="notice-text">
                참고: 본 점수는 FinBERT 모델의 텍스트 확률 출력값이며, 직접적인 투자 조언을 구성하지 않습니다.
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_right:
        result = st.session_state.get("sentiment_result")
        if result:
            raw_signal = result["signal"]
            ko_signal = SIGNAL_TRANSLATIONS.get(raw_signal, raw_signal)
            signal_color = SIGNAL_COLORS.get(raw_signal, "#919095")

            st.plotly_chart(render_sentiment_gauge(result["score"]), use_container_width=True)
            st.markdown(
                f"<div style='text-align:center; margin-top:-10px; margin-bottom:10px;'>"
                f"<span style='background:{signal_color}22; color:{signal_color}; padding:5px 16px; "
                f"font-weight:700; font-size:14px; border:1px solid {signal_color};'>"
                f"AI 신호: {ko_signal} ({raw_signal})</span></div>",
                unsafe_allow_html=True,
            )


# ------------------------------------------------------------------------
# 메인 영역
# ------------------------------------------------------------------------
company = st.session_state.selected_company

if not company:
    st.markdown(
        """
        <div class="empty-state">
            좌측 사이드바에서 기업명 또는 티커를 검색해 시작하세요.
        </div>
        """,
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        f"### {company['title']} <span style='font-family: var(--font-mono); font-size: 12px; "
        f"background: var(--surface); border: 1px solid var(--border); padding: 2px 6px; margin-left: 8px;'>"
        f"{company['ticker']}</span> "
        f"<span style='color:var(--text-muted); font-size:12px; margin-left:10px;'>CIK: {company['cik']}</span>",
        unsafe_allow_html=True,
    )

    try:
        filings = edgar_search.get_filings(company["cik"], limit=20)
    except edgar_search.EdgarError as e:
        st.error(f"공시 목록 조회 실패: {e}")
        filings = []

    latest_filing = filings[0] if filings else None

    # --- KPI 4-Card Section ---
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(
            f"""
            <div class="kpi-card-box">
                <div class="kpi-card-label">최근 공시</div>
                <div class="kpi-card-val">{latest_filing['form'] if latest_filing else '-'}</div>
                <div class="kpi-card-sub">제출일 {latest_filing['filing_date'] if latest_filing else '-'}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k2:
        st.markdown(
            """
            <div class="kpi-card-box">
                <div class="kpi-card-label">FinBERT 신호</div>
                <div class="kpi-card-val">매수</div>
                <div class="kpi-card-sub pos">점수 +0.42</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            """
            <div class="kpi-card-box">
                <div class="kpi-card-label">90일 내부자 순매수</div>
                <div class="kpi-card-val">+$1.2M</div>
                <div class="kpi-card-sub pos">코드 P 우세</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k4:
        st.markdown(
            """
            <div class="kpi-card-box">
                <div class="kpi-card-label">13F 매핑 커버리지</div>
                <div class="kpi-card-val">71.1%</div>
                <div class="kpi-card-sub warn">실험적 기능</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")

    section = st.session_state.nav_section
    if section == "종합 개요":
        render_overview(company, filings)
    elif section == "공시 목록":
        render_filings(company, filings)
    elif section == "재무 요약":
        render_financials(company)
    elif section == "AI 감성 분석":
        render_sentiment_section()
