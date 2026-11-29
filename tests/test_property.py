"""Property-based tests (#9) con Hypothesis.

A diferencia de los tests aleatorizados de `test_correspondence.py`
(semilla fija, 400 casos), estos generan casos nuevos en cada
corrida y Hypothesis reduce automáticamente cualquier contraejemplo
a su forma mínima. Si uno falla, el `print` del ejemplo mínimo está
en la salida de pytest.

Propiedades que se comprueban:

- Las operaciones de intervalo contienen el resultado exacto de
  puntos muestreados dentro de los operandos (la propiedad
  semántica, no la implementación).
- `sqrt` encierra la raíz de puntos muestreados (por `lo² <= t <= hi²`).
- La validación CSR es un fuzz: para entradas arbitrarias (válidas
  o inválidas), o bien `ExactCSR` rechaza, o bien su `matvec`
  coincide con la referencia densa reconstruida. Nunca un resultado
  silenciosamente incorrecto.
- Serialización y certificados hacen round-trip.
"""
from fractions import Fraction

import pytest
from hypothesis import given, settings, strategies as st

from rr_pf import MNE, ExactCSR
from rr_pf.audit import (
    certificate_for_matvec,
    certificate_for_mne,
    dense_matvec,
    verify_certificate,
)

pytest.importorskip("hypothesis")


fracs = st.builds(Fraction,
                  st.integers(min_value=-240, max_value=240),
                  st.integers(min_value=1, max_value=12))


@st.composite
def intervals(draw):
    lo = draw(fracs)
    width = draw(st.builds(Fraction,
                           st.integers(min_value=0, max_value=60),
                           st.integers(min_value=1, max_value=12)))
    return MNE._from_bounds(lo, lo + width)


@st.composite
def nonzero_intervals(draw):
    iv = draw(intervals())
    lo, hi = iv.bounds()
    if lo <= 0 <= hi:
        # Desplazar el intervalo entero a un lado de cero: a la
        # derecha, [hi+1, hi+1+ancho]; a la izquierda,
        # [lo-1-ancho, lo-1]. Desplazar solo 1 no basta cuando el
        # ancho es mayor que 1: el intervalo seguiría conteniendo 0.
        width = hi - lo
        if draw(st.booleans()):
            iv = MNE._from_bounds(hi + 1, hi + 1 + width)
        else:
            iv = MNE._from_bounds(lo - 1 - width, lo - 1)
    return iv


def _sample_points(iv, rng_values=(0, 1, 2)):
    lo, hi = iv.bounds()
    pts = [lo, hi, (lo + hi) / 2]
    return pts


@settings(max_examples=60, deadline=None)
@given(a=intervals(), b=intervals())
def test_prop_add_sub_mul_contienen_puntos(a, b):
    for op, fn in (("+", lambda x, y: x + y), ("-", lambda x, y: x - y),
                   ("*", lambda x, y: x * y)):
        r = fn(a, b)
        for t in _sample_points(a):
            for s in _sample_points(b):
                v = {"+": t + s, "-": t - s, "*": t * s}[op]
                lo, hi = r.bounds()
                assert lo <= v <= hi, f"{op}: {v} fuera de {r!r}"


@settings(max_examples=60, deadline=None)
@given(a=intervals(), b=nonzero_intervals())
def test_prop_div_contiene_puntos(a, b):
    r = a / b
    for t in _sample_points(a):
        for s in _sample_points(b):
            if s == 0:
                continue
            lo, hi = r.bounds()
            assert lo <= t / s <= hi


@settings(max_examples=40, deadline=None)
@given(a=intervals())
def test_prop_sqrt_encierra_raices(a):
    lo, hi = a.bounds()
    if lo < 0:
        with pytest.raises(Exception):
            a.sqrt()
        return
    r = a.sqrt(digits=10)
    rlo, rhi = r.bounds()
    for t in _sample_points(a):
        assert rlo * rlo <= t <= rhi * rhi, f"sqrt: {t} fuera de {r!r}"


@st.composite
def csr_inputs(draw):
    """Entradas CSR arbitrarias: a veces válidas, a veces no."""
    nrows = draw(st.integers(min_value=0, max_value=3))
    ncols = draw(st.integers(min_value=0, max_value=3))
    nnz = draw(st.integers(min_value=0, max_value=5))
    indptr = draw(st.lists(
        st.integers(min_value=0, max_value=5), min_size=nrows + 1,
        max_size=nrows + 1))
    indices = draw(st.lists(
        st.integers(min_value=-1, max_value=4), min_size=nnz, max_size=nnz))
    data = draw(st.lists(fracs, min_size=nnz, max_size=nnz))
    x = draw(st.lists(fracs, min_size=ncols, max_size=ncols))
    return (nrows, ncols), indptr, indices, data, x


@settings(max_examples=200, deadline=None)
@given(case=csr_inputs())
def test_fuzz_csr_o_rechaza_o_coincide_con_denso(case):
    """Fuzz de validación CSR: nunca un matvec silenciosamente malo.

    El bug 3.1.1 era exactamente de esta clase: entradas inválidas
    aceptadas con reinterpretación silenciosa. Aquí, si el
    constructor acepta, el resultado debe coincidir con la
    referencia densa reconstruida desde lo aceptado.
    """
    shape, indptr, indices, data, x = case
    try:
        csr = ExactCSR(shape, indptr, indices, data)
    except (ValueError, TypeError):
        return  # rechazar es correcto
    y = csr.matvec(x)
    nrows, ncols = csr.shape
    rows = [[Fraction(0)] * ncols for _ in range(nrows)]
    for i in range(nrows):
        for k in range(csr.indptr[i], csr.indptr[i + 1]):
            rows[i][csr.indices[k]] += csr.data[k]
    assert y == dense_matvec(rows, x)


@settings(max_examples=200, deadline=None)
@given(bad=st.one_of(st.floats(allow_nan=False, allow_infinity=False),
                     st.text(min_size=1, max_size=2),
                     st.booleans(),
                     st.builds(Fraction,
                               st.integers(min_value=-25, max_value=25),
                               st.integers(min_value=2, max_value=5))))
def test_fuzz_indices_no_enteros_se_rechazan(bad):
    with pytest.raises((ValueError, TypeError)):
        ExactCSR((1, 2), [0, 1], [bad], [1])


@settings(max_examples=40, deadline=None)
@given(a=intervals(), b=intervals())
def test_prop_certificados_y_serializacion(a, b):
    for op in ("add", "sub", "mul"):
        assert verify_certificate(certificate_for_mne(op, a, b)) is True
    assert MNE.from_dict(a.to_dict()).bounds() == a.bounds()
    assert MNE.from_json(a.to_json()).bounds() == a.bounds()


@settings(max_examples=40, deadline=None)
@given(case=csr_inputs())
def test_prop_certificado_matvec(case):
    shape, indptr, indices, data, x = case
    try:
        csr = ExactCSR(shape, indptr, indices, data)
    except (ValueError, TypeError):
        return
    assert verify_certificate(certificate_for_matvec(csr, x)) is True
    assert ExactCSR.from_dict(csr.to_dict()).matvec(x) == csr.matvec(x)
