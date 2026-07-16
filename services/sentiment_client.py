"""
services/sentiment_client.py
sentiment_service(FastAPI + FinBERT, Encoder 계열)와 통신하는 클라이언트.

sentiment_service는 별도 프로세스로 띄워야 한다:
  cd sentiment_service && .venv/bin/uvicorn main:app --host 127.0.0.1 --port 8901

이 파일은 모델을 직접 로드하지 않는다 — sec-analyzer 앱(Streamlit)의 가벼운 venv에
torch/transformers를 얹지 않기 위해 HTTP로만 통신한다.
"""

import html
import json
import re
import urllib.error
import urllib.request

SENTIMENT_SERVICE_URL = "http://127.0.0.1:8901/sentiment"

SIGNAL_ORDER = ["Strong Sell", "Sell", "Neutral", "Buy", "Strong Buy"]


class SentimentServiceError(Exception):
    """sentiment_service 호출 실패(서버 미기동 등)를 화면 레이어에 전달한다."""


def strip_html(text: str) -> str:
    """공시 미리보기 HTML에서 태그/스크립트/스타일/엔티티를 걷어내고 순수 텍스트만 남긴다."""
    text = re.sub(r"<script.*?</script>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def analyze_sentiment(text: str, timeout: int = 30) -> dict:
    """텍스트를 sentiment_service로 보내 감성점수 + 매수/매도 신호를 받는다."""
    body = json.dumps({"text": text}).encode()
    req = urllib.request.Request(
        SENTIMENT_SERVICE_URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise SentimentServiceError(f"감성분석 서비스 오류: HTTP {e.code}") from e
    except urllib.error.URLError as e:
        raise SentimentServiceError(
            f"감성분석 서비스 연결 실패({e.reason}). sentiment_service가 떠 있는지 확인하세요: "
            f"cd sentiment_service && .venv/bin/uvicorn main:app --port 8901"
        ) from e
