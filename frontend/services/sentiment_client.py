"""
frontend/services/sentiment_client.py
sentiment_service(FastAPI + FinBERT, Encoder 계열)와 통신하는 클라이언트.

Streamlit 구동 시 8901 포트가 닫혀 있으면 uvicorn 백엔드를 백그라운드 프로세스로 자동 기동합니다.
"""

import html
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

SENTIMENT_SERVICE_URL = "http://127.0.0.1:8901/sentiment"
SIGNAL_ORDER = ["Strong Sell", "Sell", "Neutral", "Buy", "Strong Buy"]


class SentimentServiceError(Exception):
    """sentiment_service 호출 실패(서버 미기동 등)를 화면 레이어에 전달한다."""


def is_port_open(port: int = 8901) -> bool:
    """로컬호스트의 특정 포트가 열려 있는지 테스트한다."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) == 0


def ensure_backend_running():
    """8901 포트가 닫혀 있을 경우 uvicorn 백엔드 서비스를 자동으로 기동한다."""
    if not is_port_open(8901):
        current_dir = os.path.dirname(os.path.abspath(__file__))
        root_dir = os.path.abspath(os.path.join(current_dir, "..", ".."))
        backend_dir = os.path.join(root_dir, "backend")

        if os.path.exists(backend_dir):
            python_bin = sys.executable
            env = os.environ.copy()
            env["PYTHONPATH"] = backend_dir + os.pathsep + env.get("PYTHONPATH", "")
            try:
                # uvicorn 백그라운드 구동 (stdout/stderr는 무시)
                subprocess.Popen(
                    [python_bin, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8901"],
                    cwd=backend_dir,
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )
                
                # 백엔드가 소켓 연결을 수용하고 모델을 로드할 때까지 최대 15초간 헬스체크 대기
                for _ in range(30):
                    if is_port_open(8901):
                        break
                    time.sleep(0.5)
            except Exception as e:
                raise SentimentServiceError(f"감성분석 백엔드 자동 시작 실패: {e}")


def strip_html(text: str) -> str:
    """공시 미리보기 HTML에서 태그/스크립트/스타일/엔티티를 걷어내고 순수 텍스트만 남긴다."""
    text = re.sub(r"<script.*?</script>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def analyze_sentiment(text: str, timeout: int = 30) -> dict:
    """텍스트를 sentiment_service로 보내 감성점수 + 매수/매도 신호를 받는다. 백엔드가 꺼져 있으면 자동 실행한다."""
    ensure_backend_running()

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
            f"감성분석 서비스 연결 실패({e.reason})."
        ) from e
