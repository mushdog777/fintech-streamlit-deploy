"""
backend/download_model.py
tabularisai/multilingual-sentiment-analysis 모델을 HuggingFace에서 다운로드하여 로컬 캐시 디렉터리에 저장하는 스크립트.
"""

import os
from pathlib import Path
from transformers import AutoTokenizer, AutoModelForSequenceClassification

DEST = Path(__file__).parent / "finbert_local"


def download() -> None:
    DEST.mkdir(exist_ok=True)
    model_name = "tabularisai/multilingual-sentiment-analysis"
    print(f"HuggingFace에서 {model_name} 모델 파일 다운로드 중...")

    # AutoModel 및 AutoTokenizer를 통해 공식 가중치 및 토크나이저 다운로드
    model = AutoModelForSequenceClassification.from_pretrained(model_name)
    tokenizer = AutoTokenizer.from_pretrained(model_name)

    # 로컬 디렉터리에 공식 세이브 구조로 보존
    model.save_pretrained(DEST)
    tokenizer.save_pretrained(DEST)
    print(f"완료: {model_name} 모델이 {DEST} 폴더에 정상 저장되었습니다.")


if __name__ == "__main__":
    download()
