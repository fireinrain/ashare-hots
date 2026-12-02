"""Platform metadata, default endpoints and data source configuration."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import orjson

from ashare_hots.models import PlatformKey

logger = logging.getLogger(__name__)

Method = Literal["GET", "POST"]

CONFIG_FILENAME = "sources.json"
DEFAULT_AGGREGATOR_PAGE = "http://wzslinker.top/companys/情绪为王-01八一热榜.html"


@dataclass(frozen=True, slots=True)
class PlatformMeta:
    """Static description of one hot-ranking platform.

    Attributes:
        label: Chinese display name.
        depth: Number of rows the endpoint is expected to return.
        method: HTTP method the endpoint requires.

    """

    label: str
    depth: int
    method: Method = "GET"


PLATFORMS: dict[PlatformKey, PlatformMeta] = {
    "em": PlatformMeta("东财", 100, "POST"),
    "ths": PlatformMeta("同花顺", 100),
    "kpl": PlatformMeta("开盘啦", 50),
    "tdx": PlatformMeta("通达信", 100),
    "xq": PlatformMeta("雪球", 100),
    "cls": PlatformMeta("财联社", 30),
    "tgb": PlatformMeta("淘股吧", 50),
    "dzh": PlatformMeta("大智慧", 100),
}

ORDER: tuple[PlatformKey, ...] = tuple(PLATFORMS)

DEFAULT_URLS: dict[PlatformKey, str] = {
    "em": "https://emappdata.eastmoney.com/stockrank/getAllCurrentList",
    "ths": (
        "https://eq.10jqka.com.cn/open/api/hot_list/v1/hot_stock/a/hour/data.txt?_=1"
    ),
    "kpl": (
        "http://wzslinker.top/companys/api-proxy.php"
        "?type=longhuvip&endpoint=get_hot_phb"
    ),
    "tdx": "http://wzslinker.top/companys/api-proxy.php?type=tdx",
    "xq": (
        "http://wzslinker.top/companys/api-proxy.php?type=xueqiu&size=100&_type=10&_=1"
    ),
    "cls": "http://wzslinker.top/companys/api-proxy.php?type=cls_hot_stock",
    "tgb": "http://wzslinker.top/companys/api-proxy.php?type=tgb_notice&_=1",
    "dzh": "https://imsearch.dzh.com.cn/stock/top?size=100&type=0&time=h&_=1",
}

EM_REQUEST_BODY = b'{"pageNo":1,"pageSize":100}'


@dataclass(frozen=True, slots=True)
class SourcesConfig:
    """Resolved data source configuration.

    Attributes:
        urls: Endpoint per platform key.
        disabled: Platform keys that must not be requested.
        aggregator_page: Fallback aggregation page used by the self-check.
        source: Human readable origin of this configuration.

    """

    urls: dict[PlatformKey, str] = field(default_factory=lambda: dict(DEFAULT_URLS))
    disabled: frozenset[PlatformKey] = frozenset()
    aggregator_page: str = DEFAULT_AGGREGATOR_PAGE
    source: str = "builtin-defaults"

    def url_for(self, key: PlatformKey) -> str:
        """Return the endpoint configured for ``key``.

        Args:
            key: Platform key.

        Returns:
            Endpoint URL.

        Raises:
            KeyError: If the platform has no configured endpoint.

        """
        return self.urls[key]

    @property
    def enabled(self) -> tuple[PlatformKey, ...]:
        """Return platform keys that are enabled in configuration order.

        Returns:
            Enabled platform keys.

        """
        return tuple(key for key in ORDER if key not in self.disabled)


def _read_json_object(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        raw = handle.read()
    data = orjson.loads(raw)
    if not isinstance(data, dict):
        msg = f"配置文件根节点必须是对象：{path}"
        raise ValueError(msg)
    return data


def _parse_urls(raw: object, base: dict[PlatformKey, str]) -> dict[PlatformKey, str]:
    urls = dict(base)
    if not isinstance(raw, dict):
        return urls
    for key, value in raw.items():
        if key not in PLATFORMS:
            logger.warning("忽略未知平台 key %r", key)
            continue
        if isinstance(value, str) and value:
            urls[key] = value
    return urls


def _parse_disabled(
    raw: object, urls: dict[PlatformKey, str]
) -> frozenset[PlatformKey]:
    if not isinstance(raw, list):
        return frozenset()
    keys: set[PlatformKey] = set()
    for key in raw:
        if key in urls:
            keys.add(key)
        else:
            logger.warning("disabled 中的未知平台 key %r 已忽略", key)
    return frozenset(keys)


def load_sources_config(path: str | Path | None = None) -> SourcesConfig:
    """Load the data source configuration.

    When ``path`` is omitted the current directory is searched for
    ``sources.json``. A missing implicit file falls back to built-in defaults,
    while an explicit path that does not exist raises an error.

    Args:
        path: Optional explicit path to ``sources.json``.

    Returns:
        Resolved configuration with built-in defaults merged in.

    Raises:
        FileNotFoundError: If an explicit ``path`` does not exist.
        ValueError: If the file is not a JSON object.

    """
    config_path: Path | None
    if path is not None:
        explicit = Path(path)
        if not explicit.is_file():
            msg = f"配置文件不存在：{explicit}"
            raise FileNotFoundError(msg)
        config_path = explicit
    else:
        candidate = Path(CONFIG_FILENAME)
        config_path = candidate if candidate.is_file() else None

    if config_path is None:
        return SourcesConfig()

    data = _read_json_object(config_path)
    urls = _parse_urls(data.get("urls"), DEFAULT_URLS)
    disabled = _parse_disabled(data.get("disabled"), urls)
    page = data.get("aggregator_page")
    aggregator_page = (
        page if isinstance(page, str) and page else DEFAULT_AGGREGATOR_PAGE
    )
    return SourcesConfig(
        urls=urls,
        disabled=disabled,
        aggregator_page=aggregator_page,
        source=str(config_path.resolve()),
    )
