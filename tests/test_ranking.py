"""Tests for the consensus ranking algorithm."""

from __future__ import annotations

import pytest

from ashare_hots.config import ORDER
from ashare_hots.models import HotStock, PlatformKey
from ashare_hots.ranking import aggregate, build_rank_index, fill_names


def _stock(code: str, rank: int, name: str | None = None) -> HotStock:
    return HotStock(rank=rank, code=code, name=name)


def test_build_rank_index_collects_present_platforms() -> None:
    results: dict[PlatformKey, list[HotStock]] = {
        "em": [_stock("600410", 1), _stock("000158", 2)],
        "ths": [_stock("000158", 3)],
    }
    index = build_rank_index(results)
    assert index["600410"] == {"em": 1}
    assert index["000158"] == {"em": 2, "ths": 3}


def test_build_rank_index_drops_rows_beyond_depth() -> None:
    results: dict[PlatformKey, list[HotStock]] = {
        "cls": [_stock("600410", 31), _stock("000158", 5)],
    }
    index = build_rank_index(results)
    assert "600410" not in index
    assert index["000158"] == {"cls": 5}


def test_aggregate_requires_minimum_platforms() -> None:
    results: dict[PlatformKey, list[HotStock]] = {
        "em": [_stock("600410", 1)],
        "ths": [_stock("600410", 2)],
    }
    assert aggregate(results, min_platforms=3) == []
    assert aggregate(results, min_platforms=2)[0].code == "600410"


def test_aggregate_orders_by_mean_rank() -> None:
    results: dict[PlatformKey, list[HotStock]] = {
        "em": [_stock("600410", 1), _stock("000158", 4)],
        "ths": [_stock("000158", 2), _stock("600410", 9)],
        "kpl": [_stock("600410", 3), _stock("000158", 6)],
    }
    ranked = aggregate(results, top_n=2, min_platforms=3)
    assert [stock.code for stock in ranked] == ["000158", "600410"]
    assert ranked[0].avg_rank == pytest.approx(4.0)
    assert ranked[1].avg_rank == pytest.approx(round(13 / 3, 2))
    assert ranked[0].platform_count == 3


def test_aggregate_breaks_ties_by_platform_count() -> None:
    results: dict[PlatformKey, list[HotStock]] = {
        "em": [_stock("600410", 5), _stock("000158", 5)],
        "ths": [_stock("600410", 5)],
        "kpl": [_stock("000158", 5)],
        "tdx": [_stock("000158", 5)],
    }
    ranked = aggregate(results, top_n=2, min_platforms=2)
    assert ranked[0].code == "000158"
    assert ranked[0].platform_count == 3


def test_aggregate_marks_best_platforms() -> None:
    results: dict[PlatformKey, list[HotStock]] = {
        "em": [_stock("600410", 1)],
        "ths": [_stock("600410", 1)],
        "kpl": [_stock("600410", 7)],
    }
    stock = aggregate(results, min_platforms=3)[0]
    assert stock.best_platforms == ["东财", "同花顺"]
    assert stock.ranks["em"] == 1
    assert stock.ranks["kpl"] == 7
    assert stock.ranks["dzh"] is None


def test_aggregate_enriches_details_from_any_platform() -> None:
    results: dict[PlatformKey, list[HotStock]] = {
        "em": [_stock("600410", 1)],
        "tdx": [
            HotStock(
                rank=2,
                code="600410",
                name="华胜天成",
                price=26.18,
                pct=10.0,
                concepts=["CPO概念"],
                reason="华为算力",
                board="4天3板",
            )
        ],
        "ths": [_stock("600410", 3)],
    }
    stock = aggregate(results, min_platforms=3)[0]
    assert stock.name == "华胜天成"
    assert stock.price == pytest.approx(26.18)
    assert stock.concepts == ["CPO概念"]
    assert stock.board == "4天3板"


@pytest.mark.parametrize(("top_n", "min_platforms"), [(0, 3), (10, 0), (-1, 3)])
def test_aggregate_rejects_invalid_arguments(top_n: int, min_platforms: int) -> None:
    with pytest.raises(ValueError):
        aggregate({}, top_n=top_n, min_platforms=min_platforms)


def test_fill_names_backfills_from_other_platforms() -> None:
    results: dict[PlatformKey, list[HotStock]] = {
        "em": [_stock("600410", 1), _stock("999999", 2)],
        "ths": [HotStock(rank=1, code="600410", name="华胜天成")],
    }
    named = fill_names(results)
    assert named["em"][0].name == "华胜天成"
    assert named["em"][1].name is None
    assert named["ths"][0].name == "华胜天成"


def test_fill_names_keeps_existing_names() -> None:
    results: dict[PlatformKey, list[HotStock]] = {
        "em": [HotStock(rank=1, code="600410", name="东财名")],
        "ths": [HotStock(rank=1, code="600410", name="同花顺名")],
    }
    named = fill_names(results)
    assert named["em"][0].name == "东财名"
    assert named["ths"][0].name == "同花顺名"


def test_aggregate_returns_every_platform_key() -> None:
    results: dict[PlatformKey, list[HotStock]] = {
        "em": [_stock("600410", 1)],
        "ths": [_stock("600410", 2)],
        "kpl": [_stock("600410", 3)],
    }
    stock = aggregate(results, min_platforms=3)[0]
    assert list(stock.ranks) == list(ORDER)
