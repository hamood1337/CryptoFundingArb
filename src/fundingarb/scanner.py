"""Scan orchestration: fetch across venues, then rank opportunities.

Ties the I/O layer (:mod:`fundingarb.exchanges`) to the pure arbitrage engine
(:mod:`fundingarb.arbitrage`). A failure on one venue degrades gracefully — it
is recorded and the scan continues with the rest.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from typing import Callable

from .arbitrage import find_opportunities
from .config import ScanConfig
from .exchanges import ExchangeClient, ExchangeError, Instrument
from .models import FundingSnapshot, ScanResult

logger = logging.getLogger(__name__)

# Called with (stage, exchange) so a UI can render progress; optional.
ProgressHook = Callable[[str, str], None]


def _noop(stage: str, exchange: str) -> None:  # pragma: no cover - trivial
    return None


def scan(config: ScanConfig, on_progress: ProgressHook | None = None) -> ScanResult:
    """Run a full scan and return ranked opportunities with metadata."""
    progress = on_progress or _noop
    started = time.perf_counter()

    clients, failed = _connect(config.exchanges, progress)
    instruments = _collect_instruments(clients, progress, failed)
    candidate_bases = _bases_on_multiple_venues(instruments)

    snapshots = _collect_snapshots(clients, instruments, candidate_bases, progress, failed)
    opportunities = find_opportunities(tuple(snapshots), config)

    duration = time.perf_counter() - started
    scanned = tuple(cid for cid in config.exchanges if cid not in failed)
    logger.info(
        "Scan complete: %d opportunities across %d assets in %.1fs",
        len(opportunities), len({s.base for s in snapshots}), duration,
    )
    return ScanResult(
        opportunities=opportunities,
        snapshots=tuple(snapshots),
        scanned_exchanges=scanned,
        failed_exchanges=tuple(sorted(failed)),
        duration_seconds=duration,
    )


def _connect(
    exchange_ids: tuple[str, ...],
    progress: ProgressHook,
) -> tuple[dict[str, ExchangeClient], set[str]]:
    clients: dict[str, ExchangeClient] = {}
    failed: set[str] = set()
    for exchange_id in exchange_ids:
        progress("connect", exchange_id)
        try:
            clients[exchange_id] = ExchangeClient(exchange_id)
        except ExchangeError as exc:
            logger.error("Skipping %s: %s", exchange_id, exc)
            failed.add(exchange_id)
    return clients, failed


def _collect_instruments(
    clients: dict[str, ExchangeClient],
    progress: ProgressHook,
    failed: set[str],
) -> list[Instrument]:
    instruments: list[Instrument] = []
    for exchange_id, client in clients.items():
        progress("universe", exchange_id)
        try:
            instruments.extend(client.list_instruments())
        except ExchangeError as exc:
            logger.error("Skipping %s: %s", exchange_id, exc)
            failed.add(exchange_id)
    return instruments


def _bases_on_multiple_venues(instruments: list[Instrument]) -> set[str]:
    """Bases that trade on >= 2 venues — the only ones that can form a spread."""
    venues_per_base: dict[str, set[str]] = defaultdict(set)
    for inst in instruments:
        venues_per_base[inst.base].add(inst.exchange)
    return {base for base, venues in venues_per_base.items() if len(venues) >= 2}


def _collect_snapshots(
    clients: dict[str, ExchangeClient],
    instruments: list[Instrument],
    candidate_bases: set[str],
    progress: ProgressHook,
    failed: set[str],
) -> list[FundingSnapshot]:
    by_exchange: dict[str, list[Instrument]] = defaultdict(list)
    for inst in instruments:
        if inst.base in candidate_bases:
            by_exchange[inst.exchange].append(inst)

    snapshots: list[FundingSnapshot] = []
    for exchange_id, client in clients.items():
        if exchange_id in failed:
            continue
        progress("funding", exchange_id)
        try:
            snapshots.extend(client.fetch_snapshots(by_exchange.get(exchange_id, [])))
        except ExchangeError as exc:
            logger.error("Funding fetch failed for %s: %s", exchange_id, exc)
            failed.add(exchange_id)
    return snapshots
