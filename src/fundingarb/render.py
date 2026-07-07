"""Presentation: rich terminal tables, a bar chart, and data export.

Kept separate from the engine so the core has no UI dependencies and output
formats can change without touching the scan logic.
"""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from rich.console import Console
from rich.table import Table

from .models import Opportunity, ScanResult

console = Console()


def render_summary(result: ScanResult) -> None:
    """Print a one-line header describing the scan."""
    parts = [
        f"[bold]{len(result.opportunities)}[/] opportunities",
        f"{result.asset_count} assets",
        f"{len(result.scanned_exchanges)} venues",
        f"{result.duration_seconds:.1f}s",
    ]
    console.print("  ".join(parts), style="cyan")
    if result.failed_exchanges:
        console.print(
            f"[yellow]Skipped (unavailable): {', '.join(result.failed_exchanges)}[/]"
        )


def render_table(result: ScanResult, top_n: int) -> None:
    """Print the ranked opportunities as a rich table."""
    rows = result.opportunities[:top_n]
    if not rows:
        console.print("[yellow]No opportunities matched the current filters.[/]")
        return

    table = Table(title=f"Top {len(rows)} Funding-Rate Arbitrage Opportunities")
    table.add_column("Asset", style="bold white")
    table.add_column("Long (pay)", style="green")
    table.add_column("Short (earn)", style="red")
    table.add_column("Gross APR", justify="right")
    table.add_column("Net APR", justify="right")
    table.add_column("Break-even", justify="right")
    table.add_column("Min 24h Vol", justify="right")

    for opp in rows:
        table.add_row(
            _asset_label(opp),
            opp.long_exchange,
            opp.short_exchange,
            f"{opp.gross_apr:.1f}%",
            _net_apr_cell(opp.net_apr),
            _break_even_cell(opp.break_even_days),
            _humanize_volume(opp.min_quote_volume),
        )
    console.print(table)


def _asset_label(opp: Opportunity) -> str:
    return f"{opp.base} [dim]*[/]" if opp.cross_settle else opp.base


def _net_apr_cell(net_apr: float) -> str:
    color = "green" if net_apr > 0 else "red"
    return f"[{color}]{net_apr:.1f}%[/]"


def _break_even_cell(days: float) -> str:
    if days == float("inf"):
        return "[red]never[/]"
    return f"{days:.1f}d"


def _humanize_volume(volume: float) -> str:
    for threshold, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if volume >= threshold:
            return f"${volume / threshold:.1f}{suffix}"
    return f"${volume:.0f}"


def save_chart(result: ScanResult, path: Path, top_n: int) -> Path | None:
    """Render a gross-vs-net APR bar chart. Returns the path, or None if empty."""
    rows = result.opportunities[:top_n]
    if not rows:
        return None

    # Imported lazily so the core/CLI works without a plotting backend installed.
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = [f"{o.base}\n{o.long_exchange[:4]}/{o.short_exchange[:4]}" for o in rows]
    gross = [o.gross_apr for o in rows]
    net = [o.net_apr for o in rows]

    positions = range(len(rows))
    width = 0.4
    fig, ax = plt.subplots(figsize=(max(10, len(rows) * 0.9), 6))
    ax.bar([p - width / 2 for p in positions], gross, width, label="Gross APR", color="#4C9AFF")
    ax.bar([p + width / 2 for p in positions], net, width, label="Net APR (after fees)", color="#36B37E")
    ax.axhline(0, color="#555", linewidth=0.8)
    ax.set_ylabel("Annualised return (%)")
    ax.set_title(f"Top {len(rows)} Funding-Rate Arbitrage Opportunities")
    ax.set_xticks(list(positions))
    ax.set_xticklabels(labels, fontsize=8)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def export_data(result: ScanResult, path: Path) -> Path:
    """Write opportunities to JSON or CSV based on the file extension."""
    rows = [asdict(opp) for opp in result.opportunities]
    if path.suffix.lower() == ".csv":
        _write_csv(rows, path)
    else:
        path.write_text(json.dumps(rows, indent=2, default=_json_default))
    return path


def _write_csv(rows: list[dict], path: Path) -> None:
    if not rows:
        path.write_text("")
        return
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _json_default(value: object) -> object:
    if isinstance(value, float) and value == float("inf"):
        return None
    return str(value)
