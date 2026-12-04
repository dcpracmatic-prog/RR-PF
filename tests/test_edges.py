import pickle
import threading
from fractions import Fraction

import pytest

from rr_pf import (
    CSRValidationError,
    ExactCSR,
    IntervalDomainError,
    InvalidInputError,
    MNE,
    exact_sum,
    kahan_sum,
)
from rr_pf.oracle import exact
from rr_pf.testing import assert_interval_contains, assert_interval_within


# ---------- #11 serialización estable ------------------------------------

def test_mne_serializa_y_vuelve():
    a = MNE(Fraction(1, 3), Fraction(1, 7))
    again = MNE.from_dict(a.to_dict())
    assert again.bounds() == a.bounds()
    assert MNE.from_json(a.to_json()).bounds() == a.bounds()
    assert a.to_dict()["version"] == 1 and a.to_dict()["format"] == "rr_pf.MNE"


def test_mne_serializacion_rechaza_version_desconocida_y_formato():
    a = MNE(2)
    d = a.to_dict()
    d["version"] = 99
    with pytest.raises(InvalidInputError):
        MNE.from_dict(d)
    with pytest.raises(InvalidInputError):
        MNE.from_dict({"format": "otro", "version": 1})
    with pytest.raises(InvalidInputError):
        MNE.from_json("{no json")


def test_csr_serializa_y_vuelve_y_valida_al_cargar():
    csr = ExactCSR.from_dense([[1, "1/3"], [0, 2]])
    again = ExactCSR.from_dict(csr.to_dict())
    assert (again.shape, again.indptr, again.indices, again.data) == (
        csr.shape, csr.indptr, csr.indices, csr.data)
    assert ExactCSR.from_json(csr.to_json()).matvec([3, 3]) == [Fraction(4), Fraction(6)]
    d = csr.to_dict()
    d["indices"] = [0.9]  # type: ignore
    with pytest.raises(CSRValidationError):
        ExactCSR.from_dict(d)
    # Un no-dict no debe colarse por el `or` de la guarda: un mutante
    # que lo cambiaba a `and` hacía que una lista lanzara AttributeError
    # (sin .get) en vez de ValueError.
    with pytest.raises(ValueError):
        ExactCSR.from_dict([])  # type: ignore
    with pytest.raises(ValueError):
        MNE.from_dict([])  # type: ignore


def test_pickle_roundtrip():
    a = MNE(Fraction(1, 3), Fraction(1, 10))
    assert pickle.loads(pickle.dumps(a)).bounds() == a.bounds()
    csr = ExactCSR.from_dense([[1, 2], [3, 4]])
    loaded = pickle.loads(pickle.dumps(csr))
    assert loaded.matvec([1, 1]) == [Fraction(3), Fraction(7)]


# ---------- #13 interop NumPy controlada ----------------------------------

def test_exact_acepta_enteros_numpy_y_rechaza_bool_y_float():
    np = pytest.importorskip("numpy")
    assert exact(np.int64(5)) == Fraction(5)
    assert exact(np.int32(-3)) == Fraction(-3)
    with pytest.raises(TypeError):
        exact(np.bool_(True))
    with pytest.raises(TypeError):
        exact(np.float64(0.5))
    assert MNE(np.int64(2)).exact == 2


# ---------- #14 helpers pytest --------------------------------------------

def test_assert_interval_contains_y_within():
    iv = MNE(1, Fraction(1, 10))
    assert_interval_contains(iv, 1)
    assert_interval_contains(iv, Fraction(11, 10))
    assert_interval_contains(iv, MNE(Fraction(1)))
    with pytest.raises(AssertionError):
        assert_interval_contains(iv, Fraction(2))
    with pytest.raises(AssertionError):
        assert_interval_contains(iv, MNE(0, Fraction(1, 5)))
    assert_interval_within(iv, Fraction(9, 10), Fraction(11, 10))
    with pytest.raises(AssertionError):
        assert_interval_within(iv, 1, Fraction(11, 10))


# ---------- #7 errores tipados --------------------------------------------

def test_errores_tipados_son_valueerror():
    assert issubclass(InvalidInputError, ValueError)
    assert issubclass(IntervalDomainError, ValueError)
    with pytest.raises(InvalidInputError):
        MNE.parse("no-es-un-numero")
    with pytest.raises(InvalidInputError):
        MNE(1, err=-1)
    with pytest.raises(IntervalDomainError):
        MNE._from_bounds(Fraction(2), Fraction(1))
    with pytest.raises(IntervalDomainError):
        MNE(-1).sqrt()
    # Y el código viejo que atrapa ValueError sigue funcionando.
    with pytest.raises(ValueError):
        MNE.parse("no-es-un-numero")


def test_parse_fraccion_malformada_usa_error_tipado():
    with pytest.raises(InvalidInputError, match="fracción no válido"):
        MNE.parse("1/")
    # Un denominador cero es un error aritmético, no un error de sintaxis.
    with pytest.raises(ZeroDivisionError):
        MNE.parse("1/0")


def test_exact_sum_es_el_nombre_honesto():
    assert exact_sum is kahan_sum
    assert exact_sum([0.1] * 10).exact == 1


# ---------- #10 casos límite ----------------------------------------------

def test_numeradores_gigantes_exactos():
    big = Fraction(10**100 + 1, 10**100)
    assert (MNE(big) * MNE(big)).exact == big * big
    assert MNE(Fraction(10**60, 1)).sqrt().exact == 10**30
    assert MNE.parse("0." + "123456789" * 25).exact is not None


def test_sin_intervalo_vacio_ni_infinito():
    with pytest.raises(IntervalDomainError):
        MNE._from_bounds(Fraction(2), Fraction(1))
    with pytest.raises(ValueError):
        MNE(float("inf"))
    with pytest.raises(ValueError):
        MNE(float("nan"))


def test_sin_mutacion_y_sin_dict():
    a = MNE(1, Fraction(1, 10))
    b = a + MNE(2)
    assert a.bounds() == (Fraction(9, 10), Fraction(11, 10))
    assert b.bounds() == (Fraction(29, 10), Fraction(31, 10))
    with pytest.raises(AttributeError):
        a.nuevo_atributo = 1  # __slots__: no hay __dict__


def test_hilos_no_corrompen_resultados():
    a = MNE(Fraction(1, 3))
    b = MNE(Fraction(1, 7))
    expected = (a * b).exact
    csr = ExactCSR.from_dense([[1, 2], [3, 4]])
    errors = []

    def work():
        try:
            for _ in range(200):
                assert (a * b).exact == expected
                assert csr.matvec([1, 1]) == [Fraction(3), Fraction(7)]
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=work) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []


# ---------- #10 sqrt con digits=0 (regresión de cobertura) ---------------

def test_sqrt_con_cero_digitos_sigue_encerrando_la_raiz():
    # Documentado en docs/COVERAGE.md como cubierto; ausente en GitHub
    # desde 2026-12-03. Este test verifica el borde digits=0: la cota
    # inferior es floor(sqrt(2))=1 y la superior ceil(sqrt(2))=2,
    # y el enclosure sigue siendo correcto aunque el ancho sea máximo.
    result = MNE(2).sqrt(digits=0)
    lo, hi = result.bounds()
    assert lo == 1
    assert hi == 2
    assert lo * lo <= 2 <= hi * hi
