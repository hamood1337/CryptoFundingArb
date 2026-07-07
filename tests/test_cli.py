"""Tests for the argparse CLI wiring, with the scan itself mocked out."""

from __future__ import annotations

import fundingarb.cli as cli
from fundingarb.config import ScanConfig
from fundingarb.models import ScanResult

from tests.conftest import snapshot
from fundingarb.arbitrage import find_opportunities


def _fake_result() -> ScanResult:
    snaps = (snapshot("okx", base="BTC", apr=5.0), snapshot("bybit", base="BTC", apr=45.0))
    return ScanResult(
        opportunities=find_opportunities(snaps, ScanConfig(min_spread=5.0)),
        snapshots=snaps,
        scanned_exchanges=("okx", "bybit"),
    )


def test_parser_defaults():
    args = cli.build_parser().parse_args([])
    assert args.min_spread == 5.0
    assert args.top_n == 15
    assert args.maker_fees is False


def test_config_from_args_roundtrip():
    args = cli.build_parser().parse_args(
        ["--min-spread", "10", "--max-spread", "200", "--exchanges", "okx", "bybit", "--maker-fees"]
    )
    config = cli._config_from_args(args)
    assert config.min_spread == 10.0
    assert config.max_spread == 200.0
    assert config.exchanges == ("okx", "bybit")
    assert config.use_maker_fees is True


def test_main_success(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "scan", lambda config, on_progress=None: _fake_result())
    code = cli.main(
        ["--export", str(tmp_path / "out.json"), "--chart", str(tmp_path / "c.png")]
    )
    assert code == 0
    assert (tmp_path / "out.json").exists()
    assert (tmp_path / "c.png").exists()


def test_main_invalid_config_returns_2(monkeypatch):
    # max_spread <= min_spread is rejected by ScanConfig.
    assert cli.main(["--min-spread", "10", "--max-spread", "5"]) == 2


def test_main_handles_scan_failure(monkeypatch):
    def boom(config, on_progress=None):
        raise RuntimeError("network down")

    monkeypatch.setattr(cli, "scan", boom)
    assert cli.main([]) == 1
