"""Tests for data source configuration loading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ashare_hots.config import (
    DEFAULT_AGGREGATOR_PAGE,
    DEFAULT_URLS,
    ORDER,
    load_sources_config,
)


def _write(tmp_path: Path, payload: object) -> Path:
    path = tmp_path / "sources.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def test_defaults_cover_every_platform(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    config = load_sources_config()
    assert config.source == "builtin-defaults"
    assert config.disabled == frozenset()
    assert config.aggregator_page == DEFAULT_AGGREGATOR_PAGE
    assert config.enabled == ORDER


def test_overrides_urls_and_disables_platform(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        {
            "urls": {"em": "https://example.test/em"},
            "disabled": ["cls"],
            "aggregator_page": "https://example.test/page",
        },
    )
    config = load_sources_config(path)
    assert config.url_for("em") == "https://example.test/em"
    assert config.url_for("ths") == DEFAULT_URLS["ths"]
    assert config.disabled == frozenset({"cls"})
    assert "cls" not in config.enabled
    assert config.aggregator_page == "https://example.test/page"
    assert config.source == str(path.resolve())


def test_unknown_keys_are_ignored(tmp_path: Path) -> None:
    path = _write(tmp_path, {"urls": {"unknown": "x"}, "disabled": ["unknown"]})
    config = load_sources_config(path)
    assert config.disabled == frozenset()
    assert config.urls == DEFAULT_URLS


def test_empty_objects_fall_back_to_defaults(tmp_path: Path) -> None:
    path = _write(tmp_path, {"urls": {}, "disabled": [], "aggregator_page": ""})
    config = load_sources_config(path)
    assert config.urls == DEFAULT_URLS
    assert config.aggregator_page == DEFAULT_AGGREGATOR_PAGE


def test_explicit_missing_path_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_sources_config(tmp_path / "missing.json")


def test_non_object_root_raises(tmp_path: Path) -> None:
    path = _write(tmp_path, ["not", "an", "object"])
    with pytest.raises(ValueError):
        load_sources_config(path)
