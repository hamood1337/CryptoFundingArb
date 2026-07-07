"""Shared fixtures for the test suite."""

from __future__ import annotations

import pytest

from fundingarb.config import ScanConfig
from fundingarb.models import FundingSnapshot


def snapshot(
    exchange: str,
    base: str = "BTC",
    apr: float = 10.0,
    *,
    settle: str = "USDT",
    funding_rate: float = 0.0001,
    interval_hours: int = 8,
    quote_volume: float = 5_000_000.0,
    symbol_override: str | None = None,
) -> FundingSnapshot:
    """Build a FundingSnapshot with sensible defaults for tests."""
    return FundingSnapshot(
        exchange=exchange,
        base=base,
        symbol=symbol_override or f"{base}/{settle}:{settle}",
        settle=settle,
        funding_rate=funding_rate,
        interval_hours=interval_hours,
        apr=apr,
        quote_volume=quote_volume,
    )


@pytest.fixture
def config() -> ScanConfig:
    return ScanConfig(min_spread=5.0, min_volume=1_000_000.0, holding_days=30.0)
