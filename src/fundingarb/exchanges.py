"""ccxt integration layer — the only module that touches the network.

Each :class:`ExchangeClient` wraps a ccxt exchange and exposes two operations:
build the tradable perpetual universe (with 24h volume) and fetch current
funding snapshots. Bulk funding is used where available, with a threaded
per-symbol fallback for venues (e.g. KuCoin) that lack it.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

import ccxt

from .funding import annualise, parse_interval_hours
from .models import FundingSnapshot
from .symbols import normalize_base

logger = logging.getLogger(__name__)

# Linear perpetuals settle in one of these; inverse/coin-margined are skipped.
_LINEAR_SETTLES = frozenset({"USDT", "USDC", "USD"})
_PER_SYMBOL_WORKERS = 8


@dataclass(frozen=True, slots=True)
class Instrument:
    """A tradable linear perpetual on one venue."""

    exchange: str
    base: str        # normalised comparison key, e.g. "PEPE"
    symbol: str      # venue-native ccxt symbol
    settle: str
    quote_volume: float


class ExchangeError(RuntimeError):
    """Raised when an exchange cannot be scanned at all."""


class ExchangeClient:
    """Thin, retry-aware wrapper around a single ccxt exchange."""

    def __init__(self, exchange_id: str) -> None:
        if not hasattr(ccxt, exchange_id):
            raise ExchangeError(f"Unknown ccxt exchange id: {exchange_id!r}")
        self.exchange_id = exchange_id
        self._client = self._make_client()

    def _make_client(self) -> ccxt.Exchange:
        return getattr(ccxt, self.exchange_id)(
            {"enableRateLimit": True, "options": {"defaultType": "swap"}}
        )

    @property
    def supports_bulk(self) -> bool:
        return bool(self._client.has.get("fetchFundingRates", False))

    # -- universe -----------------------------------------------------------

    def list_instruments(self) -> list[Instrument]:
        """Return liquid linear perpetuals with their 24h quote volume."""
        try:
            markets = self._client.load_markets()
            tickers = self._safe_fetch_tickers()
        except Exception as exc:  # noqa: BLE001 - surface a scan-level failure
            raise ExchangeError(
                f"{self.exchange_id}: failed to load markets/tickers: {exc}"
            ) from exc

        instruments: list[Instrument] = []
        for symbol, market in markets.items():
            if not self._is_linear_perp(market):
                continue
            ticker = tickers.get(symbol) or {}
            volume = ticker.get("quoteVolume") or 0.0
            instruments.append(
                Instrument(
                    exchange=self.exchange_id,
                    base=normalize_base(market.get("base") or ""),
                    symbol=symbol,
                    settle=market.get("settle") or "",
                    quote_volume=float(volume),
                )
            )
        logger.info("%s: %d linear perpetuals", self.exchange_id, len(instruments))
        return instruments

    @staticmethod
    def _is_linear_perp(market: dict) -> bool:
        return bool(
            market.get("swap")
            and market.get("active", True)
            and market.get("linear")
            and (market.get("settle") in _LINEAR_SETTLES)
        )

    def _safe_fetch_tickers(self) -> dict:
        try:
            return self._client.fetch_tickers() or {}
        except Exception as exc:  # noqa: BLE001 - volume is best-effort
            logger.warning("%s: fetch_tickers failed (%s); volumes unknown",
                           self.exchange_id, exc)
            return {}

    # -- funding ------------------------------------------------------------

    def fetch_snapshots(self, instruments: list[Instrument]) -> list[FundingSnapshot]:
        """Fetch current funding for the given instruments on this venue."""
        if not instruments:
            return []
        by_symbol = {inst.symbol: inst for inst in instruments}
        if self.supports_bulk:
            raw = self._fetch_bulk(list(by_symbol))
        else:
            raw = self._fetch_per_symbol(list(by_symbol))
        return self._to_snapshots(raw, by_symbol)

    def _fetch_bulk(self, symbols: list[str]) -> dict[str, dict]:
        """Bulk fetch, falling back to an explicit symbol list on failure.

        Some venues (Kraken) choke on a no-argument call because of expired
        dated futures, so we retry with the exact linear-perp symbols.
        """
        for attempt in (None, symbols):
            try:
                return self._client.fetch_funding_rates(attempt) or {}
            except Exception as exc:  # noqa: BLE001
                logger.warning("%s: bulk funding fetch failed (%s)",
                               self.exchange_id, exc)
        return {}

    def _fetch_per_symbol(self, symbols: list[str]) -> dict[str, dict]:
        """Threaded per-symbol fallback for venues without bulk funding."""
        results: dict[str, dict] = {}
        local = threading.local()

        def worker(symbol: str) -> tuple[str, dict | None]:
            client = getattr(local, "client", None)
            if client is None:
                client = self._make_client()
                local.client = client
            return symbol, _with_retry(
                lambda: client.fetch_funding_rate(symbol), self.exchange_id, symbol
            )

        with ThreadPoolExecutor(max_workers=_PER_SYMBOL_WORKERS) as pool:
            futures = [pool.submit(worker, s) for s in symbols]
            for future in as_completed(futures):
                symbol, data = future.result()
                if data:
                    results[symbol] = data
        return results

    def _to_snapshots(
        self,
        raw: dict[str, dict],
        by_symbol: dict[str, Instrument],
    ) -> list[FundingSnapshot]:
        snapshots: list[FundingSnapshot] = []
        for symbol, payload in raw.items():
            inst = by_symbol.get(symbol)
            if inst is None or payload is None:
                continue
            rate = payload.get("fundingRate")
            if rate is None:
                continue
            interval = parse_interval_hours(payload.get("interval"), self.exchange_id)
            snapshots.append(
                FundingSnapshot(
                    exchange=self.exchange_id,
                    base=inst.base,
                    symbol=symbol,
                    settle=inst.settle,
                    funding_rate=float(rate),
                    interval_hours=interval,
                    apr=annualise(float(rate), interval),
                    quote_volume=inst.quote_volume,
                )
            )
        logger.info("%s: %d funding snapshots", self.exchange_id, len(snapshots))
        return snapshots


def _with_retry(
    call,
    exchange_id: str,
    symbol: str,
    *,
    max_retries: int = 4,
    base_delay: float = 0.5,
):
    """Run ``call`` with exponential backoff on rate-limit errors."""
    for attempt in range(max_retries):
        try:
            return call()
        except ccxt.RateLimitExceeded:
            if attempt == max_retries - 1:
                logger.warning("%s %s: gave up after rate limits", exchange_id, symbol)
                return None
            delay = base_delay * (2 ** attempt) + random.uniform(0, 0.25)
            time.sleep(delay)
        except Exception as exc:  # noqa: BLE001 - skip this symbol, keep scanning
            logger.debug("%s %s: %s", exchange_id, symbol, exc)
            return None
    return None
