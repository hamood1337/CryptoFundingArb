"""Tests for the ccxt adapter, using fakes so no network is touched."""

from __future__ import annotations

import ccxt
import pytest

from fundingarb.exchanges import ExchangeClient, ExchangeError, Instrument, _with_retry


class FakeExchange:
    """Minimal stand-in for a ccxt exchange."""

    def __init__(self, *, bulk: bool, markets: dict, tickers: dict, funding: dict):
        self.has = {"fetchFundingRates": bulk}
        self._markets = markets
        self._tickers = tickers
        self._funding = funding

    def load_markets(self):
        return self._markets

    def fetch_tickers(self):
        return self._tickers

    def fetch_funding_rates(self, symbols=None):
        return self._funding


def make_client(fake: FakeExchange, exchange_id: str = "binanceusdm") -> ExchangeClient:
    client = ExchangeClient(exchange_id)  # ccxt ctor is offline
    client._client = fake
    return client


LINEAR_MARKET = {
    "BTC/USDT:USDT": {
        "swap": True, "active": True, "linear": True,
        "settle": "USDT", "base": "BTC",
    },
    # inverse contract must be filtered out
    "BTC/USD:BTC": {
        "swap": True, "active": True, "linear": False,
        "settle": "BTC", "base": "BTC",
    },
    # spot market must be filtered out
    "ETH/USDT": {
        "swap": False, "active": True, "linear": True,
        "settle": "USDT", "base": "ETH",
    },
}


def test_unknown_exchange_id_raises():
    with pytest.raises(ExchangeError):
        ExchangeClient("not_a_real_exchange")


def test_list_instruments_filters_to_linear_perps():
    fake = FakeExchange(
        bulk=True,
        markets=LINEAR_MARKET,
        tickers={"BTC/USDT:USDT": {"quoteVolume": 1234.0}},
        funding={},
    )
    instruments = make_client(fake).list_instruments()
    assert len(instruments) == 1
    inst = instruments[0]
    assert inst.symbol == "BTC/USDT:USDT"
    assert inst.base == "BTC"
    assert inst.quote_volume == 1234.0


def test_list_instruments_survives_ticker_failure():
    class NoTickers(FakeExchange):
        def fetch_tickers(self):
            raise ccxt.NetworkError("boom")

    fake = NoTickers(bulk=True, markets=LINEAR_MARKET, tickers={}, funding={})
    instruments = make_client(fake).list_instruments()
    assert instruments[0].quote_volume == 0.0  # best-effort volume


def test_list_instruments_wraps_market_failure():
    class NoMarkets(FakeExchange):
        def load_markets(self):
            raise ccxt.NetworkError("down")

    fake = NoMarkets(bulk=True, markets={}, tickers={}, funding={})
    with pytest.raises(ExchangeError):
        make_client(fake).list_instruments()


def test_fetch_snapshots_annualises_from_interval():
    fake = FakeExchange(
        bulk=True,
        markets=LINEAR_MARKET,
        tickers={},
        funding={"BTC/USDT:USDT": {"fundingRate": 0.0001, "interval": "1h"}},
    )
    inst = Instrument("binanceusdm", "BTC", "BTC/USDT:USDT", "USDT", 5_000_000.0)
    snaps = make_client(fake).fetch_snapshots([inst])
    assert len(snaps) == 1
    assert snaps[0].interval_hours == 1
    assert snaps[0].apr == pytest.approx(87.6)


def test_fetch_snapshots_skips_missing_rate():
    fake = FakeExchange(
        bulk=True, markets=LINEAR_MARKET, tickers={},
        funding={"BTC/USDT:USDT": {"fundingRate": None, "interval": "8h"}},
    )
    inst = Instrument("binanceusdm", "BTC", "BTC/USDT:USDT", "USDT", 1.0)
    assert make_client(fake).fetch_snapshots([inst]) == []


def test_fetch_snapshots_empty_input_short_circuits():
    fake = FakeExchange(bulk=True, markets={}, tickers={}, funding={})
    assert make_client(fake).fetch_snapshots([]) == []


def test_bulk_retries_with_explicit_symbols_on_failure():
    calls = []

    class FlakyBulk(FakeExchange):
        def fetch_funding_rates(self, symbols=None):
            calls.append(symbols)
            if symbols is None:  # first (no-arg) attempt fails, like Kraken
                raise ccxt.BadSymbol("expired dated future")
            return {"BTC/USDT:USDT": {"fundingRate": 0.0001, "interval": "8h"}}

    fake = FlakyBulk(bulk=True, markets=LINEAR_MARKET, tickers={}, funding={})
    inst = Instrument("krakenfutures", "BTC", "BTC/USDT:USDT", "USDT", 1.0)
    snaps = make_client(fake, "krakenfutures").fetch_snapshots([inst])
    assert len(snaps) == 1
    assert calls == [None, ["BTC/USDT:USDT"]]  # fell back to explicit symbols


def test_per_symbol_fallback_used_when_no_bulk():
    # KuCoin-style venue: no bulk support, fetched one symbol at a time.
    class PerSymbol(FakeExchange):
        def fetch_funding_rate(self, symbol):
            return {"fundingRate": 0.0002, "interval": "8h"}

    fake = PerSymbol(bulk=False, markets=LINEAR_MARKET, tickers={}, funding={})
    client = make_client(fake, "kucoinfutures")
    client._make_client = lambda: fake  # thread-local workers reuse the fake
    assert client.supports_bulk is False
    inst = Instrument("kucoinfutures", "BTC", "BTC/USDT:USDT", "USDT", 1_000_000.0)
    snaps = client.fetch_snapshots([inst])
    assert len(snaps) == 1
    assert snaps[0].funding_rate == 0.0002


def test_with_retry_gives_up_after_rate_limits():
    attempts = {"n": 0}

    def always_rate_limited():
        attempts["n"] += 1
        raise ccxt.RateLimitExceeded("slow down")

    result = _with_retry(always_rate_limited, "x", "BTC", max_retries=3, base_delay=0)
    assert result is None
    assert attempts["n"] == 3


def test_with_retry_returns_none_on_other_errors():
    def boom():
        raise ValueError("nope")

    assert _with_retry(boom, "x", "BTC", max_retries=3, base_delay=0) is None
