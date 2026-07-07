"""Immutable domain models shared across the scanner.

All models are frozen dataclasses: transformations return new instances rather
than mutating in place.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import fees as fee_math


@dataclass(frozen=True, slots=True)
class FundingSnapshot:
    """A single venue's current funding picture for one base asset."""

    exchange: str
    base: str            # normalised asset, e.g. "BTC"
    symbol: str          # venue-native symbol, e.g. "BTC/USDT:USDT"
    settle: str          # settlement currency, e.g. "USDT" / "USDC" / "USD"
    funding_rate: float  # rate for a single interval (fraction)
    interval_hours: int
    apr: float           # annualised funding rate (%)
    quote_volume: float  # 24h quote volume (USD-ish), 0.0 if unknown


@dataclass(frozen=True, slots=True)
class Opportunity:
    """A delta-neutral funding spread between two venues for one asset.

    Convention: you go **long** the lower-APR leg (you pay less / receive more
    of the negative funding) and **short** the higher-APR leg, capturing
    ``short_apr - long_apr`` before costs.
    """

    base: str
    long_exchange: str
    short_exchange: str
    long_apr: float
    short_apr: float
    long_settle: str
    short_settle: str
    gross_apr: float          # short_apr - long_apr, always >= 0
    min_quote_volume: float   # thinner of the two legs (binding liquidity)
    round_trip_cost_pct: float
    net_apr: float
    break_even_days: float

    @property
    def cross_settle(self) -> bool:
        """True when the two legs settle in different currencies (extra basis risk)."""
        return self.long_settle != self.short_settle

    @classmethod
    def from_pair(
        cls,
        a: FundingSnapshot,
        b: FundingSnapshot,
        *,
        holding_days: float,
        use_maker: bool = False,
        fee_table: dict[str, fee_math.FeeSchedule] | None = None,
    ) -> "Opportunity":
        """Build an opportunity from two snapshots of the same base asset."""
        if a.base != b.base:
            raise ValueError(f"Cannot pair different assets: {a.base} vs {b.base}")

        long_leg, short_leg = (a, b) if a.apr <= b.apr else (b, a)
        gross_apr = short_leg.apr - long_leg.apr

        cost_pct = fee_math.round_trip_cost_pct(
            long_leg.exchange,
            short_leg.exchange,
            use_maker=use_maker,
            fees=fee_table,
        )
        return cls(
            base=a.base,
            long_exchange=long_leg.exchange,
            short_exchange=short_leg.exchange,
            long_apr=long_leg.apr,
            short_apr=short_leg.apr,
            long_settle=long_leg.settle,
            short_settle=short_leg.settle,
            gross_apr=gross_apr,
            min_quote_volume=min(long_leg.quote_volume, short_leg.quote_volume),
            round_trip_cost_pct=cost_pct,
            net_apr=fee_math.net_apr(gross_apr, cost_pct, holding_days),
            break_even_days=fee_math.break_even_days(gross_apr, cost_pct),
        )


@dataclass(frozen=True, slots=True)
class ScanResult:
    """The outcome of one scan: opportunities plus provenance metadata."""

    opportunities: tuple[Opportunity, ...]
    snapshots: tuple[FundingSnapshot, ...]
    scanned_exchanges: tuple[str, ...]
    failed_exchanges: tuple[str, ...] = field(default_factory=tuple)
    duration_seconds: float = 0.0

    @property
    def asset_count(self) -> int:
        return len({s.base for s in self.snapshots})
