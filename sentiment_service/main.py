"""
sentiment_service/main.py
ProsusAI/finbert 기반 금융 텍스트 감성분석 FastAPI 서버 (Encoder 계열, CPU 추론).

감성 점수(양성 확률 - 음성 확률)를 매수/매도 신호로 변환하는 임계값 로직을 포함한다.
sec-analyzer 앱(Streamlit)과는 별도 프로세스로 띄우고 HTTP로 통신한다
(services/sentiment_client.py 참고).

huggingface.co 접속이 막힌 네트워크에서는 download_model.py로 modelscope.cn 미러에서
받아둔 finbert_local/ 디렉터리를 자동으로 사용한다 (Hub 접속 불필요, README 참고).
FINBERT_MODEL_PATH 환경변수로 다른 위치나 Hub 저장소 ID를 강제 지정할 수도 있다.
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from transformers import pipeline

_LOCAL_MODEL_DIR = Path(__file__).parent / "finbert_local"
_DEFAULT_MODEL_SOURCE = str(_LOCAL_MODEL_DIR) if _LOCAL_MODEL_DIR.exists() else "ProsusAI/finbert"
MODEL_SOURCE = os.environ.get("FINBERT_MODEL_PATH", _DEFAULT_MODEL_SOURCE)

_classifier = None

# ponytail: 라벨된 데이터로 튜닝하기 전까지의 시작점 임계값. 실측 후 조정 필요.
SIGNAL_THRESHOLDS = [
    (-1.01, -0.6, "Strong Sell"),
    (-0.6, -0.2, "Sell"),
    (-0.2, 0.2, "Neutral"),
    (0.2, 0.6, "Buy"),
    (0.6, 1.01, "Strong Buy"),
]


def score_to_signal(score: float) -> str:
    for low, high, label in SIGNAL_THRESHOLDS:
        if low <= score < high:
            return label
    return "Neutral"


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _classifier
    _classifier = pipeline("text-classification", model=MODEL_SOURCE, top_k=None, device=-1)
    yield


app = FastAPI(title="SEC 감성분석 서비스 (FinBERT)", lifespan=lifespan)


class SentimentRequest(BaseModel):
    text: str


class SentimentResponse(BaseModel):
    label: str
    positive: float
    negative: float
    neutral: float
    score: float
    signal: str


@app.post("/sentiment", response_model=SentimentResponse)
def analyze_sentiment(req: SentimentRequest) -> SentimentResponse:
    text = req.text.strip()
    if not text:
        raise HTTPException(400, "text가 비어있습니다")

    # FinBERT 최대 토큰 512 — 넘으면 앞부분만 사용
    result = _classifier(text, truncation=True, max_length=512)[0]
    probs = {r["label"]: r["score"] for r in result}
    score = probs.get("positive", 0.0) - probs.get("negative", 0.0)
    top_label = max(probs, key=probs.get)

    return SentimentResponse(
        label=top_label,
        positive=probs.get("positive", 0.0),
        negative=probs.get("negative", 0.0),
        neutral=probs.get("neutral", 0.0),
        score=score,
        signal=score_to_signal(score),
    )


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL_SOURCE}
