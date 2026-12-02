"""Shared pytest fixtures loading recorded platform payloads."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import orjson
import pytest

from ashare_hots.config import ORDER

FIXTURE_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def raw_payloads() -> dict[str, Any]:
    """Return every recorded platform payload keyed by platform."""
    return {
        key: orjson.loads((FIXTURE_DIR / f"{key}.json").read_bytes()) for key in ORDER
    }
