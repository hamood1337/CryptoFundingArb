"""Normalisation of venue-specific base assets to a common key.

Exchanges list high-supply tokens with a size multiplier baked into the
contract (``1000PEPE``, ``1MBONK``, ``kSHIB``). Funding is a percentage, so the
multiplier does not affect rate comparability — we strip it so the same
underlying asset lines up across venues.
"""

from __future__ import annotations

import re

# Leading contract-size multipliers seen across major venues.
_MULTIPLIER_PREFIX = re.compile(r"^(1000000|1000K|1000|100|10K|1M|1K|k)(?=[A-Z0-9])")


def normalize_base(base: str) -> str:
    """Return a comparison key for a base asset, stripping size multipliers.

    ``normalize_base("1000PEPE") == normalize_base("PEPE") == "PEPE"``. Falls
    back to the upper-cased input when no known multiplier prefix is present.
    """
    if not base:
        return base
    upper = base.upper()
    # 'k' prefix is lower-case by convention (kSHIB); handle before upper-casing.
    if base[0] == "k" and len(base) > 1 and base[1].isupper():
        return base[1:].upper()
    stripped = _MULTIPLIER_PREFIX.sub("", upper)
    return stripped or upper
