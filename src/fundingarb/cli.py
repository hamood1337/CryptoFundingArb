"""Command-line interface for the funding-rate arbitrage scanner."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from rich.logging import RichHandler
from rich.status import Status

from .config import DEFAULT_EXCHANGES, ScanConfig
from .render import console, export_data, render_summary, render_table, save_chart
from .scanner import scan

_STAGE_LABELS = {
    "connect": "Connecting to",
    "universe": "Loading markets on",
    "funding": "Fetching funding on",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fundingarb",
        description="Scan crypto perpetual venues for funding-rate arbitrage.",
    )
    parser.add_argument("--min-spread", type=float, default=5.0,
                        help="Minimum gross APR spread %% to report (default: 5.0)")
    parser.add_argument("--max-spread", type=float, default=None,
                        help="Optional gross APR cap to hide ephemeral spikes")
    parser.add_argument("--min-volume", type=float, default=1_000_000.0,
                        help="Minimum 24h quote volume per leg in USD (default: 1e6)")
    parser.add_argument("--holding-days", type=float, default=30.0,
                        help="Assumed holding period for net-APR math (default: 30)")
    parser.add_argument("--top-n", type=int, default=15,
                        help="Number of opportunities to show (default: 15)")
    parser.add_argument("--exchanges", nargs="+", default=list(DEFAULT_EXCHANGES),
                        metavar="ID", help="ccxt exchange ids to scan")
    parser.add_argument("--maker-fees", action="store_true",
                        help="Cost with maker fees instead of taker (optimistic)")
    parser.add_argument("--chart", type=Path, metavar="PATH",
                        help="Save a bar chart to this path (e.g. opportunities.png)")
    parser.add_argument("--export", type=Path, metavar="PATH",
                        help="Export all opportunities to .json or .csv")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Show per-exchange logging")
    return parser


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(console=console, show_path=False, markup=True)],
    )


def _config_from_args(args: argparse.Namespace) -> ScanConfig:
    return ScanConfig(
        exchanges=tuple(args.exchanges),
        min_spread=args.min_spread,
        max_spread=args.max_spread,
        min_volume=args.min_volume,
        holding_days=args.holding_days,
        top_n=args.top_n,
        use_maker_fees=args.maker_fees,
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _configure_logging(args.verbose)

    try:
        config = _config_from_args(args)
    except ValueError as exc:
        console.print(f"[red]Invalid configuration:[/] {exc}")
        return 2

    console.rule("[bold cyan]Funding-Rate Arbitrage Scanner")
    try:
        with Status("Scanning venues...", console=console) as status:
            def on_progress(stage: str, exchange: str) -> None:
                label = _STAGE_LABELS.get(stage, stage)
                status.update(f"{label} [bold]{exchange}[/]...")

            result = scan(config, on_progress=on_progress)
    except Exception as exc:  # noqa: BLE001 - top-level guard for a clean exit
        console.print(f"[red]Scan failed:[/] {exc}")
        return 1

    render_summary(result)
    render_table(result, config.top_n)
    _write_outputs(args, result, config)
    return 0


def _write_outputs(args: argparse.Namespace, result, config: ScanConfig) -> None:
    if args.chart:
        saved = save_chart(result, args.chart, config.top_n)
        if saved:
            console.print(f"[green]Chart saved:[/] {saved}")
    if args.export:
        exported = export_data(result, args.export)
        console.print(f"[green]Data exported:[/] {exported}")


if __name__ == "__main__":
    raise SystemExit(main())
