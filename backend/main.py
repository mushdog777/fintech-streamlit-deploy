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

    # 1. 텍스트를 단어 단위로 쪼개서 약 350단어씩 최대 3개 청크 추출 (연산량/시간 제한 보존)
    words = text.split()
    chunk_word_size = 350
    chunks = []
    for i in range(0, len(words), chunk_word_size):
        chunk_text = " ".join(words[i:i+chunk_word_size])
        chunks.append(chunk_text)
        if len(chunks) >= 3:  # 최대 3개 청크만 골고루 슬라이싱하여 CPU 연산 한계 보장
            break

    if not chunks:
        chunks = [text]

    # 2. 각 청크별 FinBERT 분류 실행 및 결과 취합
    all_results = []
    for chunk in chunks:
        res = _classifier(chunk, truncation=True, max_length=512)[0]
        probs = {r["label"].lower(): r["score"] for r in res}
        all_results.append(probs)

    # 3. 각 라벨 확률의 평균값 도출 (5단계 감성 라벨 대응)
    avg_probs = {
        "very positive": 0.0,
        "positive": 0.0,
        "neutral": 0.0,
        "negative": 0.0,
        "very negative": 0.0
    }
    for probs in all_results:
        for k in avg_probs.keys():
            avg_probs[k] += probs.get(k, 0.0)

    n = len(all_results)
    for k in avg_probs.keys():
        avg_probs[k] /= n

    # 4. 중립 제외 긍정/부정 상대적 비율 재배치 및 노이즈 방지 스무딩 스코어링
    pos = avg_probs["positive"] + avg_probs["very positive"]
    neg = avg_probs["negative"] + avg_probs["very negative"]
    denom = pos + neg

    if denom > 0.001:
        pos_ratio = pos / denom
        neg_ratio = neg / denom
        alpha = 0.15
        score = (pos - neg) / (denom + alpha)
    else:
        pos_ratio = 0.0
        neg_ratio = 0.0
        score = 0.0

    signal = score_to_signal(score)
    top_label = max(avg_probs, key=avg_probs.get).title()  # 첫 글자 대문자화

    return SentimentResponse(
        label=top_label,
        positive=pos_ratio,
        negative=neg_ratio,
        neutral=0.0,
        score=score,
        signal=signal,
    )


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL_SOURCE}
