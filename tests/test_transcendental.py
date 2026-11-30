"""Tests de exp y log rigurosos (#12).

La referencia es `decimal` con 70 dígitos: `Decimal.exp()` y
`Decimal.ln()` son correctamente redondeados a la precisión del
contexto, así que son un oráculo independiente de la implementación
de series de Taylor en `core.py`. Cada caso comprueba dos cosas:
el valor verdadero (convertido a Fraction exacta desde Decimal)
está dentro del intervalo, y el ancho del intervalo es el prometido
(<= 10**-digits para un punto).
"""
import random
from decimal import Decimal, getcontext
from fractions import Fraction

import pytest

from rr_pf import IntervalDomainError, InvalidInputError, MNE

getcontext().prec = 70


def _dec(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


def _check_encloses(iv, true_value: Decimal, digits=50):
    # Mensajes cortos a propósito: las cotas pueden tener miles de
    # dígitos y formatearlas supera el límite de int->str de Python.
    lo, hi = iv.bounds()
    true = Fraction(true_value)
    assert lo <= true <= hi, "valor verdadero fuera del intervalo"
    assert hi - lo <= Fraction(1, 10 ** digits), "ancho mayor que 10**-digits"


@pytest.mark.parametrize("q", ["0", "1", "-1", "2", "-2", "1/3", "10", "-10", "1/7"])
def test_exp_punto_encierra_decimal(q):
    iv = MNE(Fraction(q)).exp()
    _check_encloses(iv, _dec(Fraction(q)).exp())


def test_exp_cero_es_exactamente_uno():
    assert MNE(0).exp().exact == 1


def test_exp_intervalo_encierra_puntos():
    iv = MNE._from_bounds(Fraction(-1), Fraction(1, 2)).exp()
    for t in (Fraction(-1), Fraction(0), Fraction(1, 2), Fraction(1, 4)):
        lo, hi = iv.bounds()
        true = Fraction(_dec(t).exp())
        assert lo <= true <= hi


def test_exp_digits_corto():
    iv = MNE(Fraction(1)).exp(digits=5)
    _check_encloses(iv, _dec(Fraction(1)).exp(), digits=5)


def test_exp_rechaza_demasiado_grande():
    with pytest.raises(InvalidInputError):
        MNE(1001).exp()


@pytest.mark.parametrize("q", ["1", "2", "10", "1/3", "1/2", "100", "3/2"])
def test_log_punto_encierra_decimal(q):
    iv = MNE(Fraction(q)).log()
    _check_encloses(iv, _dec(Fraction(q)).ln())


def test_log_uno_es_exactamente_cero():
    assert MNE(1).log().exact == 0


def test_log_intervalo_encierra_puntos():
    iv = MNE._from_bounds(Fraction(1, 2), Fraction(1)).log()
    for t in (Fraction(1, 2), Fraction(3, 4), Fraction(1)):
        lo, hi = iv.bounds()
        true = Fraction(_dec(t).ln())
        assert lo <= true <= hi


def test_log_rechaza_no_positivo():
    with pytest.raises(IntervalDomainError):
        MNE(0).log()
    with pytest.raises(IntervalDomainError):
        MNE(Fraction(-1), Fraction(1, 2)).log()
    with pytest.raises(IntervalDomainError):
        MNE(-5).log()


def test_exp_log_son_inversas_en_intervalo():
    # exp(log(x)) encierra x y log(exp(x)) encierra x, para x > 0.
    x = MNE(Fraction(3, 2))
    lo, hi = x.exp().log().bounds()
    assert lo <= Fraction(3, 2) <= hi
    lo, hi = x.log().exp().bounds()
    assert lo <= Fraction(3, 2) <= hi


def test_exp_log_aleatorios_con_semilla():
    # Precisión 120: exp(50) ~ 5e21, y con 70 dígitos el propio
    # Decimal de referencia tiene un error absoluto ~1e-48, mayor
    # que el ancho 1e-50 del enclosure. Con 120 dígitos el error
    # de referencia es ~1e-98, muy por debajo.
    from decimal import localcontext

    rng = random.Random(20261129)
    with localcontext() as ctx:
        ctx.prec = 120
        for _ in range(30):
            q = Fraction(rng.randint(-50, 50), rng.randint(1, 9))
            iv = MNE(q).exp()
            _check_encloses(iv, _dec(q).exp())
            if q > 0:
                iv = MNE(q).log()
                _check_encloses(iv, _dec(q).ln())
