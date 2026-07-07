"""Pure funding-rate math: interval parsing and annualisation.

No network here — everything is deterministic and unit-testable.
"""

from __future__ import annotations

import re

from .config import DEFAULT_INTERVAL_HOURS, HOURS_PER_YEAR

_INTERVAL_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([hHdD])?\s*$")


def parse_interval_hours(
    interval: str | int | float | None,
    exchange: str,
) -> int:
    """Resolve a funding interval to whole hours.

    Accepts ccxt's string form ("8h", "1h", "1d"), a numeric hour count, or
    ``None`` — in which case the per-exchange default is used. Always returns a
    positive integer so downstream division is safe.
    """
    if isinstance(interval, (int, float)) and not isinstance(interval, bool):
        hours = int(round(interval))
        return hours if hours > 0 else _default_interval(exchange)

    if isinstance(interval, str):
        match = _INTERVAL_RE.match(interval)
        if match:
            value = float(match.group(1))
            unit = (match.group(2) or "h").lower()
            hours = value * 24 if unit == "d" else value
            rounded = int(round(hours))
            if rounded > 0:
                return rounded

    return _default_interval(exchange)


def _default_interval(exchange: str) -> int:
    return DEFAULT_INTERVAL_HOURS.get(exchange, 8)


def annualise(funding_rate: float, interval_hours: int) -> float:
    """Convert a per-interval funding rate into an annualised percentage.

    A rate charged every ``interval_hours`` compounds ``8760 / interval_hours``
    times a year; we report the simple (non-compounded) annualisation in
    percent, which is the market convention for funding APR.
    """
    if interval_hours <= 0:
        raise ValueError("interval_hours must be positive.")
    periods_per_year = HOURS_PER_YEAR / interval_hours
    return funding_rate * periods_per_year * 100.0
