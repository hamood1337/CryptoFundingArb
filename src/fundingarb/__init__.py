"""fundingarb — cross-exchange perpetual funding-rate arbitrage scanner.

Public API::

    from fundingarb import ScanConfig, scan
    result = scan(ScanConfig(min_spread=10))
    for opp in result.opportunities:
        print(opp.base, opp.net_apr)
"""

from __future__ import annotations

from .arbitrage import find_opportunities
from .config import DEFAULT_EXCHANGES, ScanConfig
from .models import FundingSnapshot, Opportunity, ScanResult
from .scanner import scan

__version__ = "1.0.0"

__all__ = [
    "ScanConfig",
    "ScanResult",
    "Opportunity",
    "FundingSnapshot",
    "DEFAULT_EXCHANGES",
    "find_opportunities",
    "scan",
    "__version__",
]
