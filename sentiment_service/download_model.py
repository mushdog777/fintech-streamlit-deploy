"""
sentiment_service/download_model.py
huggingface.co가 막힌 네트워크에서 ProsusAI/finbert 가중치를 받기 위한 스크립트.

modelscope.cn(알리바바의 독립 모델 허브)에 ProsusAI/finbert가 그대로 미러링되어
있어 이걸 사용한다 — huggingface.co/CDN을 전혀 거치지 않는다. config.json에
id2label={0:positive,1:negative,2:neutral}이 포함된 최신 포맷임을 직접 확인했다
(GitHub의 ProsusAI/finBERT repo는 소스코드만 있고 가중치 파일 자체가 없다 —
config.json도 라벨 정보 없는 구버전 포맷이라 finbert/utils.py의 get_labels()로
라벨 순서만 교차 확인하는 데 썼다).

pytorch_model.bin(~438MB)은 연결이 끊기기 쉬워서 Range 헤더로 이어받기 + 재시도를 한다.
받은 파일은 finbert_local/에 저장되고, main.py가 이 디렉터리를 자동으로 사용한다.
"""

import urllib.error
import urllib.request
from pathlib import Path

REPO = "ProsusAI/finbert"
FILES = ["config.json", "pytorch_model.bin", "special_tokens_map.json", "tokenizer_config.json", "vocab.txt"]
BASE_URL = f"https://modelscope.cn/api/v1/models/{REPO}/repo?Revision=master&FilePath="
DEST = Path(__file__).parent / "finbert_local"
MAX_ATTEMPTS = 15
CHUNK_SIZE = 1024 * 1024  # 1MB


def _remote_size(url: str) -> int:
    req = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return int(resp.headers.get("Content-Length", 0))


def _download_with_resume(url: str, dest_path: Path) -> None:
    expected_size = _remote_size(url)

    for attempt in range(1, MAX_ATTEMPTS + 1):
        have = dest_path.stat().st_size if dest_path.exists() else 0
        if expected_size and have >= expected_size:
            return

        req = urllib.request.Request(url)
        if have:
            req.add_header("Range", f"bytes={have}-")
        mode = "ab" if have else "wb"

        try:
            with urllib.request.urlopen(req, timeout=60) as resp, open(dest_path, mode) as f:
                while chunk := resp.read(CHUNK_SIZE):
                    f.write(chunk)
        except (TimeoutError, ConnectionError, OSError, urllib.error.URLError) as e:
            got = dest_path.stat().st_size if dest_path.exists() else 0
            pct = f"{got / expected_size * 100:.1f}%" if expected_size else f"{got:,} bytes"
            print(f"  연결 끊김({e}), {pct}까지 받음 — 재시도 {attempt}/{MAX_ATTEMPTS}")
            continue

    final_size = dest_path.stat().st_size if dest_path.exists() else 0
    if expected_size and final_size < expected_size:
        raise RuntimeError(
            f"{dest_path.name} 다운로드 실패: {MAX_ATTEMPTS}번 재시도 후에도 "
            f"{final_size:,}/{expected_size:,} bytes만 받음"
        )


def download() -> None:
    DEST.mkdir(exist_ok=True)
    for name in FILES:
        dest_path = DEST / name
        url = BASE_URL + name
        expected = _remote_size(url)
        have = dest_path.stat().st_size if dest_path.exists() else 0
        if expected and have >= expected:
            print(f"이미 있음, 건너뜀: {name}")
            continue

        print(f"다운로드 중: {name} ({expected:,} bytes) ...")
        _download_with_resume(url, dest_path)
        print(f"  완료: {name} ({dest_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    download()
    print(f"\n모든 파일을 {DEST}에 저장했습니다.")
    print("main.py는 이 디렉터리를 자동으로 사용합니다 (FINBERT_MODEL_PATH 환경변수로 재정의 가능).")
