"""High level client orchestrating fetch, parse, rank and self-check."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from ashare_hots.config import (
    ORDER,
    PLATFORMS,
    SourcesConfig,
    load_sources_config,
)
from ashare_hots.fetch import (
    DEFAULT_TIMEOUT,
    HttpTransport,
    Transport,
    TransportError,
)
from ashare_hots.models import (
    HealthReport,
    HotRankSnapshot,
    HotStock,
    PlatformKey,
    PlatformResult,
    PlatformStatus,
)
from ashare_hots.parsers import PARSERS
from ashare_hots.ranking import (
    ALGORITHM,
    DEFAULT_MIN_PLATFORMS,
    aggregate,
    fill_names,
)

logger = logging.getLogger(__name__)

CST = timezone(timedelta(hours=8))
DEFAULT_MAX_WORKERS = 8


def now_iso() -> datetime:
    """Return the current time in China Standard Time.

    Returns:
        Timezone-aware datetime fixed to UTC+8.

    """
    return datetime.now(CST)


class HotRankClient:
    """Fetch and aggregate A-share hot stock rankings.

    Example:
        >>> client = HotRankClient()
        >>> snapshot = client.snapshot(top_n=10)
        >>> snapshot.top[0].code
        '600410'

    """

    def __init__(
        self,
        config: SourcesConfig | None = None,
        transport: Transport | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_workers: int = DEFAULT_MAX_WORKERS,
    ) -> None:
        """Initialise the client.

        Args:
            config: Data source configuration; loaded from ``sources.json``
                when omitted.
            transport: Custom payload fetcher, primarily for testing; a HTTP
                transport with a shared client is used when omitted.
            timeout: Per-request timeout in seconds.
            max_workers: Maximum parallel platform requests.

        """
        self.config = config or load_sources_config()
        self.timeout = timeout
        self.max_workers = max(1, max_workers)
        self._transport = transport or HttpTransport()

    def _fetch_one(self, key: PlatformKey) -> PlatformResult:
        meta = PLATFORMS[key]
        if key in self.config.disabled:
            return PlatformResult(
                key=key,
                label=meta.label,
                depth=meta.depth,
                status=PlatformStatus.DISABLED,
            )
        try:
            payload = self._transport.fetch(key, self.config.url_for(key), self.timeout)
            stocks = PARSERS[key](payload)
        except TransportError as exc:
            logger.error("平台 %s 取数失败：%s", key, exc)
            return PlatformResult(
                key=key,
                label=meta.label,
                depth=meta.depth,
                status=PlatformStatus.FAIL,
                error=str(exc),
            )
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            logger.error("平台 %s 解析失败：%s", key, exc)
            return PlatformResult(
                key=key,
                label=meta.label,
                depth=meta.depth,
                status=PlatformStatus.FAIL,
                error=f"解析失败：{exc}",
            )
        status = PlatformStatus.OK if stocks else PlatformStatus.EMPTY
        return PlatformResult(
            key=key,
            label=meta.label,
            depth=meta.depth,
            status=status,
            stocks=stocks,
        )

    def fetch(
        self, keys: Iterable[PlatformKey] | None = None
    ) -> dict[PlatformKey, PlatformResult]:
        """Fetch and parse the requested platforms in parallel.

        Args:
            keys: Platform keys to fetch; all configured platforms when
                omitted.

        Returns:
            Parsed results keyed by platform, in platform order.

        Raises:
            ValueError: If an unknown platform key is requested.

        """
        selected = tuple(keys) if keys is not None else ORDER
        unknown = [key for key in selected if key not in PLATFORMS]
        if unknown:
            msg = f"未知平台 key：{unknown}"
            raise ValueError(msg)
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            results = pool.map(self._fetch_one, selected)
        return {result.key: result for result in results}

    def snapshot(
        self,
        top_n: int = 10,
        min_platforms: int = DEFAULT_MIN_PLATFORMS,
        keys: Iterable[PlatformKey] | None = None,
    ) -> HotRankSnapshot:
        """Fetch every platform and build an aggregated ranking snapshot.

        Args:
            top_n: Size of the aggregated top list.
            min_platforms: Minimum platform count for a stock to qualify.
            keys: Platform keys to fetch; all configured platforms when
                omitted.

        Returns:
            Snapshot with per-platform results, aggregated top list and the
            list of usable platforms.

        Raises:
            ValueError: If ``top_n`` or ``min_platforms`` is not positive.

        """
        results = self.fetch(keys)
        stocks: dict[PlatformKey, list[HotStock]] = {
            key: result.stocks for key, result in results.items()
        }
        named = fill_names(stocks)
        results = {
            key: result.model_copy(update={"stocks": named[key]})
            for key, result in results.items()
        }
        top = aggregate(named, top_n=top_n, min_platforms=min_platforms)
        ok_platforms = [
            key
            for key in ORDER
            if key in results and results[key].status is PlatformStatus.OK
        ]
        return HotRankSnapshot(
            snapshot_time=now_iso(),
            algorithm=ALGORITHM,
            min_platforms=min_platforms,
            top_n=top_n,
            config_source=self.config.source,
            results=results,
            ok_platforms=ok_platforms,
            top=top,
        )

    def platform_top(self, key: PlatformKey, n: int = 10) -> list[HotStock]:
        """Fetch a single platform and return its leading ``n`` stocks.

        Args:
            key: Platform key.
            n: Number of entries to return.

        Returns:
            Leading slice of that platform ranking; empty when unavailable.

        Raises:
            ValueError: If ``key`` is unknown.

        """
        if key not in PLATFORMS:
            msg = f"未知平台 key：{key}"
            raise ValueError(msg)
        return self._fetch_one(key).top(n)

    def check(self) -> HealthReport:
        """Probe every enabled platform and the fallback aggregation page.

        Returns:
            Health report whose ``healthy`` flag is ``True`` only when every
            enabled platform returns rows and the page is reachable.

        """
        platforms = self.fetch()
        page_ok, page_error = self._probe_page(self.config.aggregator_page)
        return HealthReport(
            config_source=self.config.source,
            platforms=platforms,
            aggregator_page=self.config.aggregator_page,
            aggregator_ok=page_ok,
            aggregator_error=page_error,
        )

    def _probe_page(self, url: str) -> tuple[bool, str | None]:
        try:
            self._transport.probe(url, self.timeout)
        except TransportError as exc:
            logger.error("聚合页探活失败：%s", exc)
            return False, str(exc)
        return True, None

    def close(self) -> None:
        """Release resources held by the transport."""
        self._transport.close()

    def __enter__(self) -> HotRankClient:
        """Enter the runtime context.

        Returns:
            This client instance.

        """
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Exit the runtime context and release resources.

        Args:
            exc_info: Exception details supplied by the context manager.

        """
        self.close()


def snapshot(
    top_n: int = 10,
    min_platforms: int = DEFAULT_MIN_PLATFORMS,
    config_path: str | None = None,
) -> HotRankSnapshot:
    """Convenience helper returning one aggregated snapshot.

    Args:
        top_n: Size of the aggregated top list.
        min_platforms: Minimum platform count for a stock to qualify.
        config_path: Optional path to ``sources.json``.

    Returns:
        Aggregated ranking snapshot.

    """
    config = load_sources_config(config_path)
    with HotRankClient(config=config) as client:
        return client.snapshot(top_n=top_n, min_platforms=min_platforms)


def check(config_path: str | None = None) -> HealthReport:
    """Convenience helper running the data source self-check.

    Args:
        config_path: Optional path to ``sources.json``.

    Returns:
        Health report for every configured source.

    """
    config = load_sources_config(config_path)
    with HotRankClient(config=config) as client:
        return client.check()


def platform_top(
    key: PlatformKey,
    n: int = 10,
    config_path: str | None = None,
) -> list[HotStock]:
    """Convenience helper returning one platform top list.

    Args:
        key: Platform key.
        n: Number of entries to return.
        config_path: Optional path to ``sources.json``.

    Returns:
        Leading slice of the requested platform ranking.

    """
    config = load_sources_config(config_path)
    with HotRankClient(config=config) as client:
        return client.platform_top(key, n)
