"""Tests for rendering, chart, and data export."""

from __future__ import annotations

import csv
import json

from fundingarb.config import ScanConfig
from fundingarb.models import ScanResult
from fundingarb.render import (
    _humanize_volume,
    export_data,
    render_summary,
    render_table,
    save_chart,
)
from fundingarb.arbitrage import find_opportunities

from tests.conftest import snapshot


def _result() -> ScanResult:
    snaps = (
        snapshot("okx", base="BTC", apr=5.0),
        snapshot("bybit", base="BTC", apr=45.0),
    )
    opps = find_opportunities(snaps, ScanConfig(min_spread=5.0))
    return ScanResult(
        opportunities=opps,
        snapshots=snaps,
        scanned_exchanges=("okx", "bybit"),
        failed_exchanges=("kucoinfutures",),
        duration_seconds=12.3,
    )


def test_humanize_volume():
    assert _humanize_volume(2_500_000_000) == "$2.5B"
    assert _humanize_volume(3_400_000) == "$3.4M"
    assert _humanize_volume(7_800) == "$7.8K"
    assert _humanize_volume(120) == "$120"


def test_render_does_not_raise():
    result = _result()
    render_summary(result)          # smoke: rich output to console
    render_table(result, top_n=10)


def test_render_table_handles_empty():
    empty = ScanResult(opportunities=(), snapshots=(), scanned_exchanges=("okx",))
    render_table(empty, top_n=5)    # must not raise


def test_export_json(tmp_path):
    path = export_data(_result(), tmp_path / "out.json")
    rows = json.loads(path.read_text())
    assert rows and rows[0]["base"] == "BTC"
    assert "net_apr" in rows[0]


def test_export_csv(tmp_path):
    path = export_data(_result(), tmp_path / "out.csv")
    rows = list(csv.DictReader(path.read_text().splitlines()))
    assert rows[0]["base"] == "BTC"


def test_export_csv_empty_writes_file(tmp_path):
    empty = ScanResult(opportunities=(), snapshots=(), scanned_exchanges=("okx",))
    path = export_data(empty, tmp_path / "empty.csv")
    assert path.exists()


def test_save_chart_creates_file(tmp_path):
    path = save_chart(_result(), tmp_path / "chart.png", top_n=10)
    assert path is not None and path.exists()


def test_save_chart_empty_returns_none(tmp_path):
    empty = ScanResult(opportunities=(), snapshots=(), scanned_exchanges=("okx",))
    assert save_chart(empty, tmp_path / "none.png", top_n=10) is None
