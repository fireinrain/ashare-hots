"""Pydantic models describing hot stock rankings and snapshots."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PlatformKey = Literal["em", "ths", "kpl", "tdx", "xq", "cls", "tgb", "dzh"]


class PlatformStatus(StrEnum):
    """Fetch outcome of a single platform."""

    OK = "ok"
    DISABLED = "disabled"
    EMPTY = "empty"
    FAIL = "fail"


class HotStock(BaseModel):
    """One stock entry taken from a platform ranking.

    Attributes:
        rank: Position inside the platform ranking, 1 is the hottest.
        code: Six-digit A-share code without exchange prefix.
        name: Stock name when the platform exposes it.
        price: Latest price when the platform payload carries it.
        pct: Change percentage when the platform payload carries it.
        heat: Platform-native popularity score, unit differs per platform.
        concepts: Concept or sector tags attached to the stock.
        reason: Short reason or analysis note from the platform.
        board: Consecutive limit-up description such as ``5连板``.

    """

    model_config = ConfigDict(frozen=True)

    rank: int = Field(ge=1)
    code: str
    name: str | None = None
    price: float | None = None
    pct: float | None = None
    heat: float | None = None
    concepts: list[str] = Field(default_factory=list)
    reason: str | None = None
    board: str | None = None


class PlatformResult(BaseModel):
    """Parsed ranking of one platform together with its fetch status."""

    model_config = ConfigDict(frozen=True)

    key: PlatformKey
    label: str
    depth: int
    status: PlatformStatus
    error: str | None = None
    stocks: list[HotStock] = Field(default_factory=list)

    @property
    def status_text(self) -> str:
        """Return the status string used by the JSON payload contract.

        Returns:
            ``ok``, ``disabled``, ``empty`` or ``fail: <reason>``.

        """
        if self.status is PlatformStatus.FAIL and self.error:
            return f"fail: {self.error}"
        return self.status.value

    def top(self, n: int = 10) -> list[HotStock]:
        """Return the leading ``n`` stocks of this platform ranking.

        Args:
            n: Number of entries to keep.

        Returns:
            Leading slice of the platform ranking.

        """
        return self.stocks[:n]


class AggregateStock(BaseModel):
    """A stock ranked by the multi-platform consensus score."""

    model_config = ConfigDict(frozen=True)

    rank: int = Field(ge=1)
    code: str
    name: str | None = None
    avg_rank: float
    platform_count: int
    ranks: dict[PlatformKey, int | None]
    best_platforms: list[str]
    price: float | None = None
    pct: float | None = None
    concepts: list[str] = Field(default_factory=list)
    reason: str | None = None
    board: str | None = None


class HealthReport(BaseModel):
    """Result of the source self-check.

    Attributes:
        config_source: Human readable origin of the active configuration.
        platforms: Per-platform probe results in platform order.
        aggregator_page: URL of the fallback aggregation page.
        aggregator_ok: Whether the aggregation page answered with HTTP 2xx.
        aggregator_error: Failure reason when the page probe failed.

    """

    model_config = ConfigDict(frozen=True)

    config_source: str
    platforms: dict[PlatformKey, PlatformResult]
    aggregator_page: str
    aggregator_ok: bool
    aggregator_error: str | None = None

    @property
    def healthy(self) -> bool:
        """Return whether every enabled platform and the page are usable.

        Returns:
            ``True`` when no enabled platform failed or came back empty and
            the aggregation page probe succeeded.

        """
        platform_ok = all(
            result.status in (PlatformStatus.OK, PlatformStatus.DISABLED)
            for result in self.platforms.values()
        )
        return platform_ok and self.aggregator_ok


class HotRankSnapshot(BaseModel):
    """Immutable snapshot of one multi-platform hot-ranking fetch."""

    model_config = ConfigDict(frozen=True)

    snapshot_time: datetime
    algorithm: str
    min_platforms: int
    top_n: int
    config_source: str
    results: dict[PlatformKey, PlatformResult]
    ok_platforms: list[PlatformKey]
    top: list[AggregateStock] = Field(default_factory=list)

    @property
    def unavailable(self) -> list[PlatformResult]:
        """Return platforms that are disabled, empty or failed.

        Returns:
            Non-ok platform results in platform order.

        """
        return [
            result
            for result in self.results.values()
            if result.status is not PlatformStatus.OK
        ]

    def platform_top(self, key: PlatformKey, n: int = 10) -> list[HotStock]:
        """Return the leading ``n`` stocks of one platform.

        Args:
            key: Platform key such as ``em`` or ``ths``.
            n: Number of entries to keep.

        Returns:
            Leading slice of the requested platform ranking.

        Raises:
            KeyError: If the platform is not part of this snapshot.

        """
        return self.results[key].top(n)

    def to_payload(self) -> dict[str, object]:
        """Build a JSON payload compatible with the stock-hots contract.

        Returns:
            JSON-serialisable dictionary with snapshot time, per-platform
            status, the aggregated top list and every platform top list.

        """
        return {
            "source": "ashare-hots-sdk",
            "config": self.config_source,
            "snapshot_time": self.snapshot_time.isoformat(),
            "algorithm": self.algorithm,
            "min_platforms": self.min_platforms,
            "depths": {key: result.depth for key, result in self.results.items()},
            "platform_status": {
                key: result.status_text for key, result in self.results.items()
            },
            "ok_platforms": list(self.ok_platforms),
            f"top{self.top_n}": [
                {
                    "rank": stock.rank,
                    "code": stock.code,
                    "name": stock.name,
                    "avg_rank": stock.avg_rank,
                    "platform_count": stock.platform_count,
                    "price": stock.price,
                    "pct": stock.pct,
                    "platforms": dict(stock.ranks),
                    "best_platform": stock.best_platforms,
                    "concepts": stock.concepts,
                    "reason": stock.reason,
                    "board": stock.board,
                }
                for stock in self.top
            ],
            "platform_top": {
                key: {
                    "label": result.label,
                    "top": [
                        {
                            "rank": stock.rank,
                            "code": stock.code,
                            "name": stock.name,
                        }
                        for stock in result.top(self.top_n)
                    ],
                }
                for key, result in self.results.items()
            },
        }
