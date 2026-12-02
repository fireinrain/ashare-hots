"""Tests for the orchestrating client using a fake transport."""

from __future__ import annotations

from typing import Any

import pytest

from ashare_hots.client import HotRankClient
from ashare_hots.config import ORDER, SourcesConfig
from ashare_hots.fetch import TransportError
from ashare_hots.models import PlatformStatus


class FakeTransport:
    """Transport double returning recorded payloads without network access."""

    def __init__(
        self,
        payloads: dict[str, Any],
        failing: set[str] | None = None,
        page_error: str | None = None,
    ) -> None:
        self.payloads = payloads
        self.failing = failing or set()
        self.page_error = page_error
        self.calls: list[str] = []
        self.probed: list[str] = []

    def fetch(self, key: str, url: str, timeout: float) -> Any:
        self.calls.append(key)
        if key in self.failing:
            msg = f"{key} unreachable"
            raise TransportError(msg)
        return self.payloads[key]

    def probe(self, url: str, timeout: float) -> None:
        self.probed.append(url)
        if self.page_error:
            raise TransportError(self.page_error)

    def close(self) -> None:
        pass


def _client(
    transport: FakeTransport, disabled: frozenset[str] = frozenset()
) -> HotRankClient:
    config = SourcesConfig(disabled=disabled)
    return HotRankClient(config=config, transport=transport)


def test_snapshot_aggregates_all_platforms(raw_payloads: dict[str, Any]) -> None:
    transport = FakeTransport(raw_payloads)
    snapshot = _client(transport).snapshot(top_n=10)
    assert list(snapshot.results) == list(ORDER)
    assert set(snapshot.ok_platforms) == set(ORDER)
    assert snapshot.unavailable == []
    assert len(snapshot.top) == 10
    assert snapshot.top[0].rank == 1
    assert all(stock.platform_count >= 3 for stock in snapshot.top)


def test_snapshot_records_failures_without_raising(
    raw_payloads: dict[str, Any],
) -> None:
    transport = FakeTransport(raw_payloads, failing={"cls"})
    snapshot = _client(transport).snapshot(top_n=5)
    result = snapshot.results["cls"]
    assert result.status is PlatformStatus.FAIL
    assert "unreachable" in (result.error or "")
    assert result.status_text.startswith("fail:")
    assert "cls" not in snapshot.ok_platforms


def test_snapshot_respects_disabled_platforms(raw_payloads: dict[str, Any]) -> None:
    transport = FakeTransport(raw_payloads)
    snapshot = _client(transport, disabled=frozenset({"cls", "tgb"})).snapshot()
    assert snapshot.results["cls"].status is PlatformStatus.DISABLED
    assert snapshot.results["cls"].status_text == "disabled"
    assert "cls" not in transport.calls
    assert {result.key for result in snapshot.unavailable} == {"cls", "tgb"}


def test_snapshot_marks_empty_payloads(raw_payloads: dict[str, Any]) -> None:
    payloads = dict(raw_payloads)
    payloads["kpl"] = {"List": []}
    snapshot = _client(FakeTransport(payloads)).snapshot()
    assert snapshot.results["kpl"].status is PlatformStatus.EMPTY
    assert snapshot.results["kpl"].status_text == "empty"


def test_snapshot_marks_parse_errors(raw_payloads: dict[str, Any]) -> None:
    payloads = dict(raw_payloads)
    payloads["tdx"] = {"unexpected": "shape"}
    snapshot = _client(FakeTransport(payloads)).snapshot()
    assert snapshot.results["tdx"].status is PlatformStatus.FAIL


def test_fetch_rejects_unknown_keys(raw_payloads: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        _client(FakeTransport(raw_payloads)).fetch(["unknown"])


def test_platform_top_returns_single_platform(raw_payloads: dict[str, Any]) -> None:
    transport = FakeTransport(raw_payloads)
    stocks = _client(transport).platform_top("em", n=3)
    assert len(stocks) == 3
    assert transport.calls == ["em"]


def test_platform_top_rejects_unknown_key(raw_payloads: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        _client(FakeTransport(raw_payloads)).platform_top("unknown")


def test_check_reports_healthy(raw_payloads: dict[str, Any]) -> None:
    transport = FakeTransport(raw_payloads)
    report = _client(transport).check()
    assert report.healthy
    assert report.aggregator_ok
    assert transport.probed


def test_check_flags_failed_platform(raw_payloads: dict[str, Any]) -> None:
    report = _client(FakeTransport(raw_payloads, failing={"ths"})).check()
    assert not report.healthy
    assert report.platforms["ths"].status is PlatformStatus.FAIL


def test_check_flags_unreachable_aggregator(raw_payloads: dict[str, Any]) -> None:
    report = _client(FakeTransport(raw_payloads, page_error="page down")).check()
    assert not report.healthy
    assert report.aggregator_error == "page down"


def test_check_ignores_disabled_platforms(raw_payloads: dict[str, Any]) -> None:
    report = _client(
        FakeTransport(raw_payloads, failing={"cls"}), disabled=frozenset({"cls"})
    ).check()
    assert report.healthy


def test_snapshot_backfills_platform_names(raw_payloads: dict[str, Any]) -> None:
    snapshot = _client(FakeTransport(raw_payloads)).snapshot()
    em_top = snapshot.platform_top("em", 1)
    assert em_top[0].name == "华胜天成"


def test_snapshot_payload_matches_contract(raw_payloads: dict[str, Any]) -> None:
    payload = _client(FakeTransport(raw_payloads)).snapshot(top_n=10).to_payload()
    assert payload["algorithm"]
    assert payload["ok_platforms"] == list(ORDER)
    assert payload["top10"]
    assert set(payload["platform_top"]) == set(ORDER)
    assert payload["platform_status"]["em"] == "ok"
