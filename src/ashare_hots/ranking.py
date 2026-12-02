"""Consensus ranking across platform hot lists."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ashare_hots.config import ORDER, PLATFORMS
from ashare_hots.models import AggregateStock, HotStock, PlatformKey

ALGORITHM = "avg-rank (mean of present platform ranks; more platforms first)"
DEFAULT_MIN_PLATFORMS = 3

_DETAIL_FIELDS = ("name", "price", "pct", "concepts", "reason", "board")


def build_rank_index(
    results: Mapping[PlatformKey, Sequence[HotStock]],
) -> dict[str, dict[PlatformKey, int]]:
    """Collect per-stock platform ranks, honouring each platform depth.

    Args:
        results: Parsed stocks per platform key.

    Returns:
        Mapping of stock code to its rank on every platform that listed it.

    """
    index: dict[str, dict[PlatformKey, int]] = {}
    for key in ORDER:
        depth = PLATFORMS[key].depth
        for stock in results.get(key, ()):
            if not stock.code or stock.rank > depth:
                continue
            index.setdefault(stock.code, {})[key] = stock.rank
    return index


def _merge_details(results: Mapping[PlatformKey, Sequence[HotStock]]) -> dict[str, Any]:
    details: dict[str, dict[str, Any]] = {}
    for key in ORDER:
        for stock in results.get(key, ()):
            if not stock.code:
                continue
            merged = details.setdefault(stock.code, {})
            for name in _DETAIL_FIELDS:
                if merged.get(name):
                    continue
                value = getattr(stock, name)
                if value:
                    merged[name] = value
    return details


def fill_names(
    results: Mapping[PlatformKey, Sequence[HotStock]],
) -> dict[PlatformKey, list[HotStock]]:
    """Backfill missing stock names using names seen on other platforms.

    Args:
        results: Parsed stocks per platform key.

    Returns:
        Copy of the results where entries without a name inherit one from any
        platform that resolved the same code.

    """
    names = {
        code: details["name"]
        for code, details in _merge_details(results).items()
        if details.get("name")
    }
    return {
        key: [
            stock
            if stock.name or stock.code not in names
            else stock.model_copy(update={"name": names[stock.code]})
            for stock in stocks
        ]
        for key, stocks in results.items()
    }


def _best_platforms(ranks: Mapping[PlatformKey, int | None]) -> list[str]:
    present = [rank for rank in ranks.values() if rank is not None]
    if not present:
        return []
    best = min(present)
    return [PLATFORMS[key].label for key, rank in ranks.items() if rank == best]


def aggregate(
    results: Mapping[PlatformKey, Sequence[HotStock]],
    top_n: int = 10,
    min_platforms: int = DEFAULT_MIN_PLATFORMS,
) -> list[AggregateStock]:
    """Rank stocks by consensus across platforms.

    A stock qualifies when it appears on at least ``min_platforms`` platforms.
    Its score is the mean of those ranks, so lower is hotter; ties are broken
    by the number of platforms listing it.

    Args:
        results: Parsed stocks per platform key.
        top_n: Maximum number of aggregated stocks to return.
        min_platforms: Minimum number of platforms a stock must appear on.

    Returns:
        Aggregated stocks sorted from hottest to coldest, ranked from 1.

    Raises:
        ValueError: If ``top_n`` or ``min_platforms`` is not positive.

    """
    if top_n < 1:
        msg = "top_n 必须为正整数"
        raise ValueError(msg)
    if min_platforms < 1:
        msg = "min_platforms 必须为正整数"
        raise ValueError(msg)

    index = build_rank_index(results)
    details = _merge_details(results)
    candidates = sorted(
        (sum(ranks.values()) / len(ranks), -len(ranks), code)
        for code, ranks in index.items()
        if len(ranks) >= min_platforms
    )

    aggregated: list[AggregateStock] = []
    for position, (avg, negative_count, code) in enumerate(candidates[:top_n], start=1):
        ranks: dict[PlatformKey, int | None] = {
            key: index[code].get(key) for key in ORDER
        }
        detail = details.get(code, {})
        aggregated.append(
            AggregateStock(
                rank=position,
                code=code,
                name=detail.get("name"),
                avg_rank=round(avg, 2),
                platform_count=-negative_count,
                ranks=ranks,
                best_platforms=_best_platforms(ranks),
                price=detail.get("price"),
                pct=detail.get("pct"),
                concepts=detail.get("concepts") or [],
                reason=detail.get("reason"),
                board=detail.get("board"),
            )
        )
    return aggregated
