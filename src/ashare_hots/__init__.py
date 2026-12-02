"""Multi-platform A-share hot stock ranking SDK.

Example:
    >>> from ashare_hots import HotRankClient
    >>> with HotRankClient() as client:
    ...     snapshot = client.snapshot(top_n=10)
    >>> snapshot.top[0].name

"""

from __future__ import annotations

from ashare_hots.client import (
    HotRankClient,
    check,
    platform_top,
    snapshot,
)
from ashare_hots.config import (
    DEFAULT_AGGREGATOR_PAGE,
    ORDER,
    PLATFORMS,
    SourcesConfig,
    load_sources_config,
)
from ashare_hots.fetch import HttpTransport, Transport, TransportError
from ashare_hots.models import (
    AggregateStock,
    HealthReport,
    HotRankSnapshot,
    HotStock,
    PlatformKey,
    PlatformResult,
    PlatformStatus,
)
from ashare_hots.parsers import PARSERS, extract_code
from ashare_hots.ranking import (
    ALGORITHM,
    DEFAULT_MIN_PLATFORMS,
    aggregate,
    fill_names,
)

__version__ = "0.1.0"

__all__ = [
    "ALGORITHM",
    "DEFAULT_AGGREGATOR_PAGE",
    "DEFAULT_MIN_PLATFORMS",
    "ORDER",
    "PARSERS",
    "PLATFORMS",
    "AggregateStock",
    "HealthReport",
    "HotRankClient",
    "HotRankSnapshot",
    "HotStock",
    "HttpTransport",
    "PlatformKey",
    "PlatformResult",
    "PlatformStatus",
    "SourcesConfig",
    "Transport",
    "TransportError",
    "aggregate",
    "check",
    "extract_code",
    "fill_names",
    "load_sources_config",
    "platform_top",
    "snapshot",
]
