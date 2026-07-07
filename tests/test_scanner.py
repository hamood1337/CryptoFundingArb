"""Tests for scan orchestration, using a fake ExchangeClient (no network)."""

from __future__ import annotations

import fundingarb.scanner as scanner_mod
from fundingarb.config import ScanConfig
from fundingarb.exchanges import ExchangeError, Instrument

from tests.conftest import snapshot


class FakeClient:
    """Programmable stand-in for ExchangeClient."""

    registry: dict = {}

    def __init__(self, exchange_id: str):
        self.exchange_id = exchange_id
        spec = self.registry[exchange_id]
        if spec.get("connect_error"):
            raise ExchangeError("cannot connect")
        self._instruments = spec.get("instruments", [])
        self._snapshots = spec.get("snapshots", [])
        self._universe_error = spec.get("universe_error", False)

    def list_instruments(self):
        if self._universe_error:
            raise ExchangeError("universe failed")
        return self._instruments

    def fetch_snapshots(self, instruments):
        wanted = {i.symbol for i in instruments}
        return [s for s in self._snapshots if s.symbol in wanted]


def _inst(exchange, base, symbol):
    return Instrument(exchange, base, symbol, "USDT", 5_000_000.0)


def test_scan_happy_path(monkeypatch):
    FakeClient.registry = {
        "okx": {
            "instruments": [_inst("okx", "BTC", "BTC/USDT:USDT")],
            "snapshots": [snapshot("okx", base="BTC", apr=5.0, symbol_override="BTC/USDT:USDT")],
        },
        "bybit": {
            "instruments": [_inst("bybit", "BTC", "BTC/USDT:USDT")],
            "snapshots": [snapshot("bybit", base="BTC", apr=45.0, symbol_override="BTC/USDT:USDT")],
        },
    }
    monkeypatch.setattr(scanner_mod, "ExchangeClient", FakeClient)

    result = scanner_mod.scan(ScanConfig(exchanges=("okx", "bybit"), min_spread=5.0))
    assert len(result.opportunities) == 1
    assert result.opportunities[0].gross_apr == 40.0
    assert result.scanned_exchanges == ("okx", "bybit")
    assert result.failed_exchanges == ()
    assert result.asset_count == 1


def test_scan_skips_single_venue_assets(monkeypatch):
    # ETH only on okx -> not fetched, no opportunity.
    FakeClient.registry = {
        "okx": {
            "instruments": [_inst("okx", "BTC", "BTC/USDT:USDT"), _inst("okx", "ETH", "ETH/USDT:USDT")],
            "snapshots": [snapshot("okx", base="BTC", apr=5.0, symbol_override="BTC/USDT:USDT")],
        },
        "bybit": {
            "instruments": [_inst("bybit", "BTC", "BTC/USDT:USDT")],
            "snapshots": [snapshot("bybit", base="BTC", apr=45.0, symbol_override="BTC/USDT:USDT")],
        },
    }
    monkeypatch.setattr(scanner_mod, "ExchangeClient", FakeClient)

    result = scanner_mod.scan(ScanConfig(exchanges=("okx", "bybit"), min_spread=5.0))
    assert result.asset_count == 1  # only BTC had two venues


def test_scan_records_failed_exchange(monkeypatch):
    FakeClient.registry = {
        "okx": {"connect_error": True},
        "bybit": {
            "instruments": [_inst("bybit", "BTC", "BTC/USDT:USDT")],
            "snapshots": [snapshot("bybit", base="BTC", apr=45.0, symbol_override="BTC/USDT:USDT")],
        },
    }
    monkeypatch.setattr(scanner_mod, "ExchangeClient", FakeClient)

    result = scanner_mod.scan(ScanConfig(exchanges=("okx", "bybit"), min_spread=5.0))
    assert "okx" in result.failed_exchanges
    assert result.scanned_exchanges == ("bybit",)


def test_scan_progress_hook_called(monkeypatch):
    FakeClient.registry = {
        "bybit": {
            "instruments": [_inst("bybit", "BTC", "BTC/USDT:USDT")],
            "snapshots": [],
        },
    }
    monkeypatch.setattr(scanner_mod, "ExchangeClient", FakeClient)
    seen = []
    scanner_mod.scan(ScanConfig(exchanges=("bybit",)), on_progress=lambda s, e: seen.append((s, e)))
    assert ("connect", "bybit") in seen
    assert ("funding", "bybit") in seen
