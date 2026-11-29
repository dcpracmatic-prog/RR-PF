"""Exact sparse matrix-vector product over ``Fraction``: a test oracle.

Intended as a slow, obviously-correct reference for other projects' test
suites (HBAG, MORPH): feed it a small CSR matrix and a vector, compare
against the implementation under test.

Entries are converted only through exact paths: ``int``, ``Fraction``,
``str`` (e.g. ``"1/10"``, ``"0.1"``) and ``Decimal``. ``float`` is rejected
on purpose: ``float(0.1)`` is a binary value, and silently choosing either
reading of it would hide the very class of error this oracle is for.
Convert floats explicitly, e.g. ``Fraction(0.1)``, if you mean the binary value.
"""
from __future__ import annotations

import math
import operator
from decimal import Decimal
from fractions import Fraction
from typing import Iterable, NamedTuple, Sequence

from . import core as _core
from .errors import CSRValidationError


def _as_index(value, what: str) -> int:
    """One CSR index, strictly: a real integer, nothing else.

    ``operator.index`` accepts ``int`` and integer-like types such as
    ``numpy.int64`` (which define ``__index__``) and rejects ``float``,
    ``str``, ``Fraction`` and ``Decimal``. ``bool`` defines ``__index__``
    too, so it is rejected explicitly first: ``True`` is not column 1.

    This is the fix for the 3.1.1 bug: the old code used ``int(value)``,
    which silently truncated ``0.9`` to ``0``, ``1.9`` to ``1`` and
    ``2.9`` to ``2``, and accepted ``"0"`` and ``True``. A matrix built
    from ``indices=[0.9]`` then multiplied the wrong column without any
    error. An index that is not an integer is now rejected.
    """
    if isinstance(value, bool):
        raise CSRValidationError(f"{what} must be an integer index, got bool")
    # numpy.bool_ is not a Python bool, but it is still a bool: reject
    # it by dtype kind ('b') without importing numpy.
    dtype = getattr(value, "dtype", None)
    if dtype is not None and getattr(dtype, "kind", None) == "b":
        raise CSRValidationError(f"{what} must be an integer index, got bool")
    try:
        return operator.index(value)
    except TypeError:
        raise CSRValidationError(
            f"{what} must be an integer index, got {type(value).__name__}"
        ) from None


def exact(value) -> Fraction:
    """Convert one entry to Fraction without rounding. Rejects float."""
    if isinstance(value, Fraction):
        return value
    if isinstance(value, bool):
        raise TypeError("bool is not a matrix entry")
    if isinstance(value, int):
        return Fraction(value)
    # numpy.bool_ no es un bool de Python, pero sigue siendo un bool:
    # se rechaza por dtype kind ('b') sin importar numpy. (No define
    # __index__ en este numpy, así que sin este cheque caería al
    # rechazo final con un mensaje menos claro.)
    dtype = getattr(value, "dtype", None)
    if dtype is not None and getattr(dtype, "kind", None) == "b":
        raise TypeError("bool is not a matrix entry")
    if hasattr(value, "__index__"):
        # Integer-like scalars such as numpy.int64: exact, no rounding.
        # numpy floats have no __index__ and fall through to the float
        # rejection below.
        return Fraction(operator.index(value))
    if isinstance(value, Decimal):
        return Fraction(value)
    if isinstance(value, str):
        return Fraction(value.strip())
    if isinstance(value, float):
        raise TypeError(
            "float rejected by the oracle; pass Fraction(x) for the binary value "
            "or a str/Decimal for the decimal one"
        )
    raise TypeError(f"unsupported entry type: {type(value).__name__}")


class ExactCSR:
    """CSR matrix with Fraction entries. Validated on construction.

    Index rules (strict since 3.1.2): ``shape``, ``indptr`` and ``indices``
    must be real integers. ``numpy.int64`` and other ``__index__`` types
    are accepted; ``float``, ``str``, ``Fraction``, ``Decimal`` and
    ``bool`` are rejected, never truncated or coerced.

    Canonical-form note, documented rather than silently assumed:
    indices inside one row need not be sorted, and a column may appear
    more than once in a row. Duplicate entries are *summed*, i.e. the
    matrix is the dense matrix whose ``[i, j]`` entry is the sum of all
    stored entries for ``(i, j)``. ``matvec``/``spmm`` follow that rule,
    so the result always agrees with the dense reference in
    ``rr_pf.audit``. What is rejected is anything that would change
    which entry a value belongs to.
    """

    __slots__ = ("shape", "indptr", "indices", "data")

    def __init__(self, shape, indptr, indices, data) -> None:
        try:
            shape = tuple(shape)
        except TypeError:
            raise CSRValidationError("shape must be a pair (nrows, ncols)") from None
        if len(shape) != 2:
            raise CSRValidationError(
                f"shape must be a pair (nrows, ncols), got length {len(shape)}"
            )
        nrows, ncols = (_as_index(shape[0], "nrows"), _as_index(shape[1], "ncols"))
        if nrows < 0 or ncols < 0:
            raise CSRValidationError("shape must be non-negative")
        try:
            indptr = tuple(_as_index(p, "indptr entry") for p in indptr)
            indices = tuple(_as_index(j, "column index") for j in indices)
        except TypeError:
            raise CSRValidationError("indptr and indices must be sequences") from None
        # Un str no es una secuencia de entradas: "12" se iteraría
        # como '1', '2' y se aceptaría como dos entradas. Y un data
        # no iterable (un int) debe dar CSRValidationError, no
        # TypeError crudo; el TypeError de exact() por una entrada
        # float/bool sí se propaga tal cual (es el rechazo
        # documentado de esas entradas).
        if isinstance(data, (str, bytes)):
            raise CSRValidationError("data debe ser una secuencia de entradas, no texto")
        try:
            data_iter = iter(data)
        except TypeError:
            raise CSRValidationError("data debe ser una secuencia de entradas") from None
        data = tuple(exact(v) for v in data_iter)
        if len(indptr) != nrows + 1:
            raise CSRValidationError(f"indptr must have length nrows+1 = {nrows + 1}")
        if indptr[0] != 0:
            raise CSRValidationError("indptr[0] must be 0")
        if any(b < a for a, b in zip(indptr, indptr[1:])):
            raise CSRValidationError("indptr must be non-decreasing")
        nnz = indptr[-1]
        if len(indices) != nnz or len(data) != nnz:
            raise CSRValidationError("indices and data must have length indptr[-1]")
        if any(not (0 <= j < ncols) for j in indices):
            raise CSRValidationError("column index out of range")
        self.shape = (nrows, ncols)
        self.indptr = indptr
        self.indices = indices
        self.data = data

    @classmethod
    def from_dense(cls, rows: Sequence[Sequence]) -> "ExactCSR":
        """Build from a list of rows; zero entries are not stored."""
        nrows = len(rows)
        ncols = len(rows[0]) if nrows else 0
        if any(len(r) != ncols for r in rows):
            raise CSRValidationError("ragged rows")
        indptr, indices, data = [0], [], []
        for row in rows:
            for j, v in enumerate(row):
                fv = exact(v)
                if fv != 0:
                    indices.append(j)
                    data.append(fv)
            indptr.append(len(indices))
        return cls((nrows, ncols), indptr, indices, data)

    # -- serialización estable (formato versionado, v1) ----------------
    # Igual que MNE: JSON con entradas exactas como texto y versión
    # dentro del documento. `from_dict` reusa el constructor, así que
    # la validación estricta de índices se aplica también al cargar.
    def to_dict(self) -> dict:
        return {
            "format": "rr_pf.ExactCSR",
            "version": 1,
            "shape": list(self.shape),
            "indptr": list(self.indptr),
            "indices": list(self.indices),
            "data": [str(d) for d in self.data],
        }

    @classmethod
    def from_dict(cls, d) -> "ExactCSR":
        if not isinstance(d, dict) or d.get("format") != "rr_pf.ExactCSR":
            raise ValueError("no es un documento rr_pf.ExactCSR")
        version = d.get("version")
        if type(version) is not int or version != 1:
            raise ValueError(
                f"versión de formato no soportada: {version!r} (solo 1)"
            )
        # Un documento corrupto se rechaza con ValueError, no con
        # KeyError/TypeError crudos: quien captura ValueError (el
        # contrato de from_dict) debe poder tratarlo como inválido.
        for key in ("shape", "indptr", "indices", "data"):
            if key not in d:
                raise CSRValidationError(f"documento ExactCSR sin campo {key!r}")
        try:
            return cls(d["shape"], d["indptr"], d["indices"], d["data"])
        except TypeError as exc:
            raise CSRValidationError(f"documento ExactCSR inválido: {exc}") from None

    def to_json(self) -> str:
        import json

        return json.dumps(self.to_dict(), sort_keys=True)

    @classmethod
    def from_json(cls, text) -> "ExactCSR":
        import json

        try:
            d = json.loads(text)
        except Exception:
            raise ValueError("JSON no válido para ExactCSR") from None
        return cls.from_dict(d)

    def matvec(self, x: Iterable) -> list[Fraction]:
        """Exact y = A @ x. Returns a list of Fraction of length nrows."""
        xs = [exact(v) for v in x]
        if len(xs) != self.shape[1]:
            raise ValueError(f"x must have length {self.shape[1]}, got {len(xs)}")
        y: list[Fraction] = []
        for i in range(self.shape[0]):
            acc = Fraction(0)
            for k in range(self.indptr[i], self.indptr[i + 1]):
                acc += self.data[k] * xs[self.indices[k]]
            y.append(acc)
        if _core._AUDIT_MODE:
            # Audit mode: recompute from the dense reconstruction and
            # compare. The import is lazy: rr_pf.audit imports this
            # module, so importing it here at call time avoids a cycle.
            from .audit import _check_matvec_dense

            _check_matvec_dense(self, xs, y)
        return y


    def spmm(self, B: Sequence[Sequence]) -> list[list[Fraction]]:
        """Exact Y = A @ B for a dense B of shape (ncols, K).

        Returns nrows lists of K Fractions. Entries of B go through ``exact``,
        so floats are rejected here as well.
        """
        rows = [[exact(v) for v in row] for row in B]
        if len(rows) != self.shape[1]:
            raise ValueError(f"B must have {self.shape[1]} rows, got {len(rows)}")
        K = len(rows[0]) if rows else 0
        if any(len(r) != K for r in rows):
            raise ValueError("ragged B")
        Y: list[list[Fraction]] = []
        for i in range(self.shape[0]):
            acc = [Fraction(0)] * K
            for k in range(self.indptr[i], self.indptr[i + 1]):
                a = self.data[k]
                brow = rows[self.indices[k]]
                for j in range(K):
                    acc[j] += a * brow[j]
            Y.append(acc)
        if _core._AUDIT_MODE:
            # Audit mode: recompute from the dense reconstruction and
            # compare. Importación perezosa como en matvec.
            from .audit import _check_spmm_dense

            _check_spmm_dense(self, rows, Y)
        return Y


def csr_matvec_exact(shape, indptr, indices, data, x) -> list[Fraction]:
    """Convenience wrapper: validate a CSR matrix and return exact A @ x."""
    return ExactCSR(shape, indptr, indices, data).matvec(x)


class Violation(NamedTuple):
    """One entry outside its bound. ``error`` is None when approx is not finite."""

    row: int
    col: int
    approx: object
    expected: Fraction
    error: Fraction | None


def _approx_fraction(value) -> Fraction | None:
    """Exact value of an approximation: floats as their binary value
    (``Fraction(x)``), other types through ``exact``. None if not finite."""
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return Fraction(value)
    return exact(value)


def check_bounds(approx, expected, bound) -> list[Violation]:
    """Per-entry check: every |approx[i][j] - expected[i][j]| must be <= bound.

    ``expected`` is an exact matrix (e.g. the output of ``ExactCSR.spmm``).
    ``approx`` may hold floats, read as their binary values. ``bound`` goes
    through ``exact``, so a float bound is rejected. Returns the violations;
    an empty list means every entry is within bound.
    """
    tol = exact(bound)
    if tol < 0:
        raise ValueError("bound must be non-negative")
    if len(approx) != len(expected):
        raise ValueError(f"approx has {len(approx)} rows, expected {len(expected)}")
    out: list[Violation] = []
    for i, (arow, erow) in enumerate(zip(approx, expected)):
        if len(arow) != len(erow):
            raise ValueError(f"row {i}: approx has {len(arow)} entries, expected {len(erow)}")
        for j, (a, e) in enumerate(zip(arow, erow)):
            fe = exact(e)
            fa = _approx_fraction(a)
            if fa is None:
                out.append(Violation(i, j, a, fe, None))
                continue
            err = abs(fa - fe)
            if err > tol:
                out.append(Violation(i, j, a, fe, err))
    return out


def assert_within_bounds(approx, expected, bound) -> None:
    """Test helper: raise AssertionError listing the first violations, if any."""
    bad = check_bounds(approx, expected, bound)
    if bad:
        shown = "; ".join(
            f"[{v.row},{v.col}] approx={v.approx!r} expected={v.expected} error={v.error}"
            for v in bad[:5]
        )
        raise AssertionError(f"{len(bad)} entries outside bound {bound}: {shown}")
