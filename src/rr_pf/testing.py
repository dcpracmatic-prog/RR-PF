"""Helpers for consumers writing their own tests with RR-PF.

Importable without pytest: the helpers raise ``AssertionError`` with
a message that says exactly what failed, so they work inside a
pytest test and inside a plain script. They do not import pytest.

Example::

    from rr_pf import MNE
    from rr_pf.testing import assert_interval_contains

    def test_mi_funcion():
        assert_interval_contains(MNE.parse("0.[3]") * 3, 1)
"""
from __future__ import annotations

from fractions import Fraction

from .core import MNE, as_fraction

__all__ = ["assert_interval_contains", "assert_interval_within"]


def assert_interval_contains(iv: MNE, value) -> None:
    """Assert that the interval ``iv`` contains the exact ``value``.

    ``value`` goes through the same exact reading as ``MNE`` (a
    float is read by its decimal representation; use
    ``MNE.from_float`` first if you mean the binary value). Fails
    with the interval bounds and the value, so the failure is
    readable without re-running anything.
    """
    if not isinstance(iv, MNE):
        raise AssertionError(f"expected an MNE interval, got {iv!r}")
    exact = as_fraction(value) if not isinstance(value, MNE) else value
    if isinstance(exact, MNE):
        lo, hi = exact.bounds()
        ok = iv._lo <= lo and hi <= iv._hi
        detail = f"interval {exact!r}"
    else:
        ok = iv._lo <= exact <= iv._hi
        detail = f"value {exact}"
    if not ok:
        raise AssertionError(
            f"interval {iv!r} (bounds {iv.bounds()}) does not contain {detail}"
        )


def assert_interval_within(iv: MNE, lo, hi) -> None:
    """Assert that the interval ``iv`` lies inside ``[lo, hi]`` exactly.

    Both bounds are read exactly (``Fraction``, ``int``, ``str``,
    ``Decimal``). This is the check to use when a function must not
    return an interval wider than promised.
    """
    if not isinstance(iv, MNE):
        raise AssertionError(f"expected an MNE interval, got {iv!r}")
    elo, ehi = as_fraction(lo), as_fraction(hi)
    alo, ahi = iv.bounds()
    if not (elo <= alo and ahi <= ehi):
        raise AssertionError(
            f"interval {iv!r} (bounds {(alo, ahi)}) is not within "
            f"[{elo}, {ehi}]"
        )
