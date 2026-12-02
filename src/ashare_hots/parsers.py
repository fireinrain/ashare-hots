"""Parsers turning raw platform payloads into ``HotStock`` records."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

import orjson

from ashare_hots.models import HotStock, PlatformKey

_DIGIT_RUN = re.compile(r"\d+")


def extract_code(value: object) -> str:
    """Extract a six-digit A-share code from a platform identifier.

    Args:
        value: Raw identifier such as ``SH600410`` or ``sz000158``.

    Returns:
        Six-digit A-share code, or an empty string when the input carries no
        six-digit code such as Hong Kong tickers.

    """
    text = str(value).strip()
    runs = _DIGIT_RUN.findall(text)
    if not runs:
        return ""
    longest = max(runs, key=len)
    return longest[-6:] if len(longest) >= 6 else ""


def _as_float(value: object) -> float | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def _as_positive_int(value: object) -> int | None:
    number = _as_float(value)
    if number is None or number <= 0:
        return None
    return int(number)


def _text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _iter_mapping(value: object) -> Iterable[Mapping[str, Any]]:
    if isinstance(value, list):
        return (item for item in value if isinstance(item, dict))
    return ()


def _iter_sequences(value: object) -> Iterable[Sequence[Any]]:
    if isinstance(value, list):
        return (item for item in value if isinstance(item, list))
    return ()


def _json_list(value: object) -> list[Mapping[str, Any]]:
    if not isinstance(value, str) or not value:
        return []
    try:
        parsed = orjson.loads(value)
    except orjson.JSONDecodeError:
        return []
    return (
        [item for item in parsed if isinstance(item, dict)]
        if isinstance(parsed, list)
        else []
    )


def parse_em(payload: Mapping[str, Any]) -> list[HotStock]:
    """Parse the Eastmoney stock rank payload.

    Args:
        payload: Decoded JSON with a ``data`` list ordered by rank.

    Returns:
        Stocks with rank taken from ``rk`` when valid, else list position.

    """
    stocks: list[HotStock] = []
    for index, item in enumerate(_iter_mapping(payload.get("data")), start=1):
        code = extract_code(item.get("sc", ""))
        if not code:
            continue
        stocks.append(
            HotStock(rank=_as_positive_int(item.get("rk")) or index, code=code)
        )
    return stocks


def parse_ths(payload: Mapping[str, Any]) -> list[HotStock]:
    """Parse the Tonghuashun hot stock payload.

    Args:
        payload: Decoded JSON with ``data.stock_list`` entries.

    Returns:
        Stocks carrying heat from ``rate`` and concept tags.

    """
    data = payload.get("data")
    stock_list = data.get("stock_list") if isinstance(data, dict) else None
    stocks: list[HotStock] = []
    for index, item in enumerate(_iter_mapping(stock_list), start=1):
        code = extract_code(item.get("code", ""))
        if not code:
            continue
        tag = item.get("tag")
        concepts = (
            [
                str(name)
                for name in (tag.get("concept_tag") or [])
                if isinstance(name, str) and name
            ]
            if isinstance(tag, dict)
            else []
        )
        stocks.append(
            HotStock(
                rank=_as_positive_int(item.get("order")) or index,
                code=code,
                name=_text(item.get("name")),
                heat=_as_float(item.get("rate")),
                concepts=concepts,
            )
        )
    return stocks


def parse_kpl(payload: Mapping[str, Any]) -> list[HotStock]:
    """Parse the Kaipanla popularity payload.

    Args:
        payload: Decoded JSON whose ``List`` rows look like
            ``[code, name, pct, flag, rank, 0, 0]``.

    Returns:
        Stocks with rank from the fifth column when it is a positive integer.

    """
    stocks: list[HotStock] = []
    for index, row in enumerate(_iter_sequences(payload.get("List")), start=1):
        if len(row) < 2:
            continue
        code = extract_code(row[0])
        if not code:
            continue
        rank = _as_positive_int(row[4]) if len(row) >= 5 else None
        stocks.append(
            HotStock(
                rank=rank or index,
                code=code,
                name=_text(row[1]),
                pct=_as_float(row[2]) if len(row) >= 3 else None,
            )
        )
    return stocks


def parse_tdx(payload: Sequence[Any]) -> list[HotStock]:
    """Parse the Tongdaxin payload laid out as header plus data rows.

    Args:
        payload: Decoded JSON list containing a header row whose cells are
            column names followed by string data rows.

    Returns:
        Stocks enriched with concepts, reason and consecutive-board text.

    """
    if not isinstance(payload, list):
        msg = "通达信返回结构应为列表"
        raise TypeError(msg)
    header: list[Any] | None = None
    rows: list[Sequence[Any]] = []
    for item in payload:
        if not isinstance(item, list) or not item:
            continue
        first = item[0]
        if isinstance(first, str) and "sec_code" in item:
            header = item
        elif isinstance(first, str) and first.lstrip("-").isdigit():
            rows.append(item)

    columns = (
        {str(name): position for position, name in enumerate(header)} if header else {}
    )

    def cell(row: Sequence[Any], name: str) -> object:
        position = columns.get(name)
        return row[position] if position is not None and position < len(row) else None

    stocks: list[HotStock] = []
    for index, row in enumerate(rows, start=1):
        code = extract_code(cell(row, "sec_code") or "")
        if not code:
            continue
        concepts = [
            str(entry["name"])
            for entry in _json_list(cell(row, "gnbk"))
            if entry.get("name")
        ]
        stocks.append(
            HotStock(
                rank=_as_positive_int(cell(row, "ranking")) or index,
                code=code,
                name=_text(cell(row, "stock_name")),
                pct=_as_float(cell(row, "chg")),
                price=_as_float(cell(row, "now_price")),
                concepts=concepts,
                reason=_text(cell(row, "reason")),
                board=_text(cell(row, "riseDay")),
            )
        )
    return stocks


def parse_xq(payload: Mapping[str, Any]) -> list[HotStock]:
    """Parse the Xueqiu hot stock payload.

    Args:
        payload: Decoded JSON with ``data.items`` ordered by rank.

    Returns:
        Stocks with popularity value as heat and change percentage.

    """
    data = payload.get("data")
    items = data.get("items") if isinstance(data, dict) else None
    stocks: list[HotStock] = []
    for index, item in enumerate(_iter_mapping(items), start=1):
        code = extract_code(item.get("code") or item.get("symbol") or "")
        if not code:
            continue
        stocks.append(
            HotStock(
                rank=index,
                code=code,
                name=_text(item.get("name")),
                price=_as_float(item.get("current")),
                pct=_as_float(item.get("chg")),
                heat=_as_float(item.get("value")),
            )
        )
    return stocks


def parse_cls(payload: Mapping[str, Any]) -> list[HotStock]:
    """Parse the Cailianshe hot stock payload.

    Args:
        payload: Decoded JSON with a ``data`` list ordered by rank.

    Returns:
        Stocks with change percentage and latest price.

    """
    stocks: list[HotStock] = []
    for index, item in enumerate(_iter_mapping(payload.get("data")), start=1):
        stock = item.get("stock")
        if not isinstance(stock, dict):
            continue
        code = extract_code(stock.get("StockID", ""))
        if not code:
            continue
        stocks.append(
            HotStock(
                rank=index,
                code=code,
                name=(_text(stock.get("name")) or "").replace(" ", "") or None,
                pct=_as_float(stock.get("RiseRange")),
                price=_as_float(stock.get("last")),
            )
        )
    return stocks


def parse_tgb(payload: Mapping[str, Any]) -> list[HotStock]:
    """Parse the Taoguba hot notice payload.

    Args:
        payload: Decoded JSON with a ``dto`` list carrying ``ranking``.

    Returns:
        Stocks enriched with concept tags, popularity and board text.

    """
    stocks: list[HotStock] = []
    for index, item in enumerate(_iter_mapping(payload.get("dto")), start=1):
        code = extract_code(item.get("fullCode", ""))
        if not code:
            continue
        concepts = [
            str(entry["gnName"])
            for entry in _iter_mapping(item.get("gnList"))
            if entry.get("gnName")
        ]
        stocks.append(
            HotStock(
                rank=_as_positive_int(item.get("ranking")) or index,
                code=code,
                name=_text(item.get("stockName")),
                heat=_as_float(item.get("popularValue")),
                concepts=concepts,
                reason=_text(item.get("reason")),
                board=_text(item.get("linkingBoard")),
            )
        )
    return stocks


def parse_dzh(payload: Mapping[str, Any]) -> list[HotStock]:
    """Parse the Dazhihui hot stock payload.

    Args:
        payload: Decoded JSON whose ``result`` rows map a symbol to a score.

    Returns:
        Stocks with the platform score stored as heat.

    """
    stocks: list[HotStock] = []
    for index, item in enumerate(_iter_mapping(payload.get("result")), start=1):
        if not item:
            continue
        symbol, score = next(iter(item.items()))
        code = extract_code(symbol)
        if not code:
            continue
        stocks.append(HotStock(rank=index, code=code, heat=_as_float(score)))
    return stocks


Parser = Callable[[Any], list[HotStock]]

PARSERS: dict[PlatformKey, Parser] = {
    "em": parse_em,
    "ths": parse_ths,
    "kpl": parse_kpl,
    "tdx": parse_tdx,
    "xq": parse_xq,
    "cls": parse_cls,
    "tgb": parse_tgb,
    "dzh": parse_dzh,
}
