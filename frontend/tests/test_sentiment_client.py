"""
services/sentiment_client.py 테스트.
strip_html은 순수 로직(네트워크 불필요), analyze_sentiment은 sentiment_service가
127.0.0.1:8901에 떠 있어야 하는 실제 호출 테스트다 (더미데이터 없음).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services import sentiment_client


def test_strip_html_removes_tags_and_scripts():
    html_text = (
        "<html><head><style>.x{color:red}</style><script>alert(1)</script></head>"
        "<body><p>Net income &amp; revenue increased.</p></body></html>"
    )
    result = sentiment_client.strip_html(html_text)
    assert "<" not in result and ">" not in result
    assert "alert" not in result
    assert "color:red" not in result
    assert "Net income & revenue increased." in result


def test_strip_html_collapses_whitespace():
    result = sentiment_client.strip_html("<p>a</p>\n\n   <p>b</p>")
    assert result == "a b"


def test_analyze_sentiment_real_service_positive_text():
    result = sentiment_client.analyze_sentiment(
        "The company reported record profits and strong revenue growth, beating analyst expectations."
    )
    assert result["label"] == "positive"
    assert result["signal"] in ("Buy", "Strong Buy")
    assert -1.0 <= result["score"] <= 1.0


def test_analyze_sentiment_service_down_raises_clear_error():
    original_url = sentiment_client.SENTIMENT_SERVICE_URL
    sentiment_client.SENTIMENT_SERVICE_URL = "http://127.0.0.1:1/sentiment"
    try:
        sentiment_client.analyze_sentiment("test")
        raise AssertionError("서버가 없으면 SentimentServiceError가 발생해야 한다")
    except sentiment_client.SentimentServiceError as e:
        assert "sentiment_service" in str(e)
    finally:
        sentiment_client.SENTIMENT_SERVICE_URL = original_url


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS: {t.__name__}")
    print(f"\n총 {len(tests)}개 테스트 통과")
