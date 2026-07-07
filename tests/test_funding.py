"""Tests for interval parsing and annualisation."""

from __future__ import annotations

import pytest

from fundingarb.config import HOURS_PER_YEAR
from fundingarb.funding import annualise, parse_interval_hours


@pytest.mark.parametrize(
    "value,exchange,expected",
    [
        ("8h", "binanceusdm", 8),
        ("1h", "hyperliquid", 1),
        ("4h", "okx", 4),
        ("1d", "okx", 24),
        ("  2H ", "okx", 2),
        (4, "okx", 4),
        (4.0, "okx", 4),
    ],
)
def test_parse_interval_known_values(value, exchange, expected):
    assert parse_interval_hours(value, exchange) == expected


@pytest.mark.parametrize(
    "value,exchange,expected",
    [
        (None, "binanceusdm", 8),
        (None, "hyperliquid", 1),
        (None, "unknown-venue", 8),
        ("garbage", "hyperliquid", 1),
        (0, "binanceusdm", 8),
        (-3, "hyperliquid", 1),
    ],
)
def test_parse_interval_falls_back_to_default(value, exchange, expected):
    assert parse_interval_hours(value, exchange) == expected


def test_parse_interval_ignores_booleans():
    # bool is a subclass of int; True must not be treated as "1 hour".
    assert parse_interval_hours(True, "binanceusdm") == 8


def test_annualise_matches_definition():
    assert annualise(0.0001, 1) == pytest.approx(0.0001 * HOURS_PER_YEAR * 100)
    assert annualise(0.0001, 8) == pytest.approx(10.95)
    assert annualise(0.0001, 1) == pytest.approx(87.6)


def test_annualise_hourly_is_eight_times_eight_hourly():
    assert annualise(0.0001, 1) == pytest.approx(annualise(0.0001, 8) * 8)


def test_annualise_negative_rate():
    assert annualise(-0.0002, 8) < 0


def test_annualise_rejects_nonpositive_interval():
    with pytest.raises(ValueError):
        annualise(0.0001, 0)
