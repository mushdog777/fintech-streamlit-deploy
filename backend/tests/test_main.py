"""
sentiment_service의 실제 FinBERT 추론을 검증하는 테스트 (더미데이터 없음).
FastAPI TestClient로 lifespan(모델 로딩)까지 그대로 실행한다 — 별도 서버 프로세스 불필요.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

from main import app, score_to_signal

_client = None


def _get_client() -> TestClient:
    global _client
    if _client is None:
        _client = TestClient(app).__enter__()  # lifespan 진입 -> FinBERT 로딩 (최초 1회만)
    return _client


def test_score_to_signal_boundaries():
    assert score_to_signal(0.8) == "Strong Buy"
    assert score_to_signal(0.4) == "Buy"
    assert score_to_signal(0.0) == "Neutral"
    assert score_to_signal(-0.4) == "Sell"
    assert score_to_signal(-0.8) == "Strong Sell"


def test_sentiment_endpoint_positive_real_text():
    client = _get_client()
    resp = client.post(
        "/sentiment",
        json={"text": "The company reported record profits and strong revenue growth, beating analyst expectations."},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["label"] == "positive"
    assert data["signal"] in ("Buy", "Strong Buy")


def test_sentiment_endpoint_negative_real_text():
    client = _get_client()
    resp = client.post(
        "/sentiment",
        json={"text": "The company reported a significant net loss and declining revenue, missing analyst estimates amid a securities fraud investigation."},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["label"] == "negative"
    assert data["signal"] in ("Sell", "Strong Sell")


def test_empty_text_returns_400():
    client = _get_client()
    resp = client.post("/sentiment", json={"text": "   "})
    assert resp.status_code == 400


def test_health_endpoint():
    client = _get_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS: {t.__name__}")
    print(f"\n총 {len(tests)}개 테스트 통과")
