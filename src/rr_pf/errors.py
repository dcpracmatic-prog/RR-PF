"""Typed errors for RR-PF.

All of these subclass the builtin they replace, so existing code that
catches ``ValueError`` keeps working. The subclasses exist so consumers
(and auditors) can tell *why* something was rejected without parsing a
message string:

- ``CSRValidationError``: a CSR matrix description is malformed
  (bad shape, bad ``indptr``/``indices``, out-of-range column, ...).
- ``IntervalDomainError``: an interval operation was asked for outside
  its domain (negative interval under ``sqrt``, invalid bounds, ...).
  Division by an interval containing zero keeps raising the builtin
  ``ZeroDivisionError``.
"""
from __future__ import annotations


class CSRValidationError(ValueError):
    """A CSR matrix description failed structural validation."""


class IntervalDomainError(ValueError):
    """An interval operation was used outside its domain."""


class InvalidInputError(ValueError):
    """An input value was malformed (bad text for parse, negative
    radius, bad digits, negative bound, ...)."""
