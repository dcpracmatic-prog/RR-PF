"""Tests de los arreglos de la validación adversaria (2026-11-29).

Cada test cita el hallazgo que cubre: los dos bugs reales (certificado
sqrt con raíz negativa, audit_mode incompleto), los dos leves de
serialización, la afirmación del sdist y los detalles 7-14.
"""
import io
import subprocess
import sys
import tarfile
import time
from dataclasses import replace
from decimal import Decimal, getcontext
from fractions import Fraction
from pathlib import Path

import pytest

from rr_pf import CSRValidationError, ExactCSR, MNE, __version__
from rr_pf import audit
from rr_pf.audit import (
    Certificate,
    audit_mode,
    certificate_for_mne,
    verify_certificate,
)
from rr_pf.errors import InvalidInputError
from rr_pf.oracle import exact

REPO = Path(__file__).resolve().parent.parent
SQRT_RULE = audit._RULES["sqrt"]


def _cert_sqrt(inp, out, rule=SQRT_RULE, version=__version__):
    return Certificate("sqrt", (inp, "digits=50"), out, rule, version)


# ---------- Bug 1: verify_certificate aceptaba raíces negativas ---------

@pytest.mark.parametrize("inp,out", [
    ("[4, 4]", "[-2, -2]"),
    ("[1, 1]", "[-1, -1]"),
    ("[4, 9]", "[-2, 3]"),
    ("[4, 9]", "[-1, 3]"),
    ("[9, 16]", "[-3, 4]"),
])
def test_certificado_sqrt_con_raiz_negativa_no_verifica(inp, out):
    assert verify_certificate(_cert_sqrt(inp, out)) is False


def test_certificado_sqrt_bueno_si_verifica():
    assert verify_certificate(certificate_for_mne("sqrt", MNE(4))) is True


# ---------- Detalle 8: verify_certificate ignoraba regla y versión ------

def test_certificado_con_regla_de_otra_operacion_no_verifica():
    good = certificate_for_mne("add", MNE(1), MNE(2))
    assert verify_certificate(replace(good, rule=audit._RULES["mul"])) is False


def test_certificado_con_version_falsa_no_verifica():
    good = certificate_for_mne("add", MNE(1), MNE(2))
    assert verify_certificate(replace(good, version="999")) is False


@pytest.mark.parametrize("label", ["foo=50", "digits=-1", "digits=x", "50"])
def test_certificado_sqrt_con_etiqueta_digits_mala_no_verifica(label):
    bad = Certificate("sqrt", ("[4, 4]", label), "[2, 2]", SQRT_RULE, __version__)
    assert verify_certificate(bad) is False


def test_certificado_con_inputs_de_longitud_mala_no_verifica():
    good = certificate_for_mne("add", MNE(1), MNE(2))
    assert verify_certificate(replace(good, inputs=good.inputs + ("[0, 0]",))) is False
    assert verify_certificate(replace(good, inputs=good.inputs[:1])) is False


def test_verify_certificate_no_levanta_con_basura():
    assert verify_certificate(None) is False
    assert verify_certificate("no es un certificado") is False
    assert verify_certificate(123) is False


# ---------- Bug 2: audit_mode no cubría neg/sqrt/exp/log/spmm -----------

def test_audit_mode_caza_sqrt_rota(monkeypatch):
    monkeypatch.setattr(
        MNE, "_sqrt_bounds",
        staticmethod(lambda v, d: (Fraction(0), Fraction(0))))
    with audit_mode(), pytest.raises(AssertionError):
        MNE(2).sqrt()


def test_audit_mode_caza_exp_rota(monkeypatch):
    monkeypatch.setattr(
        MNE, "_exp_bounds",
        staticmethod(lambda v, d: (Fraction(999), Fraction(1000))))
    with audit_mode(), pytest.raises(AssertionError):
        MNE(1).exp(digits=5)


def test_audit_mode_caza_log_roto(monkeypatch):
    monkeypatch.setattr(
        MNE, "_log_bounds",
        staticmethod(lambda v, d: (Fraction(999), Fraction(1000))))
    with audit_mode(), pytest.raises(AssertionError):
        MNE(2).log(digits=5)


def test_audit_mode_caza_neg_rota(monkeypatch):
    monkeypatch.setattr(
        audit, "_reference_unary_op", lambda op, a: (Fraction(99), Fraction(100)))
    with audit_mode(), pytest.raises(AssertionError):
        -MNE(5)


def test_audit_mode_caza_spmm_roto(monkeypatch):
    csr = ExactCSR((2, 2), [0, 1, 2], [0, 1], [2, 3])
    monkeypatch.setattr(
        audit, "_dense_from_csr",
        lambda c: [[Fraction(99)] * c.shape[1] for _ in range(c.shape[0])])
    with audit_mode(), pytest.raises(AssertionError):
        csr.spmm([[1, 2], [3, 4]])


def test_audit_mode_pasan_las_operaciones_sanas():
    csr = ExactCSR((2, 2), [0, 1, 2], [0, 1], [2, 3])
    with audit_mode():
        assert (-MNE(5)).bounds() == (Fraction(-5), Fraction(-5))
        assert MNE(Fraction(4, 9)).sqrt().bounds() == (Fraction(2, 3), Fraction(2, 3))
        assert MNE(2).sqrt().bounds()[0] > 0
        assert MNE(0).exp(digits=0).bounds() == (Fraction(1), Fraction(1))
        assert MNE(1).log(digits=0).bounds() == (Fraction(0), Fraction(0))
        assert MNE(1).exp(digits=5).bounds()[0] > 0
        assert MNE(2).log(digits=5).bounds()[0] > 0
        assert csr.matvec([1, 2]) == [Fraction(2), Fraction(6)]
        assert csr.spmm([[1, 2], [3, 4]]) == [
            [Fraction(2), Fraction(4)], [Fraction(9), Fraction(12)]]


# ---------- Bug 3: ExactCSR.from_dict con KeyError/TypeError -------------

@pytest.mark.parametrize("d", [
    {"format": "rr_pf.ExactCSR", "version": 1, "indptr": [0], "indices": [], "data": []},
    {"format": "rr_pf.ExactCSR", "version": 1, "shape": [2, 2], "indptr": [0, 2, 3], "indices": [0, 1, 1]},
    {"format": "rr_pf.ExactCSR", "version": 1, "shape": [2, 2], "indptr": [0, 2, 3], "indices": [0, 1, 1], "data": [0.5, "3", "2"]},
    {"format": "rr_pf.ExactCSR", "version": 1, "shape": [2, 2], "indptr": [0, 2, 3], "indices": [0, 1, 1], "data": [True, "3", "2"]},
])
def test_csr_from_dict_corrupto_da_valueerror_no_keyerror_ni_typeerror(d):
    with pytest.raises(ValueError):
        ExactCSR.from_dict(d)


# ---------- Bug 4 y detalle 7: MNE.from_dict y versiones estrictas ------

@pytest.mark.parametrize("d", [
    {"format": "rr_pf.MNE", "version": 1, "lo": 0.1, "hi": 0.2},
    {"format": "rr_pf.MNE", "version": 1, "lo": True, "hi": 1},
    {"format": "rr_pf.MNE", "version": 1, "lo": 1, "hi": 2},
    {"format": "rr_pf.MNE", "version": 1.0, "lo": "0", "hi": "1"},
    {"format": "rr_pf.MNE", "version": True, "lo": "0", "hi": "1"},
])
def test_mne_from_dict_rechaza_cotas_no_texto_y_version_no_entera(d):
    with pytest.raises(InvalidInputError):
        MNE.from_dict(d)


@pytest.mark.parametrize("d", [
    {"format": "rr_pf.ExactCSR", "version": 1.0, "shape": [2, 2], "indptr": [0, 2, 3], "indices": [0, 1, 1], "data": ["1", "3", "2"]},
    {"format": "rr_pf.ExactCSR", "version": True, "shape": [2, 2], "indptr": [0, 2, 3], "indices": [0, 1, 1], "data": ["1", "3", "2"]},
])
def test_csr_from_dict_rechaza_version_no_entera(d):
    with pytest.raises(ValueError):
        ExactCSR.from_dict(d)


# ---------- Detalle 9: Certificate.from_dict sin validación --------------

@pytest.mark.parametrize("d", [
    {"op": "add", "inputs": ["[0, 1]", "[0, 1]"], "output": "[0, 2]", "rule": "x"},
    {"op": "add", "inputs": "ab", "output": "[0, 2]", "rule": "x", "version": "3.1.2"},
    {"op": 123, "inputs": ["[0, 1]"], "output": "[0, 2]", "rule": "x", "version": "3.1.2"},
    {"op": "exp", "inputs": ["[0, 1]"], "output": "[0, 2]", "rule": "x", "version": "3.1.2"},
    {"op": "add", "inputs": ["[0, 1]", "[0, 1]"], "output": "[0, 2]", "rule": "x", "version": 1},
    {"op": "add", "inputs": ["[0, 1]", "[0, 1]"], "output": 2, "rule": "x", "version": "3.1.2"},
])
def test_certificate_from_dict_rechaza_documentos_malos(d):
    with pytest.raises(InvalidInputError):
        Certificate.from_dict(d)


# ---------- Detalle 11: data como str o no iterable ----------------------

def test_csr_rechaza_data_como_texto():
    with pytest.raises(CSRValidationError):
        ExactCSR((1, 2), [0, 2], [0, 1], "12")


def test_csr_rechaza_data_no_iterable():
    with pytest.raises(CSRValidationError):
        ExactCSR((1, 2), [0, 2], [0, 1], 5)


def test_csr_data_float_sigue_dando_typeerror():
    # Comportamiento documentado: el float en una entrada se rechaza
    # con TypeError; lo que cambió es que el documento corrupto en
    # from_dict da ValueError.
    with pytest.raises(TypeError):
        ExactCSR((1, 1), [0, 1], [0], [0.5])


# ---------- Detalle 12: numpy.bool_ sin __index__ ------------------------

def test_exact_rechaza_numpy_bool():
    np = pytest.importorskip("numpy")
    assert not hasattr(np.bool_(True), "__index__")
    with pytest.raises(TypeError):
        exact(np.bool_(True))


# ---------- Detalle 13: ancho de intervalo exp/log -----------------------

def _dec(frac):
    getcontext().prec = 60
    return Decimal(frac.numerator) / Decimal(frac.denominator)


@pytest.mark.parametrize("lo,hi,digits", [
    (Fraction(22749, 350), Fraction(22849, 350), 10),
    (Fraction(19129, 700), Fraction(19329, 700), 1),
])
def test_ancho_intervalo_log_no_supera_rango_mas_10_a_la_menos_digits(lo, hi, digits):
    r = MNE._from_bounds(lo, hi).log(digits=digits)
    true_range = float(_dec(hi).ln() - _dec(lo).ln())
    assert float(r.bounds()[1] - r.bounds()[0]) - true_range <= 10 ** -digits


@pytest.mark.parametrize("lo,hi,digits", [
    (Fraction(22749, 350), Fraction(22849, 350), 10),
    (Fraction(19129, 700), Fraction(19329, 700), 1),
])
def test_ancho_intervalo_exp_no_supera_rango_mas_10_a_la_menos_digits(lo, hi, digits):
    r = MNE._from_bounds(lo, hi).exp(digits=digits)
    true_range = float(_dec(hi).exp() - _dec(lo).exp())
    assert float(r.bounds()[1] - r.bounds()[0]) - true_range <= 10 ** -digits


# ---------- Detalle 14: exp rechaza el intervalo entero antes de calcular -

def test_exp_intervalo_fuera_de_guarda_rechaza_rapido():
    t0 = time.time()
    with pytest.raises(InvalidInputError):
        MNE._from_bounds(Fraction(999), Fraction(1001)).exp(digits=50)
    assert time.time() - t0 < 10  # antes calculaba exp(999) primero (minutos)


# ---------- Claim 5: sdist determinista tras normalizar ------------------

def _make_tar(path, mtimes):
    # .tar.gz real (gzip con mtime de ahora, como lo escribe `build`):
    # dos tars con mtimes de miembro distintos deben diferir antes y
    # coincidir después de normalizar.
    with tarfile.open(path, "w:gz", format=tarfile.PAX_FORMAT, compresslevel=9) as t:
        for name, mtime in mtimes:
            data = b"contenido de " + name.encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = mtime
            t.addfile(info, io.BytesIO(data))


def test_normalize_sdist_hace_determinista_el_tar(tmp_path):
    a, b = tmp_path / "a.tar.gz", tmp_path / "b.tar.gz"
    _make_tar(a, [("x.txt", 1111111111.5), ("y.txt", 1222222222.25)])
    _make_tar(b, [("x.txt", 1333333333.75), ("y.txt", 1444444444.125)])
    assert a.read_bytes() != b.read_bytes()
    import os
    env = dict(os.environ, SOURCE_DATE_EPOCH="1700000000")
    for p in (a, b):
        r = subprocess.run(
            [sys.executable, str(REPO / "tools" / "normalize_sdist.py"), str(p)],
            capture_output=True, text=True, env=env)
        assert r.returncode == 0, r.stderr
    assert a.read_bytes() == b.read_bytes()
    with tarfile.open(a) as t:
        assert {m.mtime for m in t.getmembers()} == {1700000000}
        assert t.extractfile("x.txt").read() == b"contenido de x.txt"


# ---------- Mutantes supervivientes reales (corrida mutmut 2026-11-29) ----
# La re-corrida tras los arreglos (1.261 mutantes, 983 muertos, 261
# supervivientes) dejó 4 supervivientes reales. Los 4 se matan con
# estos tests: cada uno se verificó aplicando el mutante a mano y
# comprobando que el test falla con él y pasa sin él.

def test_mutante_forma_negativa_en_un_solo_eje():
    # ExactCSR.__init__ mutmut_24: `nrows < 0 or ncols < 0` -> `and`.
    # (5, -3) con datos vacíos se colaba: sin índices no hay rango de
    # columna que comprobar y ningún otro chequeo lo caza.
    with pytest.raises(CSRValidationError):
        ExactCSR((5, -3), [0, 0, 0, 0, 0, 0], [], [])


def test_mutante_indptr_decrece_entre_posiciones_1_y_2():
    # ExactCSR.__init__ mutmut_80: zip(indptr, indptr[1:]) -> indptr[2:].
    # (0, 2, 1, 3) se colaba: el chequeo de longitudes no lo caza
    # (nnz = 3 y hay 3 índices y 3 datos).
    with pytest.raises(CSRValidationError):
        ExactCSR((3, 3), [0, 2, 1, 3], [0, 1, 2], [1, 1, 1])


@pytest.mark.parametrize("kwargs", [
    {"indices": [0], "data": [1, 2]},   # solo indices corto
    {"indices": [0, 1], "data": [1]},   # solo data corto
])
def test_mutante_longitud_indices_o_data_de_un_solo_lado(kwargs):
    # ExactCSR.__init__ mutmut_87: `len(indices) != nnz or
    # len(data) != nnz` -> `and`. Con un solo lado corto no se
    # levantaba nada.
    with pytest.raises(CSRValidationError):
        ExactCSR((2, 2), [0, 1, 2], **kwargs)


@pytest.mark.parametrize("d", [
    {"format": "rr_pf.MNE", "version": 1, "lo": 0.1, "hi": "2"},
    {"format": "rr_pf.MNE", "version": 1, "lo": "1", "hi": 0.2},
])
def test_mutante_from_dict_cota_no_texto_de_un_solo_lado(d):
    # MNE.from_dict mutmut_31: `not isinstance(lo_s, str) or not
    # isinstance(hi_s, str)` -> `and`. Con una sola cota no-texto se
    # colaba: Fraction(0.1) se leía como su valor binario.
    with pytest.raises(InvalidInputError):
        MNE.from_dict(d)


def test_mutante_exp_negativo_ancho():
    # MNE._exp_bounds mutmut_39: `if ceil_q > 0` -> `or True`, así que
    # bound = 3**ceil_q también para valores negativos y eps0 se
    # multiplica por 3**|x|. Medido: el ancho de exp(-10) con
    # digits=0 pasa de 4,9e-7 a ~1,8e28 (presupuesto 1). Los tests de
    # ancho solo cubrían valores positivos: este es el primero que
    # mide el ancho de exp en negativo.
    for v, d, budget in [(-10, 0, 1), (-5, 5, Fraction(1, 10 ** 5))]:
        lo, hi = MNE(v).exp(digits=d).bounds()
        assert hi - lo <= budget, f"exp({v}) ancho {hi - lo} > {budget}"


def test_mutante_indice_columna_igual_a_ncols():
    # ExactCSR.__init__ mutmut_97: `0 <= j < ncols` -> `0 <= j <= ncols`.
    # El índice de columna igual a ncols se colaba; solo se rechazaba
    # j > ncols. Es un borde: j == ncols es el primer índice fuera de
    # rango y ningún test lo cubría (los tests de rango usaban j mayor).
    # Apareció como superviviente nuevo en la re-corrida de
    # confirmación: en la corrida anterior lo mató un caso aleatorio
    # de Hypothesis, que no es determinista.
    with pytest.raises(CSRValidationError):
        ExactCSR((2, 2), (0, 1, 1), [2], [5])
