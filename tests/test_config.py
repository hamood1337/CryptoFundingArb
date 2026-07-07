"""Tests for ScanConfig validation."""

from __future__ import annotations

import pytest

from fundingarb.config import ScanConfig


def test_defaults_are_valid():
    cfg = ScanConfig()
    assert cfg.exchanges
    assert cfg.holding_days > 0


@pytest.mark.parametrize(
    "kwargs",
    [
        {"exchanges": ()},
        {"holding_days": 0},
        {"holding_days": -1},
        {"top_n": 0},
        {"min_volume": -5},
        {"min_spread": 10, "max_spread": 5},
        {"min_spread": 10, "max_spread": 10},
    ],
)
def test_invalid_configs_raise(kwargs):
    with pytest.raises(ValueError):
        ScanConfig(**kwargs)


def test_config_is_immutable():
    cfg = ScanConfig()
    with pytest.raises(Exception):
        cfg.min_spread = 99  # type: ignore[misc]
