"""Tests for the pure arbitrage engine and Opportunity construction."""

from __future__ import annotations

import pytest

from fundingarb.arbitrage import find_opportunities
from fundingarb.config import ScanConfig
from fundingarb.models import Opportunity

from tests.conftest import snapshot


def test_direction_long_low_short_high():
    low = snapshot("binanceusdm", apr=5.0)
    high = snapshot("bybit", apr=45.0)
    opp = Opportunity.from_pair(low, high, holding_days=30)
    assert opp.long_exchange == "binanceusdm"
    assert opp.short_exchange == "bybit"
    assert opp.gross_apr == pytest.approx(40.0)


def test_direction_is_order_independent():
    low = snapshot("binanceusdm", apr=5.0)
    high = snapshot("bybit", apr=45.0)
    a = Opportunity.from_pair(low, high, holding_days=30)
    b = Opportunity.from_pair(high, low, holding_days=30)
    assert (a.long_exchange, a.short_exchange) == (b.long_exchange, b.short_exchange)
    assert a.gross_apr == b.gross_apr


def test_gross_always_nonnegative_with_negative_rates():
    a = snapshot("okx", apr=-60.0)
    b = snapshot("bybit", apr=-10.0)
    opp = Opportunity.from_pair(a, b, holding_days=30)
    assert opp.gross_apr == pytest.approx(50.0)
    assert opp.long_exchange == "okx"  # the more-negative (you get paid to hold)


def test_cross_settle_flag():
    usdt = snapshot("binanceusdm", apr=5.0, settle="USDT")
    usdc = snapshot("hyperliquid", apr=45.0, settle="USDC")
    assert Opportunity.from_pair(usdt, usdc, holding_days=30).cross_settle is True
    same = snapshot("bybit", apr=45.0, settle="USDT")
    assert Opportunity.from_pair(usdt, same, holding_days=30).cross_settle is False


def test_pairing_different_assets_raises():
    with pytest.raises(ValueError):
        Opportunity.from_pair(
            snapshot("okx", base="BTC"),
            snapshot("bybit", base="ETH"),
            holding_days=30,
        )


def test_find_opportunities_respects_min_spread(config):
    snaps = (snapshot("okx", apr=10.0), snapshot("bybit", apr=12.0))  # spread 2 < 5
    assert find_opportunities(snaps, config) == ()


def test_find_opportunities_respects_max_spread():
    cfg = ScanConfig(min_spread=5.0, max_spread=100.0, min_volume=1_000_000.0)
    snaps = (snapshot("okx", apr=5.0), snapshot("bybit", apr=5000.0))
    assert find_opportunities(snaps, cfg) == ()


def test_find_opportunities_volume_filter(config):
    snaps = (
        snapshot("okx", apr=5.0, quote_volume=500.0),      # below 1e6 filter
        snapshot("bybit", apr=45.0, quote_volume=5_000_000.0),
    )
    # Only one liquid leg remains -> no pair possible.
    assert find_opportunities(snaps, config) == ()


def test_find_opportunities_min_volume_is_thinner_leg(config):
    snaps = (
        snapshot("okx", apr=5.0, quote_volume=9_000_000.0),
        snapshot("bybit", apr=45.0, quote_volume=2_000_000.0),
    )
    opp = find_opportunities(snaps, config)[0]
    assert opp.min_quote_volume == 2_000_000.0


def test_find_opportunities_sorted_by_net_apr(config):
    snaps = (
        snapshot("okx", base="BTC", apr=5.0),
        snapshot("bybit", base="BTC", apr=25.0),   # BTC spread 20
        snapshot("binanceusdm", base="ETH", apr=5.0),
        snapshot("kucoinfutures", base="ETH", apr=95.0),  # ETH spread 90
    )
    opps = find_opportunities(snaps, config)
    assert [o.base for o in opps][0] == "ETH"
    assert all(
        opps[i].net_apr >= opps[i + 1].net_apr for i in range(len(opps) - 1)
    )


def test_find_opportunities_all_pairs_for_three_venues(config):
    snaps = (
        snapshot("okx", apr=5.0),
        snapshot("bybit", apr=25.0),
        snapshot("binanceusdm", apr=55.0),
    )
    # 3 venues on one asset -> C(3, 2) = 3 pairs.
    assert len(find_opportunities(snaps, config)) == 3


def test_find_opportunities_empty_input(config):
    assert find_opportunities((), config) == ()
