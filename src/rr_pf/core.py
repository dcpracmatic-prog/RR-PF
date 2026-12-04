"""RR-PF core: exact rational numbers and rational intervals that enclose them.

Every value is a ``fractions.Fraction``. There is no hidden rounding: the
sum of exact rationals is exact, so Kahan summation is unnecessary here.
The class is still named ``MNE`` for API stability with earlier versions.

Notes on behaviour (kept from v3):
- ``MNE(x)`` interprets str/Decimal/float by their decimal representation:
  ``MNE(0.1)`` is 1/10. ``MNE.from_float(0.1)`` is the exact binary value.
- ``sqrt`` is exact for rationals whose numerator and denominator are both
  perfect squares; otherwise it returns a rational enclosure with
  ``10**-digits`` width.
- ``a / b`` raises ZeroDivisionError when the divisor's interval contains 0.

The mathematical correspondence between these intervals and the Lean model
in ``lean/RRPF`` is documented in ``docs/CORRESPONDENCE.md``.
"""
from __future__ import annotations

from fractions import Fraction
from decimal import Decimal
from math import isqrt
import re

from .errors import IntervalDomainError, InvalidInputError

# Audit mode (see rr_pf.audit). Off by default: enabling it makes every
# interval operation recompute its result through an independent
# Fraction-only reference in rr_pf.audit and raise AssertionError on
# any disagreement. Slow on purpose; meant for CI of consumers, not
# for hot loops. The flag lives here so both core and oracle can read
# it without an import cycle; rr_pf.audit owns turning it on/off.
_AUDIT_MODE = False


def _audit_check(op, a, b, result):
    """If audit mode is on, verify one operation against the reference.

    The reference lives in ``rr_pf.audit`` and works on Fraction bounds
    only, never on ``MNE`` arithmetic, so it cannot share a bug with
    the operation it checks. The import is lazy and runs only when
    the mode is on.
    """
    if not _AUDIT_MODE:
        return
    from .audit import _check_interval_op

    _check_interval_op(op, a, b, result)


def _audit_check_unary(op, a, result):
    """If audit mode is on, verify one unary operation (``neg``)."""
    if not _AUDIT_MODE:
        return
    from .audit import _check_unary_op

    _check_unary_op(op, a, result)


def _audit_check_sqrt(a, result):
    """If audit mode is on, verify a sqrt by its defining property."""
    if not _AUDIT_MODE:
        return
    from .audit import _check_sqrt

    _check_sqrt(a, result)


def _audit_check_transcendental(kind, a, result, digits):
    """If audit mode is on, verify ``exp``/``log`` against Decimal."""
    if not _AUDIT_MODE:
        return
    from .audit import _check_transcendental

    _check_transcendental(kind, a, result, digits)


def as_fraction(value) -> Fraction:
    if isinstance(value, Fraction):
        return value
    if isinstance(value, int):
        return Fraction(value)
    return Fraction(str(value))


def _is_square(n: int):
    if n < 0:
        return None
    r = isqrt(n)
    return r if r * r == n else None


class MNE:
    """Valor racional exacto o intervalo racional que lo acota."""

    __slots__ = ("_lo", "_hi")

    def __init__(self, value, err=0) -> None:
        if isinstance(value, MNE):
            radius = as_fraction(err)
            if radius < 0:
                raise InvalidInputError("err debe ser no negativo")
            self._lo = value._lo - radius
            self._hi = value._hi + radius
            return
        center = as_fraction(value)
        radius = as_fraction(err)
        if radius < 0:
            raise InvalidInputError("err debe ser no negativo")
        self._lo = center - radius
        self._hi = center + radius

    @classmethod
    def from_float(cls, x: float) -> "MNE":
        """El valor binario real del float, exacto como Fraction.

        Distinto de MNE(0.1), que es el decimal 1/10 por la regla
        documentada de as_fraction. Aqui no se esconde nada:
        from_float(0.1) = 3602879701896397/36028797018963968.
        """
        obj = object.__new__(cls)
        f = Fraction(x)
        obj._lo = f
        obj._hi = f
        return obj

    @classmethod
    def _from_bounds(cls, lo: Fraction, hi: Fraction) -> "MNE":
        if lo > hi:
            raise IntervalDomainError("intervalo inválido")
        obj = object.__new__(cls)
        obj._lo = lo
        obj._hi = hi
        return obj

    @classmethod
    def parse(cls, text) -> "MNE":
        """Acepta enteros, decimales, fracciones, periodicos [ ], ( )
        y ... ; tambien ".5"."""
        t = str(text).strip()
        if "/" in t:
            try:
                return cls(Fraction(t))
            except ValueError as exc:
                raise InvalidInputError(
                    f"Formato de fracción no válido: {text!r}"
                ) from exc
        if "(" in t and ")" in t:
            t = t.replace("(", "[").replace(")", "]")
        if t.endswith("..."):
            base = t[:-3]
            if "." not in base:
                raise InvalidInputError(f"No se puede inferir periodo de {text!r}")
            entero, dec = base.split(".", 1)
            if len(dec) < 2 or dec[-1] != dec[-2]:
                raise InvalidInputError(f"No se puede inferir periodo de {text!r}")
            digito = dec[-1]
            i = len(dec)
            while i > 0 and dec[i - 1] == digito:
                i -= 1
            no_per = dec[: i + 1] if i < len(dec) else dec
            if set(dec) == {digito}:
                no_per = ""
            t = f"{entero}.{no_per}[{digito}]" if no_per else f"{entero}.[{digito}]"

        match = re.fullmatch(r"([+-]?)(\d*)(?:\.(\d*))?(?:\[(\d+)\])?", t)
        if not match:
            raise InvalidInputError(f"Formato no válido: {text!r}")
        sign_text, whole, finite, repeat = match.groups()
        if whole == "" and finite == "" and repeat is None:
            raise InvalidInputError(f"Formato no válido: {text!r}")
        sign = -1 if sign_text == "-" else 1
        whole = whole or "0"
        finite = finite or ""
        if repeat is None:
            digits = whole + finite
            denominator = 10 ** len(finite)
            return cls(sign * Fraction(int(digits), denominator))
        if "." not in t:
            raise InvalidInputError("Un período debe seguir al punto decimal")
        prefix = int(whole + finite)
        full = int(whole + finite + repeat)
        denominator = 10 ** len(finite) * (10 ** len(repeat) - 1)
        return cls(sign * Fraction(full - prefix, denominator))

    @property
    def exact(self) -> Fraction | None:
        return self._lo if self._lo == self._hi else None

    @property
    def center(self) -> Fraction:
        return (self._lo + self._hi) / 2

    @property
    def radius(self) -> Fraction:
        return (self._hi - self._lo) / 2

    def bounds(self) -> tuple[Fraction, Fraction]:
        return self._lo, self._hi

    # -- serialización estable (formato versionado, v1) ----------------
    # El formato es JSON con las cotas como texto exacto. La versión
    # viaja dentro del documento: `from_dict` rechaza versiones que
    # no conoce en vez de adivinar. Si el formato cambia, se sube
    # la versión y `from_dict` sigue leyendo la v1.
    def to_dict(self) -> dict:
        return {
            "format": "rr_pf.MNE",
            "version": 1,
            "lo": str(self._lo),
            "hi": str(self._hi),
        }

    @classmethod
    def from_dict(cls, d) -> "MNE":
        if not isinstance(d, dict) or d.get("format") != "rr_pf.MNE":
            raise InvalidInputError("no es un documento rr_pf.MNE")
        version = d.get("version")
        if type(version) is not int or version != 1:
            raise InvalidInputError(
                f"versión de formato no soportada: {version!r} (solo 1)"
            )
        # Las cotas son texto exacto, como las escribe to_dict. Un
        # float (0.1) se leería como su valor binario y un bool como
        # 1: eso es otro documento, no este formato.
        lo_s, hi_s = d.get("lo"), d.get("hi")
        if not isinstance(lo_s, str) or not isinstance(hi_s, str):
            raise InvalidInputError("cotas deben ser texto exacto")
        try:
            lo, hi = Fraction(lo_s), Fraction(hi_s)
        except Exception:
            raise InvalidInputError("cotas no legibles como racionales") from None
        return cls._from_bounds(lo, hi)

    def to_json(self) -> str:
        import json

        return json.dumps(self.to_dict(), sort_keys=True)

    @classmethod
    def from_json(cls, text) -> "MNE":
        import json

        try:
            d = json.loads(text)
        except Exception:
            raise InvalidInputError("JSON no válido para MNE") from None
        return cls.from_dict(d)

    def contains(self, value) -> bool:
        # Real containment. For a scalar (or an exact value) this is the
        # endpoint check lo <= v <= hi. For an interval argument, checking
        # only its center is wrong: an interval can be centered inside
        # while sticking out on either side. The whole interval must lie
        # inside: lo <= value._lo and value._hi <= hi.
        if isinstance(value, MNE):
            return self._lo <= value._lo and value._hi <= self._hi
        return self._lo <= as_fraction(value) <= self._hi

    def __add__(self, other) -> "MNE":
        other = other if isinstance(other, MNE) else MNE(other)
        result = self._from_bounds(self._lo + other._lo, self._hi + other._hi)
        _audit_check("add", self, other, result)
        return result

    __radd__ = __add__

    def __neg__(self) -> "MNE":
        result = self._from_bounds(-self._hi, -self._lo)
        _audit_check_unary("neg", self, result)
        return result

    def __sub__(self, other) -> "MNE":
        other = other if isinstance(other, MNE) else MNE(other)
        result = self + (-other)
        _audit_check("sub", self, other, result)
        return result

    def __rsub__(self, other) -> "MNE":
        return MNE(other) - self

    def __mul__(self, other) -> "MNE":
        other = other if isinstance(other, MNE) else MNE(other)
        products = (self._lo * other._lo, self._lo * other._hi,
                    self._hi * other._lo, self._hi * other._hi)
        result = self._from_bounds(min(products), max(products))
        _audit_check("mul", self, other, result)
        return result

    __rmul__ = __mul__

    def __truediv__(self, other) -> "MNE":
        other = other if isinstance(other, MNE) else MNE(other)
        if other._lo <= 0 <= other._hi:
            raise ZeroDivisionError("El divisor contiene cero en su intervalo")
        reciprocals = (1 / other._lo, 1 / other._hi)
        reciprocal = self._from_bounds(min(reciprocals), max(reciprocals))
        result = self * reciprocal
        _audit_check("div", self, other, result)
        return result

    def __rtruediv__(self, other) -> "MNE":
        # Reflected division: `1 / MNE(2)`, `Fraction(1, 3) / MNE(2)`.
        # Without this, only MNE-on-the-left divided; anything on the
        # left raised TypeError even though __radd__/__rmul__/__rsub__
        # already exist. Delegates to __truediv__, so a divisor whose
        # interval contains zero still raises ZeroDivisionError.
        return MNE(other) / self

    @staticmethod
    def _sqrt_bounds(value, digits):
        if value < 0:
            raise IntervalDomainError("raíz de número negativo")
        scale = 10 ** digits
        k = isqrt((value.numerator * scale * scale) // value.denominator)
        lower = Fraction(k, scale)
        if lower * lower == value:
            return lower, lower
        return lower, Fraction(k + 1, scale)

    def sqrt(self, digits: int = 50) -> "MNE":
        if not isinstance(digits, int) or digits < 0:
            raise InvalidInputError("digits debe ser un entero no negativo")
        if self._lo < 0:
            raise IntervalDomainError("El intervalo incluye valores negativos")
        # CORRECCION 1: exactitud por cuadrados perfectos, antes
        # de acotar por digitos. Asi sqrt(4/9) = 2/3 exacto.
        if self.exact is not None:
            num_r = _is_square(self.exact.numerator)
            den_r = _is_square(self.exact.denominator)
            if num_r is not None and den_r is not None:
                result = MNE(Fraction(num_r, den_r))
                _audit_check_sqrt(self, result)
                return result
        lower, _ = self._sqrt_bounds(self._lo, digits)
        _, upper = self._sqrt_bounds(self._hi, digits)
        result = self._from_bounds(lower, upper)
        _audit_check_sqrt(self, result)
        return result

    @staticmethod
    def _exp_bounds(value: Fraction, digits: int):
        """Cotas rigurosas de exp(value) con ancho <= 10**-digits / 2.

        Reducción de rango: exp(value) = exp(r)**(2**m) con
        |r| <= 1/2. La serie de Taylor de exp(r) se suma hasta que el
        resto (acotado por 2 veces el siguiente término, porque los
        cocientes son <= 1/4) cabe en el presupuesto de error, que
        descuenta la amplificación al elevar al cuadrado m veces y
        una cota gruesa exp(value) <= 3**ceil(value). Todo en
        Fraction: no hay redondeo en ningún paso.
        """
        if value == 0:
            return Fraction(1), Fraction(1)
        if abs(value) > 1000:
            raise InvalidInputError(
                "exp: |x| > 1000 no admite enclosure exacta razonable")
        scale = 10 ** digits
        m = 0
        r = value
        while abs(r) > Fraction(1, 2):
            r /= 2
            m += 1
        ceil_q = -(-value.numerator // value.denominator)
        bound = Fraction(3) ** ceil_q if ceil_q > 0 else Fraction(1)
        # Presupuesto: el ancho inicial es 2*eps0 y cada cuadrado lo
        # multiplica por (u+l) <= 4 (peor caso). Con eps0 como abajo,
        # el ancho final por llamada es <= 10**-digits / 2, así que
        # para un intervalo el ancho total es el rango real más
        # 10**-digits (cada extremo aporta hasta 10**-digits/2). El
        # factor 2 extra es justo ese margen; el factor 4**(m+1)
        # deja margen para la amplificación y el redondeo de la serie.
        eps0 = Fraction(1, 2 * scale * (4 ** (m + 1)) * bound)
        total = Fraction(1)
        term = Fraction(1)
        k = 0
        while 2 * abs(term * r / (k + 1)) > eps0:
            k += 1
            term = term * r / k
            total += term
        lo = total - eps0
        if lo <= 0:
            lo = Fraction(0)  # exp > 0 siempre; 0 sigue siendo cota válida
        hi = total + eps0
        for _ in range(m):
            lo, hi = lo * lo, hi * hi
        return lo, hi

    def exp(self, digits: int = 50) -> "MNE":
        """Enclosure de exp sobre el intervalo (creciente: [exp(lo), exp(hi)]).

        Para un punto el ancho es <= 10**-digits; para un intervalo
        el ancho es el rango real de exp sobre el intervalo más
        10**-digits (cada extremo aporta hasta 10**-digits/2).
        ``exp(0)`` es exactamente 1. La guarda |x| <= 1000 se
        comprueba sobre el intervalo entero antes de calcular nada:
        sin ella, exp([999, 1001]) calcularía primero el enclosure
        de 999 (minutos) y solo después rechazaría el 1001.
        """
        if not isinstance(digits, int) or digits < 0:
            raise InvalidInputError("digits debe ser un entero no negativo")
        if abs(self._lo) > 1000 or abs(self._hi) > 1000:
            raise InvalidInputError(
                "exp: |x| > 1000 no admite enclosure exacta razonable")
        lower, _ = self._exp_bounds(self._lo, digits)
        _, upper = self._exp_bounds(self._hi, digits)
        result = self._from_bounds(lower, upper)
        _audit_check_transcendental("exp", self, result, digits)
        return result

    @staticmethod
    def _atanh_bounds(y: Fraction, eps: Fraction):
        """Cotas rigurosas de atanh(y) para 0 <= y < 1, con ancho <= eps.

        Serie: atanh(y) = sum y**(2k+1)/(2k+1). Los términos decrecen
        con cociente <= y**2; el resto tras N términos es <= 2 veces
        el siguiente término (factor de seguridad sobre 1/(1-y**2)).
        El bucle para cuando 2*|siguiente| <= eps/2, así que el resto
        es <= eps/2 y el intervalo [total-eps/2, total+eps/2] tiene
        ancho eps y encierra la suma.
        """
        total = Fraction(0)
        term = y  # k=0: y**1/1
        k = 0
        while 2 * abs(term) > eps / 2:
            total += term
            k += 1
            term = y ** (2 * k + 1) / (2 * k + 1)
        return total - eps / 2, total + eps / 2

    @staticmethod
    def _log_bounds(value: Fraction, digits: int):
        """Cotas rigurosas de log(value), value > 0, ancho <= 10**-digits / 2.

        Se escribe value = m * 2**e con m en [1, 2) y se usa
        log(value) = log(m) + e*log(2), con log(m) = 2*atanh((m-1)/(m+1))
        y log(2) = 2*atanh(1/3). El presupuesto de error se reparte:
        la mitad para log(m) y la mitad para e*log(2). El ancho por
        llamada es la mitad del presupuesto (10**-digits / 2) para
        que el intervalo total quede en rango + 10**-digits.
        """
        if value == 1:
            return Fraction(0), Fraction(0)
        scale = 10 ** digits
        e = 0
        m = value
        while m >= 2:
            m /= 2
            e += 1
        while m < 1:
            m *= 2
            e -= 1
        eps_m = Fraction(1, 4 * scale)
        eps_log2 = Fraction(1, 4 * scale * (abs(e) + 1))
        y = (m - 1) / (m + 1)
        lo_a, hi_a = MNE._atanh_bounds(y, eps_m / 2)
        lo_m, hi_m = 2 * lo_a, 2 * hi_a
        lo_2a, hi_2a = MNE._atanh_bounds(Fraction(1, 3), eps_log2 / 2)
        lo_2, hi_2 = 2 * lo_2a, 2 * hi_2a
        if e >= 0:
            elo, ehi = e * lo_2, e * hi_2
        else:
            elo, ehi = e * hi_2, e * lo_2
        return lo_m + elo, hi_m + ehi

    def log(self, digits: int = 50) -> "MNE":
        """Enclosure de log sobre el intervalo (creciente).

        Dominio: el intervalo debe ser estrictamente positivo
        (``lo > 0``). Para un punto el ancho es <= 10**-digits;
        para un intervalo el ancho es el rango real de log sobre
        el intervalo más 10**-digits (cada extremo aporta hasta
        10**-digits/2). ``log(1)`` es exactamente 0.
        """
        if not isinstance(digits, int) or digits < 0:
            raise InvalidInputError("digits debe ser un entero no negativo")
        if self._lo <= 0:
            raise IntervalDomainError("log necesita un intervalo positivo (lo > 0)")
        lower, _ = self._log_bounds(self._lo, digits)
        _, upper = self._log_bounds(self._hi, digits)
        result = self._from_bounds(lower, upper)
        _audit_check_transcendental("log", self, result, digits)
        return result

    def __eq__(self, other):
        if isinstance(other, MNE):
            return self._lo == other._lo and self._hi == other._hi
        try:
            return self.exact is not None and self.exact == as_fraction(other)
        except Exception:
            return NotImplemented

    def __hash__(self) -> int:
        # Defining __eq__ without __hash__ made MNE unhashable
        # (Python sets __hash__ to None), so values could not be used
        # in sets or as dict keys. The hash must agree with __eq__:
        # an exact value hashes like the Fraction it equals, so
        # hash(MNE(1, 3)) == hash(Fraction(1, 3)) and equal values
        # stay interchangeable as keys; an interval (never equal to
        # a non-MNE) hashes from its bounds, which is what __eq__
        # compares for two intervals.
        if self.exact is not None:
            return hash(self.exact)
        return hash((self._lo, self._hi))

    def __str__(self) -> str:
        if self.exact is not None:
            return str(self.exact)
        return f"[{self._lo}, {self._hi}]"

    def __repr__(self) -> str:
        return f"MNE({self})"


def kahan_sum(values) -> "MNE":
    """Suma exacta de valores como MNE.

    The name is historical and misleading: with exact rationals there
    is no rounding to compensate for, so this function does *not*
    perform Kahan compensation. It is a plain exact sum, kept under
    this name only for API stability. New code should read it as
    ``exact_sum``: the result is exact, not compensated.
    Acepta MNE, Fraction, Decimal, int, float y str."""
    total = MNE(0)
    for v in values:
        total = total + (v if isinstance(v, MNE) else MNE(v))
    return total


# Honest name for the same exact sum. `kahan_sum` stays as an alias
# for API stability; new code should use `exact_sum`.
exact_sum = kahan_sum
