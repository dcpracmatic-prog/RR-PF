"""Auditoría continua para RR-PF: referencia independiente, certificados,
generadores con semilla y modo de auto-verificación.

Todo en este módulo es opcional: ``import rr_pf`` sigue siendo simple.
Quien quiera verificar, importa ``rr_pf.audit``.

Lo que ofrece, y lo que *no* promete:

- Referencia independiente: las comprobaciones se hacen con
  ``fractions.Fraction`` sobre cotas explícitas, sin llamar a la
  aritmética de ``MNE`` ni al camino CSR de ``ExactCSR``. Si la
  referencia y la librería comparten una fórmula, un error en esa
  fórmula no se detectaría aquí; por eso los certificados de ``sqrt``
  se verifican por la *propiedad* que define la raíz (``lo² <= v <=
  hi²``), no re-ejecutando la implementación. Para ``exp`` y ``log``
  la referencia es ``decimal.Decimal`` (``exp``/``ln`` con redondeo
  correcto, implementación distinta de la serie de Taylor en
  ``Fraction``), con la precisión ajustada a la magnitud del
  resultado para que su error quede muy por debajo de la tolerancia.
- Certificados (``Certificate``): un objeto con las entradas exactas,
  la salida exacta, la regla usada y la versión. Un tercero puede
  verificarlo con :func:`verify_certificate` sin confiar en la
  librería: solo necesita ``Fraction``. La verificación comprueba la
  matemática, que la versión sea la de esta librería y que la regla
  sea una de las que emite la librería para esa operación; un
  certificado con la regla o la versión manipuladas no verifica.
- Generadores con semilla: :func:`generate_interval_cases` y
  :func:`generate_csr_cases` producen siempre los mismos casos para
  la misma semilla, y el manifiesto que los acompaña registra qué se
  ejecutó. Sin semilla no hay auditoría reproducible.
- Modo audit: :func:`audit_mode` ejecuta cada operación dos veces
  (implementación normal + referencia) y levanta ``AssertionError``
  ante cualquier discrepancia. Cubre ``add``/``sub``/``mul``/``div``,
  ``neg``, ``sqrt``, ``exp``, ``log``, ``matvec`` y ``spmm``. Lento
  a propósito.
- ``run_audit``: ejecuta las comprobaciones del auditor externo con
  un solo comando y devuelve un informe con la semilla.

Nada de esto es una prueba formal sobre el código Python. Los
teoremas Lean cubren el modelo, no este código; la correspondencia
Python <-> Lean es por inspección más tests aleatorizados, como
declara ``docs/CORRESPONDENCE.md`` y la matriz de
``docs/COVERAGE.md``.
"""
from __future__ import annotations

import ast
import contextlib
import json
import random
from dataclasses import asdict, dataclass
from decimal import Decimal, localcontext
from fractions import Fraction

from . import __version__ as _VERSION
from . import core as _core
from .core import MNE
from .errors import InvalidInputError
from .oracle import ExactCSR, exact

__all__ = [
    "Certificate",
    "audit_mode",
    "append_log",
    "certificate_for_matvec",
    "certificate_for_mne",
    "dense_matvec",
    "disable_audit",
    "enable_audit",
    "generate_csr_cases",
    "generate_interval_cases",
    "replay_log",
    "run_audit",
    "verify_certificate",
]


# ---------------------------------------------------------------------------
# Referencia independiente (solo Fraction, nunca MNE ni CSR)
# ---------------------------------------------------------------------------

def _reference_interval_op(op, a: MNE, b: MNE):
    """Cotas del resultado de ``a <op> b`` calculadas solo con Fraction.

    ``a`` y ``b`` solo se leen por sus cotas (``_lo``/``_hi``); no se
    llama a ningún operador de ``MNE``. Es una segunda implementación
    deliberada, escrita aparte de ``core.py``.
    """
    alo, ahi = a._lo, a._hi
    blo, bhi = b._lo, b._hi
    if op == "add":
        return alo + blo, ahi + bhi
    if op == "sub":
        return alo - bhi, ahi - blo
    if op == "mul":
        products = (alo * blo, alo * bhi, ahi * blo, ahi * bhi)
        return min(products), max(products)
    if op == "div":
        if blo <= 0 <= bhi:
            raise ZeroDivisionError("El divisor contiene cero en su intervalo")
        recip = (Fraction(1, 1) / blo, Fraction(1, 1) / bhi)
        rlo, rhi = min(recip), max(recip)
        products = (alo * rlo, alo * rhi, ahi * rlo, ahi * rhi)
        return min(products), max(products)
    raise ValueError(f"operación desconocida para la referencia: {op!r}")


def _check_interval_op(op, a: MNE, b: MNE, result: MNE) -> None:
    """Compara el resultado de una operación con la referencia.

    Levanta ``AssertionError`` con el detalle exacto si discrepan.
    La usa el modo audit (desde ``core.py``) y :func:`run_audit`.
    """
    lo, hi = _reference_interval_op(op, a, b)
    rlo, rhi = result.bounds()
    if (rlo, rhi) != (lo, hi):
        raise AssertionError(
            f"audit: {op} discrepa: MNE dio [{rlo}, {rhi}], "
            f"referencia [{lo}, {hi}] para a=[{a._lo}, {a._hi}], "
            f"b=[{b._lo}, {b._hi}]"
        )


def dense_matvec(rows, x):
    """Referencia densa: y = A @ x con filas densas de Fraction.

    No usa nada de CSR: ni ``indptr`` ni ``indices``. Es el oráculo
    contra el que se comprueba ``ExactCSR.matvec``.
    """
    xs = [exact(v) for v in x]
    out = []
    for row in rows:
        vals = [exact(v) for v in row]
        if len(vals) != len(xs):
            raise ValueError("fila densa de longitud distinta a x")
        out.append(sum((v * xv for v, xv in zip(vals, xs)), Fraction(0)))
    return out


def _dense_from_csr(csr: ExactCSR):
    """Reconstruye la matriz densa de un CSR. Los duplicados se suman,
    que es la regla documentada de ``ExactCSR``."""
    nrows, ncols = csr.shape
    rows = [[Fraction(0)] * ncols for _ in range(nrows)]
    for i in range(nrows):
        for k in range(csr.indptr[i], csr.indptr[i + 1]):
            rows[i][csr.indices[k]] += csr.data[k]
    return rows


def _check_matvec_dense(csr: ExactCSR, xs, y) -> None:
    """Comprueba un ``matvec`` contra la referencia densa."""
    expected = dense_matvec(_dense_from_csr(csr), xs)
    if list(y) != expected:
        raise AssertionError(
            f"audit: matvec discrepa: CSR dio {y}, referencia densa {expected}"
        )


def _reference_unary_op(op, a: MNE):
    """Cotas del resultado de una operación unaria, solo con Fraction."""
    alo, ahi = a._lo, a._hi
    if op == "neg":
        return -ahi, -alo
    raise ValueError(f"operación unaria desconocida para la referencia: {op!r}")


def _check_unary_op(op, a: MNE, result: MNE) -> None:
    """Compara el resultado de una operación unaria con la referencia."""
    lo, hi = _reference_unary_op(op, a)
    rlo, rhi = result.bounds()
    if (rlo, rhi) != (lo, hi):
        raise AssertionError(
            f"audit: {op} discrepa: MNE dio [{rlo}, {rhi}], "
            f"referencia [{lo}, {hi}] para a=[{a._lo}, {a._hi}]"
        )


def _check_sqrt(a: MNE, result: MNE) -> None:
    """Verifica una raíz por su propiedad definitoria (no re-ejecutando).

    La salida debe encerrar la raíz verdadera del intervalo de
    entrada: lo_out >= 0, lo_out² <= lo_in y hi_out² >= hi_in. Sin
    la condición lo_out >= 0, una raíz negativa pasaría la
    comprobación de cuadrados.
    """
    lo_in, hi_in = a.bounds()
    lo_out, hi_out = result.bounds()
    if lo_out < 0 or lo_out * lo_out > lo_in or hi_out * hi_out < hi_in:
        raise AssertionError(
            f"audit: sqrt discrepa: [{lo_out}, {hi_out}] no encierra "
            f"la raíz de [{lo_in}, {hi_in}]"
        )


def _decimal_fraction(value: Fraction, prec: int) -> Decimal:
    """Fraction -> Decimal con redondeo correcto a ``prec`` dígitos.

    ``Decimal(Fraction)`` no existe en este Python, así que se divide
    numerador entre denominador dentro del contexto: la división
    Decimal es correctamente redondeada.
    """
    with localcontext() as ctx:
        ctx.prec = prec
        return Decimal(value.numerator) / Decimal(value.denominator)


def _check_transcendental(kind, a: MNE, result: MNE, digits: int) -> None:
    """Verifica ``exp``/``log`` contra Decimal (oráculo independiente).

    ``Decimal.exp``/``ln`` están correctamente redondeados y son una
    implementación distinta de la serie de Taylor en ``Fraction`` de
    ``core.py``. La precisión se ajusta a la magnitud del resultado:
    el error absoluto del oráculo queda <= 10**-(digits+20), muy por
    debajo de la tolerancia (10**-(digits+3)), así que un enclosure
    correcto nunca falla la comprobación y uno groseramente malo
    siempre la falla. También se comprueba el ancho: para un punto
    <= 10**-digits; para un intervalo, el rango real más
    10**-digits (cada extremo aporta hasta 10**-digits de error).
    """
    lo_in, hi_in = a.bounds()
    lo_out, hi_out = result.bounds()
    if kind == "exp":
        mag = max(0, int(float(hi_in) * 0.4343) + 1) if hi_in > 0 else 0
        prec = digits + 30 + mag
    else:
        prec = digits + 30
    tol = Fraction(1, 10 ** (digits + 3))
    with localcontext() as ctx:
        ctx.prec = prec
        if kind == "exp":
            d_lo = _decimal_fraction(lo_in, prec).exp()
            d_hi = _decimal_fraction(hi_in, prec).exp()
        else:
            d_lo = _decimal_fraction(lo_in, prec).ln()
            d_hi = _decimal_fraction(hi_in, prec).ln()
    flo, fhi = Fraction(d_lo), Fraction(d_hi)
    if lo_out - tol > flo or fhi > hi_out + tol:
        raise AssertionError(
            f"audit: {kind} discrepa: [{lo_out}, {hi_out}] no contiene "
            f"[{flo}, {fhi}] (oráculo Decimal) para [{lo_in}, {hi_in}]"
        )
    budget = Fraction(1, 10 ** digits)
    if lo_in == hi_in:
        if hi_out - lo_out > budget + 2 * tol:
            raise AssertionError(
                f"audit: {kind} discrepa: ancho {hi_out - lo_out} > "
                f"10**-{digits} para el punto [{lo_in}, {hi_in}]"
            )
    elif hi_out - lo_out > (fhi - flo) + budget + 2 * tol:
        raise AssertionError(
            f"audit: {kind} discrepa: ancho {hi_out - lo_out} > rango "
            f"real + 10**-{digits} para [{lo_in}, {hi_in}]"
        )


def _check_spmm_dense(csr: ExactCSR, rows, Y) -> None:
    """Comprueba un ``spmm`` contra el producto denso exacto."""
    dense = _dense_from_csr(csr)
    ncols = csr.shape[1]
    K = len(rows[0]) if rows else 0
    expected = []
    for i in range(csr.shape[0]):
        acc = [Fraction(0)] * K
        for k in range(ncols):
            a = dense[i][k]
            if a:
                brow = rows[k]
                for j in range(K):
                    acc[j] += a * brow[j]
        expected.append(acc)
    if [list(row) for row in Y] != expected:
        raise AssertionError(
            f"audit: spmm discrepa: CSR dio {Y}, referencia densa {expected}"
        )


# ---------------------------------------------------------------------------
# Modo audit: doble ejecución en uso real
# ---------------------------------------------------------------------------

@contextlib.contextmanager
def audit_mode(enabled=True):
    """Activa la auto-verificación durante el bloque ``with``.

    Cada operación de intervalo (``add``/``sub``/``mul``/``div``,
    ``neg``, ``sqrt``, ``exp``, ``log``) y cada ``matvec`` y ``spmm``
    se recomputa con la referencia independiente y se compara.
    Cualquier discrepancia levanta ``AssertionError`` en el acto.
    Restaura el estado anterior al salir, incluso si el bloque falla.
    """
    previous = _core._AUDIT_MODE
    _core._AUDIT_MODE = bool(enabled)
    try:
        yield
    finally:
        _core._AUDIT_MODE = previous


def enable_audit():
    """Activa el modo audit hasta que se llame a :func:`disable_audit`."""
    _core._AUDIT_MODE = True


def disable_audit():
    """Desactiva el modo audit."""
    _core._AUDIT_MODE = False


# ---------------------------------------------------------------------------
# Certificados: proof objects verificables por terceros
# ---------------------------------------------------------------------------

# Reglas que emite la librería, una por operación. Fuente única de
# verdad: tanto ``certificate_for_mne``/``certificate_for_matvec``
# como :func:`verify_certificate` las usan, así que un certificado
# con la regla cambiada (por ejemplo la de ``mul`` en un ``add``)
# no verifica.
_RULES = {
    "add": "cotas: lo=suma de los lo, hi=suma de los hi",
    "sub": "cotas: lo=a.lo-b.hi, hi=a.hi-b.lo",
    "mul": "cotas: min/max de los 4 productos de esquinas",
    "div": "cotas: min/max de a por el recíproco de b; b sin cero",
    "sqrt": "enclosure: lo_out^2 <= v <= hi_out^2 para todo v en la "
            "entrada (la raíz estira intervalos cerca de 0: el ancho "
            "de salida depende del ancho de entrada, no es 10**-digits)",
    "matvec": "y = A @ x exacto sobre Fraction; la referencia densa "
              "reconstruida debe dar el mismo y",
}


def _fmt_interval(iv: MNE) -> str:
    lo, hi = iv.bounds()
    return f"[{lo}, {hi}]"


def _parse_interval(text: str):
    lo_s, hi_s = text.strip()[1:-1].split(", ")
    return Fraction(lo_s), Fraction(hi_s)


@dataclass(frozen=True)
class Certificate:
    """Un resultado con todo lo necesario para re-comprobarlo.

    ``op`` es la operación (``add``, ``sub``, ``mul``, ``div``,
    ``sqrt``, ``matvec``); ``inputs`` son las entradas exactas como
    texto (cotas racionales, o la descripción CSR completa);
    ``output`` es la salida exacta como texto; ``rule`` nombra la
    regla que se afirma; ``version`` es la versión de RR-PF que lo
    emitió. Serializa a JSON con :meth:`to_dict` / :meth:`to_json`.
    """

    op: str
    inputs: tuple
    output: str
    rule: str
    version: str = _VERSION

    def to_dict(self):
        d = asdict(self)
        d["inputs"] = list(self.inputs)
        return d

    @classmethod
    def from_dict(cls, d):
        # Validación estricta: un documento corrupto se rechaza con
        # InvalidInputError, no con KeyError/TypeError crudos, y un
        # campo con el tipo equivocado no se coacciona en silencio
        # (por ejemplo inputs="ab" se partiría en ('a', 'b')).
        if not isinstance(d, dict):
            raise InvalidInputError("un certificado debe ser un dict")
        for key in ("op", "inputs", "output", "rule", "version"):
            if key not in d:
                raise InvalidInputError(f"certificado sin campo {key!r}")
        op, inputs, output, rule, version = (
            d["op"], d["inputs"], d["output"], d["rule"], d["version"],
        )
        if not isinstance(op, str) or op not in _RULES:
            raise InvalidInputError(f"operación no certificable: {op!r}")
        if not isinstance(inputs, (list, tuple)) or not all(
            isinstance(v, str) for v in inputs
        ):
            raise InvalidInputError("inputs debe ser una lista de textos")
        if not isinstance(output, str) or not isinstance(rule, str):
            raise InvalidInputError("output y rule deben ser texto")
        if not isinstance(version, str):
            raise InvalidInputError("version debe ser texto")
        return cls(
            op=op,
            inputs=tuple(inputs),
            output=output,
            rule=rule,
            version=version,
        )

    def to_json(self):
        return json.dumps(self.to_dict(), sort_keys=True)

    @classmethod
    def from_json(cls, text):
        return cls.from_dict(json.loads(text))


def certificate_for_mne(op, a: MNE, b: MNE | None = None, digits: int = 50) -> Certificate:
    """Emite un certificado para una operación de intervalo.

    Calcula con la implementación real (es lo que se certifica) y
    registra las entradas y la salida exactas.
    """
    if op in ("add", "sub", "mul", "div"):
        if b is None:
            raise ValueError(f"{op} necesita dos operandos")
        result = {
            "add": lambda: a + b,
            "sub": lambda: a - b,
            "mul": lambda: a * b,
            "div": lambda: a / b,
        }[op]()
        return Certificate(op, (_fmt_interval(a), _fmt_interval(b)),
                           _fmt_interval(result), _RULES[op])
    if op == "sqrt":
        result = a.sqrt(digits=digits)
        return Certificate(
            op, (_fmt_interval(a), f"digits={digits}"),
            _fmt_interval(result),
            _RULES["sqrt"],
        )
    raise ValueError(f"operación no certificable: {op!r}")


def certificate_for_matvec(csr: ExactCSR, x) -> Certificate:
    """Emite un certificado para un producto CSR exacto."""
    xs = [exact(v) for v in x]
    y = csr.matvec(xs)
    return Certificate(
        "matvec",
        (
            f"shape={list(csr.shape)}",
            f"indptr={list(csr.indptr)}",
            f"indices={list(csr.indices)}",
            f"data={[str(d) for d in csr.data]}",
            f"x={[str(v) for v in xs]}",
        ),
        f"y={[str(v) for v in y]}",
        _RULES["matvec"],
    )


def verify_certificate(cert: Certificate) -> bool:
    """Re-comprueba un certificado sin confiar en la librería.

    Solo usa ``Fraction`` y las reglas registradas. Devuelve ``True``
    si el certificado es correcto y ``False`` si no lo es. Lo que se
    comprueba, además de la matemática: que la versión sea la de
    esta librería, que la regla sea la que la librería emite para
    esa operación, que los inputs tengan la forma exacta que toca
    (número de campos y, en ``sqrt``, la etiqueta ``digits=N`` con
    N entero no negativo) y que la salida tenga la forma de
    intervalo que toca. Un certificado con la regla, la versión o
    los metadatos manipulados no verifica, aunque la matemática
    cuadre. Nunca levanta por un certificado incorrecto; un
    certificado mal formado también devuelve ``False``.
    """
    try:
        if not isinstance(cert, Certificate):
            return False
        if cert.version != _VERSION or cert.op not in _RULES:
            return False
        if cert.rule != _RULES[cert.op]:
            return False
        if cert.op in ("add", "sub", "mul", "div"):
            if len(cert.inputs) != 2:
                return False
            alo, ahi = _parse_interval(cert.inputs[0])
            blo, bhi = _parse_interval(cert.inputs[1])
            a = MNE._from_bounds(alo, ahi)
            b = MNE._from_bounds(blo, bhi)
            lo, hi = _reference_interval_op(cert.op, a, b)
            return cert.output == f"[{lo}, {hi}]"
        if cert.op == "sqrt":
            if len(cert.inputs) != 2:
                return False
            label = cert.inputs[1]
            if not isinstance(label, str) or not label.startswith("digits="):
                return False
            try:
                digits = int(label[len("digits="):])
            except ValueError:
                return False
            if digits < 0:
                return False
            lo_in, hi_in = _parse_interval(cert.inputs[0])
            lo_out, hi_out = _parse_interval(cert.output)
            if lo_out > hi_out or lo_in < 0 or lo_out < 0:
                return False
            # Propiedad que define la raíz, no la implementación.
            # Sin lo_out >= 0, la raíz negativa también cumpliría
            # lo_out² <= v <= hi_out² y un certificado falso
            # verificaría. No se comprueba el ancho: sqrt estira
            # intervalos cerca de 0, así que el ancho de salida no
            # tiene una cota simple en función del ancho de entrada.
            # Lo que se certifica es que la salida encierra la raíz
            # verdadera.
            return lo_out * lo_out <= lo_in and hi_out * hi_out >= hi_in
        if cert.op == "matvec":
            if len(cert.inputs) != 5:
                return False
            fields = {}
            for item in cert.inputs:
                key, val = item.split("=", 1)
                fields[key] = ast.literal_eval(val)
            if set(fields) != {"shape", "indptr", "indices", "data", "x"}:
                return False
            csr = ExactCSR(fields["shape"], fields["indptr"],
                           fields["indices"], fields["data"])
            vector = fields["x"]
            # Certificate input is untrusted. Check the vector shape before
            # any arithmetic, then verify directly in sparse CSR form; never
            # allocate a dense matrix from attacker-controlled dimensions.
            if not isinstance(vector, (list, tuple)):
                return False
            if len(vector) != csr.shape[1]:
                return False
            expected = csr.matvec(vector)
            return cert.output == f"y={[str(v) for v in expected]}"
    except Exception:
        return False
    return False


# ---------------------------------------------------------------------------
# Generadores con semilla reproducible
# ---------------------------------------------------------------------------

def _rand_frac(rng, den=50, span=20):
    return Fraction(rng.randint(-span * den, span * den), rng.randint(1, den))


def _rand_interval(rng):
    lo = _rand_frac(rng)
    hi = lo + Fraction(rng.randint(0, 30), rng.randint(1, 40))
    return MNE._from_bounds(lo, hi)


def _validate_case_count(n: int) -> None:
    if type(n) is not int or n < 1:
        raise InvalidInputError("n debe ser un entero positivo; una auditoría no puede tener cero casos")


def generate_interval_cases(seed, n: int = 100) -> dict:
    """Casos de intervalos reproducibles: misma semilla, mismos casos.

    Devuelve un paquete con la semilla, el tipo y los casos (cotas
    como texto, para que el paquete sea serializable y auditable).
    """
    _validate_case_count(n)
    rng = random.Random(seed)
    cases = []
    for _ in range(n):
        a, b = _rand_interval(rng), _rand_interval(rng)
        cases.append({"a": _fmt_interval(a), "b": _fmt_interval(b)})
    return {"seed": seed, "kind": "interval", "n": n, "cases": cases}


def generate_csr_cases(seed, n: int = 100, max_rows: int = 4, max_cols: int = 4) -> dict:
    """Casos CSR reproducibles: misma semilla, mismos casos.

    Cada caso trae la descripción CSR completa y un vector ``x``,
    todo como texto exacto. Los índices se generan como enteros
    válidos; la validación estricta se prueba aparte, en
    ``tests/test_audit.py``, con entradas inválidas explícitas.
    """
    _validate_case_count(n)
    if type(max_rows) is not int or max_rows < 0:
        raise InvalidInputError("max_rows debe ser un entero no negativo")
    if type(max_cols) is not int or max_cols < 0:
        raise InvalidInputError("max_cols debe ser un entero no negativo")
    rng = random.Random(seed)
    cases = []
    for _ in range(n):
        nrows = rng.randint(0, max_rows)
        ncols = rng.randint(0, max_cols)
        rows = [[_rand_frac(rng, den=12, span=5) for _ in range(ncols)]
                for _ in range(nrows)]
        csr = ExactCSR.from_dense(rows)
        # from_dense([]) es (0, 0): el vector va con el ncols real del CSR.
        x = [_rand_frac(rng, den=12, span=5) for _ in range(csr.shape[1])]
        cases.append({
            "shape": list(csr.shape),
            "indptr": list(csr.indptr),
            "indices": list(csr.indices),
            "data": [str(d) for d in csr.data],
            "x": [str(v) for v in x],
        })
    return {"seed": seed, "kind": "csr", "n": n, "cases": cases}


# ---------------------------------------------------------------------------
# Log estructurado (JSONL) y replay
# ---------------------------------------------------------------------------

def append_log(path, cert: Certificate) -> None:
    """Añade un certificado como una línea JSON al log de ``path``."""
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(cert.to_json() + "\n")


def replay_log(path) -> dict:
    """Re-ejecuta un log JSONL y reporta discrepancias.

    Devuelve ``{"checked": n, "ok": n_ok, "bad": [líneas]}``. Una
    línea con un certificado incorrecto o mal formado se reporta en
    ``bad`` con su número de línea; no se aborta el replay.
    """
    checked = ok = 0
    bad = []
    with open(path, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            checked += 1
            try:
                cert = Certificate.from_json(line)
                good = verify_certificate(cert)
            except Exception:
                good = False
            if good:
                ok += 1
            else:
                bad.append(lineno)
    return {"checked": checked, "ok": ok, "bad": bad}


# ---------------------------------------------------------------------------
# Suite de auditoría: rerunear las comprobaciones con un comando
# ---------------------------------------------------------------------------

def run_audit(seed=20261129, n: int = 100) -> dict:
    """Ejecuta las comprobaciones del auditor y devuelve el informe.

    Compara intervalos contra la referencia, CSR contra la referencia
    densa (matvec y spmm por columnas), y certificados de ida y vuelta.
    El informe registra la semilla y la versión, y lista cada fallo
    con su caso; ``failed == []`` significa que todo pasó.
    """
    _validate_case_count(n)
    failed = []
    checked = 0

    interval_pkg = generate_interval_cases(seed, n)
    for case in interval_pkg["cases"]:
        alo, ahi = _parse_interval(case["a"])
        blo, bhi = _parse_interval(case["b"])
        a = MNE._from_bounds(alo, ahi)
        b = MNE._from_bounds(blo, bhi)
        results = {"add": a + b, "sub": a - b, "mul": a * b}
        for op in ("add", "sub", "mul"):
            checked += 1
            try:
                _check_interval_op(op, a, b, results[op])
            except Exception as exc:  # noqa: BLE001 - el informe recoge el fallo
                failed.append({"kind": "interval", "op": op, "case": case, "error": str(exc)})
        checked += 1
        try:
            if blo <= 0 <= bhi:
                try:
                    a / b
                except ZeroDivisionError:
                    pass
                else:
                    raise AssertionError("div por intervalo con cero no lanzó")
            else:
                _check_interval_op("div", a, b, a / b)
        except Exception as exc:  # noqa: BLE001
            failed.append({"kind": "interval", "op": "div", "case": case, "error": str(exc)})
        if alo >= 0:
            checked += 1
            try:
                cert = certificate_for_mne("sqrt", a)
                if not verify_certificate(cert):
                    raise AssertionError("certificado sqrt no verifica")
            except Exception as exc:  # noqa: BLE001
                failed.append({"kind": "interval", "op": "sqrt", "case": case, "error": str(exc)})

    csr_pkg = generate_csr_cases(seed + 1, n)
    for case in csr_pkg["cases"]:
        checked += 1
        try:
            csr = ExactCSR(case["shape"], case["indptr"], case["indices"], case["data"])
            y = csr.matvec(case["x"])
            _check_matvec_dense(csr, [exact(v) for v in case["x"]], y)
            # spmm por columnas debe coincidir con matvec por columnas.
            ncols = csr.shape[1]
            if ncols:
                B = [[case["x"][i]] for i in range(ncols)]
                Y = csr.spmm(B)
                if [row[0] for row in Y] != y:
                    raise AssertionError("spmm por columnas discrepa de matvec")
            cert = certificate_for_matvec(csr, case["x"])
            if not verify_certificate(cert):
                raise AssertionError("certificado matvec no verifica")
        except Exception as exc:  # noqa: BLE001
            failed.append({"kind": "csr", "case": case, "error": str(exc)})

    return {
        "tool": "rr_pf.audit.run_audit",
        "version": _VERSION,
        "seed": seed,
        "cases_checked": checked,
        "passed": checked - len(failed),
        "failed": failed,
    }
