"""Tests que matan mutantes reales de core.py (mutmut, 3.1.2).

Cada test cita el mutante que mata, con su nombre de mutmut.
Los supervivientes que quedan estan clasificados en
docs/COVERAGE.md: mensajes de error (el texto no es API),
guardas con holgura (el mutante sigue cumpliendo el contrato),
una rama defensiva muerta, el borde exp(1000) (calcularlo
tarda minutos) y un mutante de parse que solo se distingue
colgando (con estos tests pasa a "timed out", no a "survived").
"""

from fractions import Fraction

import pytest

from rr_pf import MNE
from rr_pf.audit import audit_mode
from rr_pf.errors import InvalidInputError


def test_mne_de_mne_con_radio():
    # __init____mutmut_10 (__lo - radius -> + radius) y
    # __init____mutmut_12 (__hi + radius -> - radius).
    assert MNE(MNE(5), 1).bounds() == (Fraction(4), Fraction(6))
    assert MNE(MNE(5), 0).bounds() == (Fraction(5), Fraction(5))
    assert MNE(MNE(5)).bounds() == (Fraction(5), Fraction(5))


def test_parse_punto_solo_rechazado():
    # parse__mutmut_87 (whole == "" -> != ""), 88 y 90
    # (comparar con "XXXX"): "." ya no entra en la guarda y
    # el mutante llega a int("") con ValueError en vez de
    # InvalidInputError.
    with pytest.raises(InvalidInputError):
        MNE.parse(".")
    with pytest.raises(InvalidInputError):
        MNE.parse("-.")


def test_parse_tres_puntos_infiere_periodo():
    # parse__mutmut_29 (t[:-3] -> t[:-4]), 42 (< 2 -> <= 2),
    # 43 (< 2 -> < 3), 48 (dec[-3]: IndexError con len 2),
    # 54 (while and -> or: IndexError), 72 (no_per = "XXXX").
    assert MNE.parse("1.33...").exact == Fraction(4, 3)
    assert MNE.parse("1.333...").exact == Fraction(4, 3)
    assert MNE.parse("1.1233...").exact == Fraction(337, 300)
    assert MNE.parse("0.999...").exact == Fraction(1)


def test_parse_tres_puntos_malformado():
    # parse__mutmut_41 (or -> and: IndexError en "1.3..."),
    # 45 (dec[-2] != dec[-2]: "1.23..." dejaria de levantar),
    # 47 (dec[+2]: IndexError), 48 (dec[-3]: IndexError),
    # 37 (split(".", 1) -> split("."): ValueError al desempaquetar)
    # y 40 (split(".", 2): lo mismo).
    for texto in ("1.3...", "1.23...", "1.2.33...", "1.2...", "12..."):
        with pytest.raises(InvalidInputError):
            MNE.parse(texto)


def test_parse_parentesis_desparejo():
    # parse__mutmut_7 ("(" in t and ")" in t -> or): con solo
    # ")" el mutante reemplaza y acepta "1.5[3)" como 1.5333...
    with pytest.raises(InvalidInputError):
        MNE.parse("1.5[3)")
    with pytest.raises(InvalidInputError):
        MNE.parse("1.5(3]")


def test_to_json_ordenado():
    # to_json__mutmut_2 (sort_keys=True -> None), 4 (sin
    # sort_keys) y 5 (sort_keys=False): el JSON debe salir
    # con las claves ordenadas, no en orden de insercion.
    assert MNE(1).to_json() == (
        '{"format": "rr_pf.MNE", "hi": "1", "lo": "1", "version": 1}'
    )


def test_contains_borde_inferior_incluido():
    # contains__mutmut_2 (self._lo <= value._lo -> <): un
    # intervalo que comparte la cota inferior si esta dentro.
    outer = MNE._from_bounds(Fraction(0), Fraction(2))
    assert outer.contains(MNE._from_bounds(Fraction(0), Fraction(1)))
    assert outer.contains(MNE._from_bounds(Fraction(1), Fraction(2)))
    assert not outer.contains(MNE._from_bounds(Fraction(-1), Fraction(1)))


def test_aritmetica_con_escalares():
    # __add____mutmut_4 y __sub____mutmut_4 (MNE(other) ->
    # MNE(None) para el operando no-MNE).
    assert (MNE(1) + 2).exact == Fraction(3)
    assert (MNE(5) - 2).exact == Fraction(3)
    assert (MNE(2) * 3).exact == Fraction(6)
    assert (MNE(6) / 2).exact == Fraction(3)
    assert (2 + MNE(1)).exact == Fraction(3)
    assert (6 - MNE(1)).exact == Fraction(5)


def test_audit_mode_cubre_sub_mul_div():
    # __sub____mutmut_8/9/10/11/16/17, __mul____mutmut_17/18/19/
    # 20/25/26 y __truediv____mutmut_26/27/28/29/34/35: los
    # argumentos de _audit_check (op, a, b, result). Con el modo
    # audit activo, un None o una op desconocida levanta en la
    # referencia (ValueError / AttributeError) y el test falla.
    with audit_mode():
        assert (MNE(5) - MNE(2)).exact == Fraction(3)
        assert (MNE(2) * MNE(3)).exact == Fraction(6)
        assert (MNE(1) / MNE(2)).exact == Fraction(1, 2)
        assert (MNE(1) + MNE(2)).exact == Fraction(3)


def test_exp_log_digits_cero():
    # exp__mutmut_4/5 y log__mutmut_4/5 (digits < 0 -> <= 0 /
    # < 1): digits=0 es valido, ancho <= 1 y encierra el valor.
    r = MNE(1).exp(digits=0)
    assert r.bounds()[1] - r.bounds()[0] <= 1
    assert r.bounds()[0] <= Fraction(271828, 100000) <= r.bounds()[1]
    s = MNE(2).log(digits=0)
    assert s.bounds()[1] - s.bounds()[0] <= 1
    assert s.bounds()[0] <= Fraction(693147, 1000000) <= s.bounds()[1]


def test_exp_log_digits_invalido():
    # exp__mutmut_2 y log__mutmut_2 (or -> and en la validacion):
    # con digits=-1 el mutante no levanta InvalidInputError
    # (llega a 10**-1, un float) y con digits="x" levanta
    # TypeError en la comparacion.
    for digits in (-1, "x", 1.5):
        with pytest.raises(InvalidInputError):
            MNE(1).exp(digits=digits)
        with pytest.raises(InvalidInputError):
            MNE(2).log(digits=digits)


def test_igualdad():
    # __eq____mutmut_1 (and -> or entre cotas) y __eq____mutmut_4
    # (and -> or en la comparacion exacta).
    a = MNE._from_bounds(Fraction(0), Fraction(1))
    assert a != MNE._from_bounds(Fraction(0), Fraction(2))
    assert a != MNE._from_bounds(Fraction(1), Fraction(1))
    assert a == MNE._from_bounds(Fraction(0), Fraction(1))
    assert MNE(1) != 2
    assert not (MNE(1) == 2)
    assert MNE(1) == Fraction(1)


def test_str_exacto():
    # __str____mutmut_1 (is not None -> is None) y
    # __str____mutmut_2 (str(self.exact) -> str(None)).
    assert str(MNE(1)) == "1"
    assert str(MNE(0)) == "0"
    assert str(MNE(Fraction(1, 3))) == "1/3"
    assert str(MNE._from_bounds(Fraction(0), Fraction(1))) == "[0, 1]"
