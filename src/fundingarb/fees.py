"""Trading-fee schedules and the cost math for a delta-neutral funding trade.

A funding-rate arbitrage holds two opposing perpetual positions (long one
venue, short another). Opening and later closing both legs means four taker
fills. These functions turn that into a break-even and a net-APR figure so an
opportunity's raw spread can be judged against its real cost.

Fee values are public standard-tier reference rates (fraction of notional) and
are intended to be overridden for a specific account's VIP tier.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import HOURS_PER_YEAR  # noqa: F401  (kept for callers/tests)


@dataclass(frozen=True, slots=True)
class FeeSchedule:
    """Maker/taker fees for one venue, expressed as a fraction of notional."""

    maker: float
    taker: float

    def rate(self, *, use_maker: bool) -> float:
        return self.maker if use_maker else self.taker


# Standard-tier perpetual-futures fees (fraction of notional), spot-checked
# against each venue's public fee page. Override per account as needed.
DEFAULT_FEES: dict[str, FeeSchedule] = {
    "binanceusdm": FeeSchedule(maker=0.0002, taker=0.0005),
    "bybit": FeeSchedule(maker=0.0002, taker=0.00055),
    "okx": FeeSchedule(maker=0.0002, taker=0.0005),
    "kucoinfutures": FeeSchedule(maker=0.0002, taker=0.0006),
    "krakenfutures": FeeSchedule(maker=0.0002, taker=0.0005),
    "hyperliquid": FeeSchedule(maker=0.0001, taker=0.00035),
}

# Used when a venue is not in the table above; deliberately pessimistic.
FALLBACK_FEE = FeeSchedule(maker=0.0002, taker=0.0006)


def fee_for(exchange: str, fees: dict[str, FeeSchedule] | None = None) -> FeeSchedule:
    """Return the fee schedule for an exchange, falling back to a safe default."""
    table = fees if fees is not None else DEFAULT_FEES
    return table.get(exchange, FALLBACK_FEE)


def round_trip_cost_pct(
    long_exchange: str,
    short_exchange: str,
    *,
    use_maker: bool = False,
    fees: dict[str, FeeSchedule] | None = None,
) -> float:
    """Total trading cost to open **and** close both legs, as % of notional.

    Four fills: open+close on the long leg and open+close on the short leg.
    """
    long_fee = fee_for(long_exchange, fees).rate(use_maker=use_maker)
    short_fee = fee_for(short_exchange, fees).rate(use_maker=use_maker)
    return 2.0 * (long_fee + short_fee) * 100.0


def break_even_days(gross_apr: float, cost_pct: float) -> float:
    """Days of funding capture needed to pay back the round-trip cost.

    Returns infinity if there is no positive edge to amortise the cost.
    """
    if gross_apr <= 0:
        return float("inf")
    daily_apr = gross_apr / 365.0
    return cost_pct / daily_apr


def net_apr(gross_apr: float, cost_pct: float, holding_days: float) -> float:
    """Annualised return after amortising the one-off round-trip cost.

    The cost is a fixed % of notional; spread it over the holding period and
    re-annualise to compare like-for-like against the gross APR.
    """
    if holding_days <= 0:
        raise ValueError("holding_days must be positive.")
    annualised_cost = cost_pct * (365.0 / holding_days)
    return gross_apr - annualised_cost
