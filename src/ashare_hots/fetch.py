"""HTTP transport for retrieving raw platform payloads."""

from __future__ import annotations

import logging
from typing import Any, Protocol

import httpx
import orjson

from ashare_hots.config import EM_REQUEST_BODY, PLATFORMS
from ashare_hots.models import PlatformKey

logger = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
DEFAULT_TIMEOUT = 20.0
DEFAULT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/json, text/plain, */*",
}
JSON_HEADERS = {"Content-Type": "application/json"}


class TransportError(RuntimeError):
    """Raised when a remote resource cannot be retrieved or decoded."""


class Transport(Protocol):
    """Interface for retrieving platform payloads and probing pages."""

    def fetch(self, key: PlatformKey, url: str, timeout: float) -> Any:
        """Fetch and decode a platform payload.

        Args:
            key: Platform key selecting request specifics.
            url: Endpoint URL.
            timeout: Request timeout in seconds.

        Returns:
            Decoded JSON payload.

        """
        ...

    def probe(self, url: str, timeout: float) -> None:
        """Check that a page answers with a success status.

        Args:
            url: Page URL.
            timeout: Request timeout in seconds.

        """
        ...

    def close(self) -> None:
        """Release resources held by the transport."""
        ...


def decode_payload(raw: bytes) -> Any:
    """Decode raw response bytes into JSON.

    Args:
        raw: Response body.

    Returns:
        Decoded JSON value.

    Raises:
        TransportError: If the body is not valid JSON in UTF-8 or GBK.

    """
    for encoding in ("utf-8", "gbk", "gb18030"):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if text.startswith("\ufeff"):
            text = text[1:]
        try:
            return orjson.loads(text)
        except orjson.JSONDecodeError:
            continue
    msg = "响应不是合法的 JSON"
    raise TransportError(msg)


class HttpTransport:
    """Retrieve platform payloads over HTTP using a shared client."""

    def __init__(self, client: httpx.Client | None = None) -> None:
        """Initialise the transport.

        Args:
            client: Optional pre-configured client; when omitted a client
                with browser-like headers is created.

        """
        self._owns_client = client is None
        self._client = client or httpx.Client(
            headers=DEFAULT_HEADERS, follow_redirects=True
        )

    def fetch(self, key: PlatformKey, url: str, timeout: float) -> Any:
        """Fetch and decode a platform payload.

        Args:
            key: Platform key selecting the HTTP method and body.
            url: Endpoint URL.
            timeout: Request timeout in seconds.

        Returns:
            Decoded JSON payload.

        Raises:
            TransportError: If the request fails or the body is not JSON.

        """
        method = PLATFORMS[key].method
        body = EM_REQUEST_BODY if method == "POST" else None
        headers = JSON_HEADERS if body else None
        try:
            response = self._client.request(
                method, url, content=body, headers=headers, timeout=timeout
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.error("请求 %s 失败：%s", key, exc)
            msg = f"请求失败：{exc}"
            raise TransportError(msg) from exc
        return decode_payload(response.content)

    def probe(self, url: str, timeout: float) -> None:
        """Check that a page answers with a success status.

        Args:
            url: Page URL.
            timeout: Request timeout in seconds.

        Raises:
            TransportError: If the page cannot be reached.

        """
        try:
            response = self._client.get(url, timeout=timeout)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.error("探活失败 %s：%s", url, exc)
            msg = f"探活失败：{exc}"
            raise TransportError(msg) from exc

    def close(self) -> None:
        """Close the underlying client when this transport owns it."""
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> HttpTransport:
        """Enter the runtime context.

        Returns:
            This transport instance.

        """
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Exit the runtime context and release owned resources.

        Args:
            exc_info: Exception details supplied by the context manager.

        """
        self.close()
