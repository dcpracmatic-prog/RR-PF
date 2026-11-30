"""Tests for rr_pf.audit and for the 3.1.2 CSR validation fix.

The regression at the heart of 3.1.2: in 3.1.1 ``ExactCSR`` built its
indices with ``int(value)``, which silently truncated ``0.9`` to ``0``,
``1.9`` to ``1`` and ``2.9`` to ``2`` and accepted ``"0"`` and ``True``.
A matrix built from ``indices=[0.9]`` then multiplied the wrong column
with no error. Every case in ``test_validacion_rechaza_indices_no_enteros``
was accepted by 3.1.1 and must be rejected now.
"""
from dataclasses import replace
from fractions import Fraction

import pytest

from rr_pf import CSRValidationError, ExactCSR, MNE
from rr_pf.audit import (
    Certificate,
    append_log,
    audit_mode,
    certificate_for_matvec,
    certificate_for_mne,
    dense_matvec,
    generate_csr_cases,
    generate_interval_cases,
    replay_log,
    run_audit,
    verify_certificate,
)
from rr_pf import InvalidInputError, __version__


# ---------- 3.1.2 regression: strict integer indices ---------------------

@pytest.mark.parametrize("bad", [0.9, 1.5, "0", True, Fraction(3, 2)])
def test_validacion_rechaza_indices_no_enteros(bad):
    with pytest.raises(CSRValidationError):
        ExactCSR((1, 2), [0, 1], [bad], [1])


@pytest.mark.parametrize("bad", [1.9, "1", True, Fraction(3, 2)])
def test_validacion_rechaza_indptr_no_entero(bad):
    with pytest.raises(CSRValidationError):
        ExactCSR((2, 2), [0, bad, 2], [0, 1], [1, 1])


@pytest.mark.parametrize("shape", [(2.9, 2), ("2", 2), (True, 2), (-1, 2), (2, -1)])
def test_validacion_rechaza_shape_no_entero_o_negativo(shape):
    with pytest.raises(CSRValidationError):
        ExactCSR(shape, [0, 1, 2], [0, 1], [1, 1])


@pytest.mark.parametrize("shape", [(2,), (2, 2, 2), ()])
def test_validacion_rechaza_shape_de_longitud_distinta_de_2(shape):
    with pytest.raises(CSRValidationError):
        ExactCSR(shape, [0, 1, 2], [0, 1], [1, 1])


def test_error_csr_sigue_siendo_valueerror():
    # Compatibilidad: el código que atrapa ValueError no se rompe.
    assert issubclass(CSRValidationError, ValueError)
    with pytest.raises(ValueError):
        ExactCSR((1, 2), [0, 1], [0.9], [1])


def test_numpy_int64_si_bool_no():
    np = pytest.importorskip("numpy")
    A = ExactCSR((1, 2), [np.int64(0), np.int64(1)], [np.int64(1)], [5])
    assert A.matvec([10, 20]) == [Fraction(100)]
    with pytest.raises(CSRValidationError):
        ExactCSR((1, 2), [0, 1], [np.bool_(True)], [1])


def test_duplicados_se_suman_y_desorden_no_importa():
    # Decisión documentada en ExactCSR, no accidente: los duplicados
    # se suman (equivalente denso) y el orden dentro de la fila no
    # cambia el resultado. Lo que se rechaza es cambiar de columna
    # por truncamiento, no la forma no canónica.
    A = ExactCSR((1, 2), [0, 2], [0, 0], [1, 2])
    assert A.matvec([10, 0]) == [Fraction(30)]
    B = ExactCSR((1, 2), [0, 2], [1, 0], [7, 3])
    assert B.matvec([10, 20]) == [Fraction(170)]
    assert dense_matvec([[3, 0]], [10, 0]) == [Fraction(30)]


# ---------- generadores con semilla --------------------------------------

def test_generadores_reproducibles_con_semilla():
    a = generate_csr_cases(7, n=20)
    b = generate_csr_cases(7, n=20)
    assert a == b
    assert generate_csr_cases(8, n=20) != a
    c = generate_interval_cases(7, n=20)
    d = generate_interval_cases(7, n=20)
    assert c == d and c["seed"] == 7 and c["n"] == 20
    assert generate_interval_cases(8, n=20) != c


def test_referencia_densa_coincide_con_csr_en_casos_con_semilla():
    pkg = generate_csr_cases(20261129, n=50)
    for case in pkg["cases"]:
        csr = ExactCSR(case["shape"], case["indptr"], case["indices"], case["data"])
        rows = [[Fraction(0)] * csr.shape[1] for _ in range(csr.shape[0])]
        for i in range(csr.shape[0]):
            for k in range(csr.indptr[i], csr.indptr[i + 1]):
                rows[i][csr.indices[k]] += csr.data[k]
        assert csr.matvec(case["x"]) == dense_matvec(rows, case["x"])


# ---------- modo audit ---------------------------------------------------

def test_audit_mode_no_cambia_resultados_y_se_restaura():
    from rr_pf import core as _core

    assert _core._AUDIT_MODE is False
    with audit_mode():
        assert _core._AUDIT_MODE is True
        assert (MNE(1, Fraction(1, 10)) + MNE(2)).bounds() == (Fraction(29, 10), Fraction(31, 10))
        assert ExactCSR.from_dense([[1, 2]]).matvec([3, 4]) == [Fraction(11)]
    assert _core._AUDIT_MODE is False


def test_audit_mode_detecta_una_referencia_manipulada(monkeypatch):
    """Prueba del cableado: si la referencia discrepa, el modo audit
    debe levantar AssertionError en la operación."""
    import rr_pf.audit as audit

    real = audit._reference_interval_op

    def rota(op, a, b):
        lo, hi = real(op, a, b)
        return lo, hi + 1

    monkeypatch.setattr(audit, "_reference_interval_op", rota)
    with audit_mode():
        with pytest.raises(AssertionError):
            MNE(1) + MNE(2)


def test_audit_mode_detecta_matvec_manipulado(monkeypatch):
    import rr_pf.audit as audit

    def rota(csr, xs, y):
        raise AssertionError("referencia densa manipulada")

    monkeypatch.setattr(audit, "_check_matvec_dense", rota)
    with audit_mode():
        with pytest.raises(AssertionError):
            ExactCSR.from_dense([[1, 2]]).matvec([3, 4])


# ---------- certificados -------------------------------------------------

def test_certificados_verifican_y_el_manipulado_no():
    a = MNE(1, Fraction(1, 10))
    b = MNE(2, Fraction(1, 5))
    for op in ("add", "sub", "mul", "div"):
        cert = certificate_for_mne(op, a, b)
        assert verify_certificate(cert) is True
        assert verify_certificate(replace(cert, output="[0, 0]")) is False
    cert = certificate_for_mne("sqrt", MNE(Fraction(2)))
    assert verify_certificate(cert) is True
    assert verify_certificate(replace(cert, output="[0, 0]")) is False
    csr = ExactCSR.from_dense([[1, "1/3"], [0, 2]])
    mcert = certificate_for_matvec(csr, [3, 3])
    assert verify_certificate(mcert) is True
    assert verify_certificate(replace(mcert, output="y=[0, 0]")) is False
    assert verify_certificate(Certificate("add", ("x", "y"), "z", "r")) is False


def test_certificado_serializa_a_json_y_vuelve():
    cert = certificate_for_mne("mul", MNE(3), MNE(Fraction(1, 7)))
    again = Certificate.from_json(cert.to_json())
    assert again == cert and verify_certificate(again) is True


def test_log_jsonl_y_replay(tmp_path):
    path = tmp_path / "ops.jsonl"
    append_log(path, certificate_for_mne("add", MNE(1), MNE(2)))
    append_log(path, certificate_for_matvec(
        ExactCSR.from_dense([[2]]), [3]))
    assert replay_log(path) == {"checked": 2, "ok": 2, "bad": []}
    with open(path, "a", encoding="utf-8") as fh:
        fh.write('{"op": "add", "inputs": ["[0, 0]", "[0, 0]"], '
                 '"output": "[9, 9]", "rule": "falso", "version": "3.1.2"}\n')
    assert replay_log(path) == {"checked": 3, "ok": 2, "bad": [3]}


# ---------- suite de auditoría -------------------------------------------

def test_run_audit_pasa_y_es_reproducible():
    report = run_audit(seed=20261129, n=30)
    assert report["failed"] == []
    assert report["passed"] == report["cases_checked"] > 0
    assert report["seed"] == 20261129 and report["version"] == "3.1.2"
    assert run_audit(seed=20261129, n=30) == report



def test_verify_matvec_certificate_rejects_huge_dimensions_without_dense_allocation(monkeypatch):
    import rr_pf.audit as audit

    cert = Certificate(
        op="matvec",
        inputs=(
            "shape=[1, 1000000000]",
            "indptr=[0, 0]",
            "indices=[]",
            "data=[]",
            "x=[]",
        ),
        output="y=[]",
        rule=audit._RULES["matvec"],
        version=__version__,
    )

    def forbidden_dense_allocation(_csr):
        pytest.fail("verify_certificate must not reconstruct a dense matrix")

    monkeypatch.setattr(audit, "_dense_from_csr", forbidden_dense_allocation)
    assert verify_certificate(cert) is False


def test_verify_matvec_certificate_uses_sparse_path_for_valid_input(monkeypatch):
    import rr_pf.audit as audit

    csr = ExactCSR((1, 2), [0, 1], [1], [3])
    cert = certificate_for_matvec(csr, [0, 4])

    def forbidden_dense_allocation(_csr):
        pytest.fail("verify_certificate must remain sparse")

    monkeypatch.setattr(audit, "_dense_from_csr", forbidden_dense_allocation)
    assert verify_certificate(cert) is True


@pytest.mark.parametrize("bad_n", [0, -1, True, 1.5])
def test_generators_and_run_audit_reject_empty_or_noninteger_case_counts(bad_n):
    with pytest.raises(InvalidInputError):
        generate_interval_cases(7, n=bad_n)
    with pytest.raises(InvalidInputError):
        generate_csr_cases(7, n=bad_n)
    with pytest.raises(InvalidInputError):
        run_audit(seed=7, n=bad_n)


def test_csr_generator_rejects_negative_dimension_limits():
    with pytest.raises(InvalidInputError):
        generate_csr_cases(7, n=1, max_rows=-1)
    with pytest.raises(InvalidInputError):
        generate_csr_cases(7, n=1, max_cols=-1)
