"""Tests for payload decoding and HTTP transport behaviour."""

from __future__ import annotations

import httpx
import pytest

from ashare_hots.fetch import HttpTransport, TransportError, decode_payload


def test_decode_payload_handles_utf8_json() -> None:
    assert decode_payload(b'{"a": 1}') == {"a": 1}


def test_decode_payload_strips_bom() -> None:
    assert decode_payload(b'\xef\xbb\xbf{"a": 1}') == {"a": 1}


def test_decode_payload_falls_back_to_gbk() -> None:
    raw = '{"name": "华胜天成"}'.encode("gbk")
    assert decode_payload(raw) == {"name": "华胜天成"}


def test_decode_payload_rejects_garbage() -> None:
    with pytest.raises(TransportError):
        decode_payload(b"not json at all")


def _transport(handler: object) -> HttpTransport:
    return HttpTransport(client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_http_transport_posts_body_for_em() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["body"] = request.content
        return httpx.Response(200, json={"data": []})

    transport = _transport(handler)
    assert transport.fetch("em", "https://example.test/em", 5.0) == {"data": []}
    assert captured["method"] == "POST"
    assert captured["body"] == b'{"pageNo":1,"pageSize":100}'


def test_http_transport_gets_for_other_platforms() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        return httpx.Response(200, json={"data": []})

    transport = _transport(handler)
    assert transport.fetch("ths", "https://example.test/ths", 5.0) == {"data": []}


def test_http_transport_reports_http_errors() -> None:
    transport = _transport(lambda request: httpx.Response(500))
    with pytest.raises(TransportError):
        transport.fetch("ths", "https://example.test/ths", 5.0)


def test_http_transport_probe_raises_on_error() -> None:
    transport = _transport(lambda request: httpx.Response(404))
    with pytest.raises(TransportError):
        transport.probe("https://example.test/page", 5.0)


def test_http_transport_probe_succeeds() -> None:
    transport = _transport(lambda request: httpx.Response(200, text="ok"))
    transport.probe("https://example.test/page", 5.0)


def test_http_transport_does_not_close_external_client() -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200)))
    transport = HttpTransport(client=client)
    transport.close()
    assert not client.is_closed
