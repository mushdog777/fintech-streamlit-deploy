"""
services/form4_parser.py
Form 3/4/5(임원·주요주주 지분변동 공시) 파싱 + 결정론적 요약 서비스.

**신규 기능** — 참고할 PoC 코드가 없어(files/에 Form 4 관련 PoC 없음), PoC-2의
네임스페이스 무관 XML 파싱 방식만 참고해 독립적으로 새로 작성했다.
요약문은 LLM 호출 없이 파싱된 필드를 그대로 조합해 만든다(더미/생성 데이터 없음).

SEC는 이 XML도 13F처럼 렌더링 경로(xslF345X0N/formN.xml)와 원본 데이터 경로
(accession 루트의 formN.xml)를 분리해서 제공한다. get_filings()가 돌려주는
document_url은 렌더링 경로이므로, 원본 데이터는 그 파일명만 accession 루트로
옮겨서 가져온다.
"""

import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

from services.edgar_search import USER_AGENT, EdgarError, _bucket

# SEC 공식 Form 4 거래코드 표 중 실무에서 흔한 코드만 (전체 목록은 SEC 지침 참고)
TRANSACTION_CODE_LABELS = {
    "P": "시장 매수",
    "S": "시장 매도",
    "A": "부여/취득",
    "D": "이전 처분",
    "F": "세금 원천징수",
    "M": "파생상품 행사/전환",
    "C": "전환",
    "G": "증여",
    "X": "옵션 행사(내가격)",
    "W": "유언/상속에 의한 취득/처분",
}

# 실제 시장 매수/매도로 볼 수 있는 코드만 (나머지는 세금·행사·증여 등 비시장성 거래)
MARKET_CODES = {"P", "S"}


class Form4Error(Exception):
    """Form 3/4/5 파싱 실패를 화면 레이어에 전달한다."""


def get_raw_xml_url(cik: str, accession_number: str, primary_document: str) -> str:
    """렌더링용 primary_document 경로(xslF345X0N/formN.xml)에서 원본 데이터 파일명만 뽑아
    accession 루트 경로로 바꾼다."""
    cik_int = str(int(cik))
    acc_nodash = accession_number.replace("-", "")
    raw_filename = primary_document.rsplit("/", 1)[-1]
    return f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{raw_filename}"


def _text(elem: ET.Element, path: str) -> str | None:
    node = elem.find(path)
    return node.text if node is not None else None


def parse_form4(xml_text: str) -> dict:
    root = ET.fromstring(xml_text)
    if root.tag != "ownershipDocument":
        raise Form4Error(f"Form 3/4/5 문서가 아닙니다 (root tag: {root.tag})")

    issuer = {
        "cik": _text(root, "issuer/issuerCik"),
        "name": _text(root, "issuer/issuerName"),
        "ticker": _text(root, "issuer/issuerTradingSymbol"),
    }
    owner = {
        "name": _text(root, "reportingOwner/reportingOwnerId/rptOwnerName"),
        "is_officer": _text(root, "reportingOwner/reportingOwnerRelationship/isOfficer") == "true",
        "is_director": _text(root, "reportingOwner/reportingOwnerRelationship/isDirector") == "true",
        "is_ten_percent_owner": _text(root, "reportingOwner/reportingOwnerRelationship/isTenPercentOwner") == "true",
        "officer_title": _text(root, "reportingOwner/reportingOwnerRelationship/officerTitle"),
    }

    transactions = []
    for table_label, table_tag in (("비파생증권", "nonDerivativeTable"), ("파생증권", "derivativeTable")):
        table = root.find(table_tag)
        if table is None:
            continue
        for tx in table:
            code = _text(tx, "transactionCoding/transactionCode")
            shares_text = _text(tx, "transactionAmounts/transactionShares/value")
            price_text = _text(tx, "transactionAmounts/transactionPricePerShare/value")
            transactions.append({
                "table": table_label,
                "security": _text(tx, "securityTitle/value"),
                "date": _text(tx, "transactionDate/value"),
                "code": code,
                "code_label": TRANSACTION_CODE_LABELS.get(code, code or "-"),
                "is_market_transaction": code in MARKET_CODES,
                "shares": float(shares_text) if shares_text else None,
                "price_per_share": float(price_text) if price_text else None,
                "acquired_disposed": _text(tx, "transactionAmounts/transactionAcquiredDisposedCode/value"),
                "shares_owned_after": _text(tx, "postTransactionAmounts/sharesOwnedFollowingTransaction/value"),
            })

    return {"issuer": issuer, "reporting_owner": owner, "transactions": transactions}


def summarize(parsed: dict) -> dict:
    """파싱된 필드를 그대로 조합한 결정론적 요약 (LLM 미사용).

    매수/매도 판단에 참고하도록 "시장성 거래(P/S)"와 "전체 거래(파생상품 행사·세금
    원천징수 등 포함)"를 분리해서 계산하고, 그 차이를 한국어 해석 문장으로 덧붙인다.
    """
    txs = parsed["transactions"]
    acquired = sum(t["shares"] or 0 for t in txs if t["acquired_disposed"] == "A")
    disposed = sum(t["shares"] or 0 for t in txs if t["acquired_disposed"] == "D")

    market_txs = [t for t in txs if t["is_market_transaction"]]
    market_acquired = sum(t["shares"] or 0 for t in market_txs if t["acquired_disposed"] == "A")
    market_disposed = sum(t["shares"] or 0 for t in market_txs if t["acquired_disposed"] == "D")

    owner = parsed["reporting_owner"]
    issuer = parsed["issuer"]
    role = owner["officer_title"] or (
        "이사" if owner["is_director"] else "10% 이상 주주" if owner["is_ten_percent_owner"] else "내부자"
    )
    text = (
        f"{owner['name']}({role})가 {issuer['name']}({issuer['ticker']}) 지분 변동을 "
        f"총 {len(txs)}건 신고했습니다. "
        f"취득 {acquired:,.0f}주, 처분 {disposed:,.0f}주 (순변동 {acquired - disposed:+,.0f}주)."
    )

    if not market_txs:
        interpretation = (
            "이 공시의 거래는 모두 파생상품 행사·세금 원천징수 등 비시장성 거래로, "
            "실제 시장 매수/매도 신호로 보기는 어렵습니다."
        )
    elif market_acquired > market_disposed:
        interpretation = (
            f"시장에서 직접 {market_acquired:,.0f}주를 매수했습니다({role} 기준). "
            "내부자의 자발적 시장 매수는 통상 긍정적 신호로 해석됩니다."
        )
    elif market_disposed > market_acquired:
        interpretation = (
            f"시장에서 직접 {market_disposed:,.0f}주를 매도했습니다. "
            "다만 내부자 매도는 개인 자금 필요 등 다른 이유일 수 있어 매수보다 신호 강도가 약합니다."
        )
    else:
        interpretation = "시장 매수와 매도 규모가 비슷해 뚜렷한 방향성 신호는 없습니다."

    return {
        "text": text,
        "acquired_shares": acquired,
        "disposed_shares": disposed,
        "net_shares": acquired - disposed,
        "market_acquired_shares": market_acquired,
        "market_disposed_shares": market_disposed,
        "market_net_shares": market_acquired - market_disposed,
        "interpretation": interpretation,
    }


def get_form4_summary(cik: str, accession_number: str, primary_document: str) -> dict:
    url = get_raw_xml_url(cik, accession_number, primary_document)

    _bucket.wait_for_slot()
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_text = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raise EdgarError(f"Form 4 원문 요청 실패: HTTP {e.code}") from e
    except urllib.error.URLError as e:
        raise EdgarError(f"Form 4 원문 연결 실패: {e.reason}") from e

    parsed = parse_form4(xml_text)
    parsed["summary"] = summarize(parsed)
    return parsed


def get_insider_activity_trend(cik: str, filings: list[dict], limit: int = 10) -> list[dict]:
    """같은 회사의 최근 Form 3/4/5 공시를 파싱해 신고일별 취득/처분 요약 목록을 만든다.

    복수 내부자의 매수/매도 방향이 겹치는지(군집 매매)는 단건 공시보다 매수/매도
    판단에 더 참고가 되는 정보라 별도로 뽑았다. filings는 호출자가 이미 조회한
    edgar_search.get_filings() 결과를 그대로 넘겨받는다(중복 조회 방지).
    """
    form345 = [f for f in filings if f["form"].split("/")[0] in ("3", "4", "5")][:limit]
    rows = []
    for f in form345:
        try:
            parsed = get_form4_summary(cik, f["accession_number"], f["primary_document"])
        except (EdgarError, Form4Error):
            continue
        s = parsed["summary"]
        rows.append({
            "filing_date": f["filing_date"],
            "form": f["form"],
            "owner": parsed["reporting_owner"]["name"],
            "acquired_shares": s["acquired_shares"],
            "disposed_shares": s["disposed_shares"],
            "net_shares": s["net_shares"],
            "market_net_shares": s["market_net_shares"],
        })
    return rows


def summarize_trend(rows: list[dict]) -> str:
    """최근 내부자 거래 목록을 한국어 해석 문장으로 요약한다 (LLM 미사용)."""
    if not rows:
        return "최근 내부자 거래 신고가 없습니다."

    buy_filings = sum(1 for r in rows if r["net_shares"] > 0)
    sell_filings = sum(1 for r in rows if r["net_shares"] < 0)
    market_net_total = sum(r["market_net_shares"] for r in rows)

    if buy_filings > sell_filings:
        trend = "내부자 순매수 신고가 더 많아 긍정적 신호로 해석될 수 있습니다."
    elif sell_filings > buy_filings:
        trend = "내부자 순매도 신고가 더 많아 주의가 필요할 수 있습니다."
    else:
        trend = "매수/매도 신고 건수가 비슷해 뚜렷한 방향성은 없습니다."

    return (
        f"최근 {len(rows)}건의 내부자 신고 중 순매수 {buy_filings}건, 순매도 {sell_filings}건. {trend} "
        f"이 중 실제 시장 매수/매도(P/S)만 합산한 순변동은 {market_net_total:+,.0f}주입니다."
    )
