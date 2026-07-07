"""Tests for fee schedules and net-PnL cost math."""

from __future__ import annotations

import pytest

from fundingarb.fees import (
    DEFAULT_FEES,
    FALLBACK_FEE,
    FeeSchedule,
    break_even_days,
    fee_for,
    net_apr,
    round_trip_cost_pct,
)


def test_fee_for_known_and_unknown():
    assert fee_for("binanceusdm") is DEFAULT_FEES["binanceusdm"]
    assert fee_for("does-not-exist") is FALLBACK_FEE


def test_fee_schedule_maker_vs_taker():
    schedule = FeeSchedule(maker=0.0002, taker=0.0006)
    assert schedule.rate(use_maker=True) == 0.0002
    assert schedule.rate(use_maker=False) == 0.0006


def test_round_trip_cost_is_four_fills():
    # Two legs, opened and closed: 2 * (taker_a + taker_b) as a percentage.
    cost = round_trip_cost_pct("binanceusdm", "bybit")  # 0.0005 + 0.00055
    assert cost == pytest.approx(2 * (0.0005 + 0.00055) * 100)


def test_maker_cost_is_cheaper_than_taker():
    maker = round_trip_cost_pct("binanceusdm", "bybit", use_maker=True)
    taker = round_trip_cost_pct("binanceusdm", "bybit", use_maker=False)
    assert maker < taker


def test_break_even_days_positive_edge():
    # 365% APR -> 1% per day; a 0.21% cost breaks even in ~0.21 days.
    assert break_even_days(365.0, 0.21) == pytest.approx(0.21)


def test_break_even_days_no_edge_is_infinite():
    assert break_even_days(0.0, 0.21) == float("inf")
    assert break_even_days(-10.0, 0.21) == float("inf")


def test_net_apr_subtracts_amortised_cost():
    # Cost 0.21% amortised over 30 days re-annualises to 0.21 * 365/30.
    result = net_apr(50.0, 0.21, 30.0)
    assert result == pytest.approx(50.0 - 0.21 * 365 / 30)


def test_net_apr_shorter_hold_costs_more():
    assert net_apr(50.0, 0.21, 7.0) < net_apr(50.0, 0.21, 30.0)


def test_net_apr_rejects_bad_holding_period():
    with pytest.raises(ValueError):
        net_apr(50.0, 0.21, 0.0)
