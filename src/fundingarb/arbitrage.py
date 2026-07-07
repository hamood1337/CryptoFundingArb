"""Turn per-venue funding snapshots into ranked arbitrage opportunities.

Pure function of its inputs: no network, no global state, no mutation of the
arguments. Given the snapshots and a config it returns a fresh, sorted tuple of
:class:`~fundingarb.models.Opportunity`.
"""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations

from .config import ScanConfig
from .fees import DEFAULT_FEES, FeeSchedule
from .models import FundingSnapshot, Opportunity


def _group_by_base(
    snapshots: tuple[FundingSnapshot, ...],
    min_volume: float,
) -> dict[str, list[FundingSnapshot]]:
    """Bucket liquid snapshots by base asset (one snapshot per venue kept)."""
    grouped: dict[str, dict[str, FundingSnapshot]] = defaultdict(dict)
    for snap in snapshots:
        if snap.quote_volume < min_volume:
            continue
        # Keep the deepest market if a venue somehow reports the base twice.
        existing = grouped[snap.base].get(snap.exchange)
        if existing is None or snap.quote_volume > existing.quote_volume:
            grouped[snap.base][snap.exchange] = snap
    return {base: list(byex.values()) for base, byex in grouped.items()}


def find_opportunities(
    snapshots: tuple[FundingSnapshot, ...],
    config: ScanConfig,
    fee_table: dict[str, FeeSchedule] | None = None,
) -> tuple[Opportunity, ...]:
    """Compute every qualifying cross-venue spread, ranked by net APR.

    An asset must trade on at least two venues (after the liquidity filter) to
    produce a spread. Opportunities below ``config.min_spread`` gross APR are
    dropped; the rest are sorted by net APR descending.
    """
    fees = fee_table if fee_table is not None else DEFAULT_FEES
    by_base = _group_by_base(snapshots, config.min_volume)

    opportunities: list[Opportunity] = []
    for legs in by_base.values():
        if len(legs) < 2:
            continue
        for a, b in combinations(legs, 2):
            opp = Opportunity.from_pair(
                a,
                b,
                holding_days=config.holding_days,
                use_maker=config.use_maker_fees,
                fee_table=fees,
            )
            if opp.gross_apr < config.min_spread:
                continue
            if config.max_spread is not None and opp.gross_apr > config.max_spread:
                continue
            opportunities.append(opp)

    # Sort by net APR (the number that actually matters), then gross as a tiebreak.
    opportunities.sort(key=lambda o: (o.net_apr, o.gross_apr), reverse=True)
    return tuple(opportunities)
