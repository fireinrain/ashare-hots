"""Tests for the platform payload parsers."""

from __future__ import annotations

from typing import Any

import pytest

from ashare_hots.config import ORDER, PLATFORMS
from ashare_hots.models import PlatformKey
from ashare_hots.parsers import PARSERS, extract_code


@pytest.mark.parametrize("key", ORDER)
def test_parser_returns_rows(key: PlatformKey, raw_payloads: dict[str, Any]) -> None:
    stocks = PARSERS[key](raw_payloads[key])
    assert stocks
    assert all(stock.code.isdigit() and len(stock.code) == 6 for stock in stocks)


@pytest.mark.parametrize("key", ORDER)
def test_parser_respects_platform_depth(
    key: PlatformKey, raw_payloads: dict[str, Any]
) -> None:
    stocks = PARSERS[key](raw_payloads[key])
    assert len(stocks) >= min(PLATFORMS[key].depth, len(stocks))
    assert all(stock.rank >= 1 for stock in stocks)


def test_extract_code_handles_prefixes() -> None:
    assert extract_code("SH600410") == "600410"
    assert extract_code("sz000158") == "000158"
    assert extract_code("gssh0600410") == "600410"
    assert extract_code(" 600410 ") == "600410"


def test_extract_code_returns_empty_for_non_a_share_tickers() -> None:
    assert extract_code("00700") == ""
    assert extract_code("ABC") == ""


def test_parse_em_uses_reported_rank(raw_payloads: dict[str, Any]) -> None:
    stocks = PARSERS["em"](raw_payloads["em"])
    assert stocks[0].rank == 1
    assert stocks[0].code == "600410"


def test_parse_ths_carries_heat_and_concepts(raw_payloads: dict[str, Any]) -> None:
    stock = PARSERS["ths"](raw_payloads["ths"])[0]
    assert stock.code == "002242"
    assert stock.name == "九阳股份"
    assert stock.heat == pytest.approx(1116396.0)
    assert stock.concepts


def test_parse_kpl_reads_rank_column(raw_payloads: dict[str, Any]) -> None:
    stocks = PARSERS["kpl"](raw_payloads["kpl"])
    assert [stock.rank for stock in stocks[:3]] == [1, 2, 3]
    assert stocks[0].pct == pytest.approx(10.0)


def test_parse_tdx_reads_named_columns(raw_payloads: dict[str, Any]) -> None:
    stock = PARSERS["tdx"](raw_payloads["tdx"])[0]
    assert stock.code == "600410"
    assert stock.name == "华胜天成"
    assert stock.price == pytest.approx(26.18)
    assert stock.pct == pytest.approx(10.0)
    assert stock.board == "4天3板"
    assert "CPO概念" in stock.concepts
    assert stock.reason


def test_parse_xq_reads_items(raw_payloads: dict[str, Any]) -> None:
    stock = PARSERS["xq"](raw_payloads["xq"])[0]
    assert stock.code == "688801"
    assert stock.name == "燧原科技-U"
    assert stock.heat == pytest.approx(6906.0)


def test_parse_cls_reads_nested_stock(raw_payloads: dict[str, Any]) -> None:
    stock = PARSERS["cls"](raw_payloads["cls"])[0]
    assert stock.code == "000158"
    assert stock.name == "常山北明"
    assert stock.price == pytest.approx(20.33)


def test_parse_tgb_reads_concepts(raw_payloads: dict[str, Any]) -> None:
    stock = PARSERS["tgb"](raw_payloads["tgb"])[0]
    assert stock.code == "000158"
    assert stock.board == "5连板"
    assert "云计算" in stock.concepts
    assert stock.reason


def test_parse_dzh_reads_scores(raw_payloads: dict[str, Any]) -> None:
    stocks = PARSERS["dzh"](raw_payloads["dzh"])
    assert stocks[0].code == "600410"
    assert stocks[0].heat == pytest.approx(17353.6201)
    assert [stock.rank for stock in stocks[:3]] == [1, 2, 3]


def test_parsers_tolerate_empty_payloads() -> None:
    assert PARSERS["em"]({}) == []
    assert PARSERS["ths"]({"data": {}}) == []
    assert PARSERS["kpl"]({"List": []}) == []
    assert PARSERS["tdx"]([]) == []
    assert PARSERS["xq"]({"data": {"items": []}}) == []
    assert PARSERS["cls"]({"data": []}) == []
    assert PARSERS["tgb"]({"dto": []}) == []
    assert PARSERS["dzh"]({"result": []}) == []
