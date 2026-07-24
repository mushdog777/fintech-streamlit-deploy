"""
frontend/services/yahoo_finance.py
Yahoo Finance에서 특정 티커의 애널리스트 의견 및 목표주가 데이터를 조회하는 서비스 레이어.
yfinance 라이브러리를 이용하여 API 키 없이 실시간 데이터를 수집한다.
"""

from __future__ import annotations

from typing import Optional

import yfinance as yf


# 애널리스트 등급 정규화 가중치 (Strong Buy=1.0 ~ Strong Sell=-1.0)
_GRADE_SCORE: dict[str, float] = {
    "strongBuy": 1.0,
    "buy": 0.5,
    "hold": 0.0,
    "sell": -0.5,
    "strongSell": -1.0,
}

# Yahoo Finance 등급 문자열 → 내부 카테고리 매핑 (대소문자 무관)
_UPGRADE_GRADE_MAP: dict[str, str] = {
    "strong buy": "strongBuy",
    "buy": "buy",
    "outperform": "buy",
    "overweight": "buy",
    "accumulate": "buy",
    "hold": "hold",
    "neutral": "hold",
    "market perform": "hold",
    "equal-weight": "hold",
    "sector perform": "hold",
    "sector weight": "hold",
    "underperform": "sell",
    "underweight": "sell",
    "sell": "sell",
    "strong sell": "strongSell",
    "reduce": "sell",
}


def _normalize_grade(grade: str) -> str:
    """등급 문자열을 표준 5단계 카테고리로 정규화한다."""
    return _UPGRADE_GRADE_MAP.get(grade.lower().strip(), "hold")


def get_analyst_summary(ticker: str) -> Optional[dict]:
    """
    Yahoo Finance에서 주어진 티커의 애널리스트 종합 의견을 조회한다.

    반환 구조:
        {
            "ticker": str,
            "consensus_score": float,       # -1.0 ~ +1.0
            "consensus_label": str,         # Strong Buy / Buy / Hold / Sell / Strong Sell
            "recommendation_key": str,      # Yahoo Finance 제공 컨센서스 텍스트
            "counts": {
                "strongBuy": int,
                "buy": int,
                "hold": int,
                "sell": int,
                "strongSell": int,
                "total": int,
            },
            "target_price": {
                "low": float,
                "mean": float,
                "high": float,
                "current": float | None,
            },
            "recent_actions": [
                {
                    "date": str,            # YYYY-MM-DD
                    "firm": str,
                    "from_grade": str,
                    "to_grade": str,
                    "action": str,          # up / down / main / init
                    "price_target": float | None,
                }
            ],
        }

    조회 실패(네트워크 오류, 티커 미존재 등) 시 None 반환.
    """
    try:
        t = yf.Ticker(ticker)
        info = t.info or {}

        # --- 1. 월별 추천 집계 (최신 월만 사용) ---
        recs = t.get_recommendations()
        counts = {"strongBuy": 0, "buy": 0, "hold": 0, "sell": 0, "strongSell": 0}
        if recs is not None and not recs.empty:
            latest = recs[recs["period"] == "0m"]
            if latest.empty:
                latest = recs.iloc[[0]]
            row = latest.iloc[0]
            for k in counts:
                counts[k] = int(row.get(k, 0))

        total = sum(counts.values())
        if total == 0:
            return None

        # 가중 평균 스코어 계산
        weighted_sum = sum(_GRADE_SCORE[k] * counts[k] for k in counts)
        consensus_score = weighted_sum / total

        # 5단계 레이블 변환
        if consensus_score >= 0.6:
            consensus_label = "Strong Buy"
        elif consensus_score >= 0.2:
            consensus_label = "Buy"
        elif consensus_score >= -0.2:
            consensus_label = "Hold"
        elif consensus_score >= -0.6:
            consensus_label = "Sell"
        else:
            consensus_label = "Strong Sell"

        # --- 2. 목표주가 ---
        target_price = {
            "low": info.get("targetLowPrice"),
            "mean": info.get("targetMeanPrice"),
            "high": info.get("targetHighPrice"),
            "current": info.get("currentPrice") or info.get("regularMarketPrice"),
        }

        # --- 3. 최근 업그레이드/다운그레이드 이력 (최대 5건) ---
        recent_actions: list[dict] = []
        try:
            ud = t.upgrades_downgrades
            if ud is not None and not ud.empty:
                ud = ud.head(5)
                for ts, row in ud.iterrows():
                    recent_actions.append({
                        "date": ts.strftime("%Y-%m-%d"),
                        "firm": row.get("Firm", ""),
                        "from_grade": row.get("FromGrade", ""),
                        "to_grade": row.get("ToGrade", ""),
                        "action": row.get("Action", ""),
                        "price_target": row.get("currentPriceTarget") or None,
                    })
        except Exception:
            pass  # 이력 조회 실패는 무시

        return {
            "ticker": ticker.upper(),
            "consensus_score": round(consensus_score, 4),
            "consensus_label": consensus_label,
            "recommendation_key": info.get("recommendationKey", ""),
            "counts": {**counts, "total": total},
            "target_price": target_price,
            "recent_actions": recent_actions,
        }

    except Exception:
        return None
