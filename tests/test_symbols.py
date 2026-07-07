"""Tests for base-asset normalisation."""

from __future__ import annotations

import pytest

from fundingarb.symbols import normalize_base


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("1000PEPE", "PEPE"),
        ("1MPEPE", "PEPE"),
        ("1MBONK", "BONK"),
        ("kSHIB", "SHIB"),
        ("kPEPE", "PEPE"),
        ("1000000MOG", "MOG"),
        ("BTC", "BTC"),
        ("eth", "ETH"),
        ("", ""),
    ],
)
def test_normalize_base(raw, expected):
    assert normalize_base(raw) == expected


def test_normalize_is_idempotent():
    assert normalize_base(normalize_base("1000PEPE")) == "PEPE"


def test_multiplier_variants_collapse_together():
    assert normalize_base("1000PEPE") == normalize_base("kPEPE") == normalize_base("PEPE")
