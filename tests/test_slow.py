"""Tests lentos: se saltan por defecto (ver tests/conftest.py).

Correr explícitamente con:

    pytest --run-slow
    pytest --run-slow tests/test_slow.py

Tardan minutos porque el enclosure exacto de exp(1000) trabaja
con Fraction de millones de dígitos: la reducción de rango hace
m = 11 cuadrados y cada cuadrado duplica el tamaño de los
denominadores (ver docs/COVERAGE.md). Calidad, no velocidad.
"""

from decimal import Decimal, getcontext
from fractions import Fraction

import pytest

from rr_pf import MNE


@pytest.mark.slow
def test_exp_1000_borde_de_la_guarda():
    # _exp_bounds__mutmut_8: `abs(value) > 1000` -> `>= 1000`.
    # Con el mutante, MNE(1000).exp(digits=0) levanta
    # InvalidInputError; con el código real devuelve un enclosure
    # válido. Medido: 682 s (11m22s) en la corrida que pasa;
    # 792 s en otra corrida con la máquina más cargada
    # (ver docs/COVERAGE.md). El test se corre explícito;
    # mutmut no lo corre (se salta por defecto), así que en la
    # tabla de mutmut este mutante sigue como "survived" y aquí
    # queda su killer documentado.
    r = MNE(1000).exp(digits=0)
    lo, hi = r.bounds()
    assert hi - lo <= 1  # contrato de ancho para digits=0
    assert lo > 0  # exp es positiva
    # El oráculo Decimal necesita precisión ABSOLUTA, no relativa:
    # el enclosure mide <= 1 de ancho absoluto, pero exp(1000) es
    # ~1.97e434 (435 dígitos antes del punto). Con prec=60 el
    # Decimal se equivoca en ~1e374 absoluto y cae fuera del
    # enclosure aunque el enclosure sea correcto (eso fue lo que
    # hizo fallar la primera versión de este test). Con prec=500
    # el error absoluto es ~1e-65, despreciable frente al ancho 1.
    getcontext().prec = 500
    d = Fraction(Decimal(1000).exp())
    getcontext().prec = 600
    d2 = Fraction(Decimal(1000).exp())
    # Las dos precisiones coinciden hasta ~1e-50 absoluto: el
    # oráculo es mucho más fino que el enclosure que comprueba.
    assert abs(d - d2) < Fraction(1, 10**50)
    # OJO: no comparar Fraction con Decimal directamente: Decimal
    # convierte el Fraction de millones de dígitos a Decimal y esa
    # conversión es cuadrática (tarda muchísimo). Se pasa el Decimal
    # a Fraction exacto primero (500 dígitos, barato) y la
    # comparación es Fraction contra Fraction.
    assert lo <= d <= hi
