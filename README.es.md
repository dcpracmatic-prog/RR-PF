# RR-PF

Números racionales exactos e intervalos racionales que los acotan, con un
oráculo basado en `Fraction` y un modelo en Lean 4 de la aritmética de
intervalos.

Antes se publicaba como `mne`; se renombró porque ese nombre está ocupado en
PyPI. La clase principal sigue llamándose `MNE` por compatibilidad de API.

Versión en inglés: [README.md](README.md).

## Instalación

```bash
pip install .            # desde un clon
pip install ".[test]"    # con pytest
```

## Uso

```python
from fractions import Fraction
from rr_pf import MNE

MNE.parse("0.[3]") * 3          # 1
MNE.parse("0.1[6]")             # 1/6
MNE.parse("0.[142857]")         # 1/7
MNE.parse("-0.25")              # -1/4
MNE(Fraction(4, 9)).sqrt()      # 2/3
MNE.from_float(0.1)             # valor binario exacto del float
MNE(1).exp()                    # e, con enclosure de 10**-50
MNE(2).log()                    # ln 2, con enclosure de 10**-50
```

`MNE(0.1)` es el decimal `1/10`, por regla documentada.
`MNE.from_float(0.1)` es el binario real: `3602879701896397/36028797018963968`.

Dividir entre un intervalo que contiene al 0 lanza `ZeroDivisionError`.
`log` necesita un intervalo estrictamente positivo. No hay funciones
trigonométricas: ver [`docs/COVERAGE.md`](docs/COVERAGE.md) para el porqué
y `mpmath.iv` como alternativa.

## Auditoría

`rr_pf.audit` es el lado de auditoría continua: referencia independiente
en `Fraction`, certificados verificables por terceros, generadores con
semilla y modo de auto-verificación. Desde la terminal, sin escribir código:

```bash
rr-pf audit --seed 20261129        # informe JSON, sale 1 si algo falla
rr-pf verify ops.jsonl             # re-ejecuta un log JSONL de certificados
```

[`docs/COVERAGE.md`](docs/COVERAGE.md) dice, por cada función pública, si
está testeada, probada en Lean, solo inspeccionada o cubierta por la
auditoría externa — incluyendo lo que *no* está cubierto. Los teoremas
Lean cubren el modelo, no el código Python.

## Pruebas

```bash
pip install ".[test]"
pytest -q
```

La suite cubre la aritmética básica, el oráculo, el generador de casos de
Lean y una comprobación aleatoria (semilla fija) de correspondencia entre
el código Python y las fórmulas de Lean, además de tests property-based con
Hypothesis, fuzzing de validación CSR, certificados, CLI y auditoría.
Las pruebas de distribución validan el SBOM CycloneDX 1.6 contra el esquema
oficial incluido en `tests/schemas/` y comprueban el workflow de release.

La suite del oráculo incluye un mutante que descarta términos pequeños. La
comparación float contra float no lo detecta para algunos tamaños; el oráculo
exacto sí.

## Oráculo

`rr_pf.oracle` ofrece un producto matriz-vector disperso exacto (`ExactCSR`,
`csr_matvec_exact`) para usarlo como referencia lenta en las pruebas de otros
proyectos. Rechaza entradas `float` a propósito, para que una ambigüedad
binario/decimal no pase en silencio.

## Modelo en Lean

El formalismo está en [`lean/`](lean/). Define números acotados
`(val, bound)` y operaciones de intervalos sobre `ℝ`, y prueba:

- `add_valid`, `mul_valid`, `sub_valid`, `div_valid`: las cotas son correctas;
- `add_exact`, `mul_exact`, `div_exact`, `add_mono_bound`;
- `RInterval.toBN_add`, `toBN_sub`: la suma y la resta de estilo Python
  corresponden exactamente;
- `RInterval.mul_hull_sound`, `div_hull_sound`: los resultados de multiplicar
  y dividir de estilo Python caen dentro de la envolvente de Lean;
- `RRPF.Sqrt.pySqrt_enclosure`: el `sqrt` de Python sobre un intervalo envuelve
  a `√x` para cada `x` del intervalo; `RRPF.Literals.periodic_closed`: la forma
  cerrada de un decimal periódico; `RRPF.Literals.den_dyadic_pow_two`: los
  denominadores de `from_float` son potencias de dos.

`lean/RRPF/Cases.lean` lo genera `tools/export_cases.py` y comprueba 89
resultados de Python contra la especificación en Lean. El CI falla si el
archivo versionado difiere de la salida del generador.

Sin `sorry`. Cada teorema depende solo de `propext`, `Classical.choice` y
`Quot.sound`.

[`docs/CORRESPONDENCE.md`](docs/CORRESPONDENCE.md) indica, para cada
afirmación, si está probada en Lean, solo probada en Python o fuera de
alcance, y en qué dirección se cumple (igualdad o contención).

## Build de Lean

```bash
cd lean
lake exe cache get   # descarga la caché de Mathlib
lake build           # debe terminar con "Build completed successfully"
```

Toolchain: `leanprover/lean4:v4.14.0`, Mathlib `v4.14.0`.

## Integración continua

`.github/workflows/ci.yml` ejecuta `pytest` en Python y `lake build` en Lean,
verifica la lista de axiomas de los teoremas clave y comprueba que los casos
de Lean generados están al día. El job `distribution` corre en cada PR y push:
construye una vez wheel y sdist, instala cada artefacto en un entorno aislado
y ejecuta las pruebas sobre el paquete instalado. Sube esos mismos archivos
como artefacto de workflow.

Antes de construir, CI comprueba que la versión de `pyproject.toml`,
`rr_pf.__version__` y la primera entrada de `CHANGELOG.md` coincidan. En un
push de tag exige el nombre exacto `vX.Y.Z` correspondiente a esa versión;
por ejemplo, `v3.1.2`. Un tag como `v3.1.2-rc1` o `v3.1.20` falla antes de
publicar.

El SBOM CycloneDX 1.6 se genera fuera de `dist/` y se sube por separado; PyPI
solo recibe wheel y sdist. `publish` descarga el artefacto ya probado y verifica
que sus SHA-256 coincidan con los calculados en `distribution` antes de
publicarlo mediante OIDC. El job SLSA posterior sube la procedencia a GitHub
Release; no la adjunta como atestación SLSA a cada archivo de PyPI. La atestación
PyPI Publish que genera la acción de publicación es distinta.

La configuración manual pendiente de PyPI y GitHub está en
[`docs/PRE_RELEASE.md`](docs/PRE_RELEASE.md).

## Licencia

Ver [LICENSE](LICENSE).
