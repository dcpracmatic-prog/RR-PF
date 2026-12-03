# RR-PF

Números racionales exactos e intervalos racionales que los contienen, con un
oráculo de pruebas basado en `Fraction` y un modelo Lean 4 de la aritmética de
intervalos.

[![Versión en PyPI](https://img.shields.io/pypi/v/rr-pf.svg)](https://pypi.org/project/rr-pf/)
[![CI](https://github.com/dcpracmatic-prog/RR-PF/actions/workflows/ci.yml/badge.svg)](https://github.com/dcpracmatic-prog/RR-PF/actions/workflows/ci.yml)
[![Licencia: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

## Instalación

```bash
pip install rr-pf             # desde PyPI
pip install .                 # desde una copia del repositorio
pip install ".[test]"         # desde el repositorio, con pytest
```

Las versiones se publican en PyPI mediante Trusted Publishing (OIDC) desde
`.github/workflows/ci.yml`, sin almacenar un token de API. El tag debe tener
exactamente el formato `vX.Y.Z` y coincidir con las versiones declaradas en
`pyproject.toml`, `rr_pf.__version__` y la primera entrada de `CHANGELOG.md`.
CI rechaza tags o versiones inconsistentes antes de construir los artefactos.
Consulta [`docs/PRE_RELEASE.md`](docs/PRE_RELEASE.md) para la configuración
única de PyPI y GitHub.

El proyecto se publicó anteriormente como `mne`; se renombró porque ese nombre
ya estaba ocupado en PyPI. La clase principal conserva el nombre `MNE` por
estabilidad de la API.

## Uso

```python
from fractions import Fraction
from rr_pf import MNE

MNE.parse("0.[3]") * 3          # 1
MNE.parse("0.1[6]")             # 1/6
MNE.parse("0.[142857]")         # 1/7
MNE.parse("-0.25")              # -1/4
MNE(Fraction(4, 9)).sqrt()       # 2/3
MNE.from_float(0.1)             # valor binario exacto del float
MNE(1).exp()                    # e, encerrado con precisión 10**-50
MNE(2).log()                    # ln(2), encerrado con precisión 10**-50
```

`MNE(0.1)` representa el decimal `1/10`, según la regla documentada.
`MNE.from_float(0.1)` representa el valor binario exacto
`3602879701896397/36028797018963968`.

La división entre intervalos cuando el divisor contiene el cero produce
`ZeroDivisionError`. `log` requiere un intervalo estrictamente positivo.
`exp` y `log` producen, para un punto, un encerramiento de ancho
`10**-digits` (50 dígitos por defecto); para un intervalo, el ancho es el
rango real de la función más `10**-digits`.

No hay funciones trigonométricas (`sin`, `cos`, `tan`). Consulta
[`docs/COVERAGE.md`](docs/COVERAGE.md) para conocer el alcance y las razones;
`mpmath.iv` es una alternativa para ese caso.

## Oráculo exacto para CSR

`rr_pf.oracle` proporciona un producto matriz-vector dispersa exacto:
`ExactCSR` y `csr_matvec_exact`. Está pensado como referencia lenta para las
pruebas de otros proyectos. Rechaza entradas `float` deliberadamente, para
que una ambigüedad entre valores binarios y decimales no pase inadvertida.

## Modelo Lean

La parte formal está en [`lean/`](lean/). Define números acotados
`(val, bound)` y operaciones de intervalos sobre los reales (`ℝ`). Entre los
resultados demostrados se encuentran:

- `add_valid`, `mul_valid`, `sub_valid`, `div_valid`: las cotas se conservan.
- `RInterval.toBN_add` y `RInterval.toBN_sub`: correspondencia exacta para
  suma y resta al transformar los intervalos al modelo.
- `RInterval.mul_hull_sound` y `RInterval.div_hull_sound`: los resultados de
  Python quedan contenidos en el encerramiento de Lean.
- `RRPF.Sqrt.pySqrt_enclosure`: la raíz calculada por Python encierra
  `√x` para cada `x` del intervalo.
- `RRPF.Literals.periodic_closed`: forma cerrada de un decimal periódico.
- `RRPF.Literals.den_dyadic_pow_two`: los denominadores producidos por
  `from_float` son potencias de dos.

`lean/RRPF/Cases.lean` se genera mediante `tools/export_cases.py` y comprueba
89 salidas de Python frente a la especificación Lean. CI falla si el archivo
generado y el archivo versionado no coinciden.

Las pruebas formales no usan `sorry`. Los teoremas auditados dependen de
`propext`, `Classical.choice` y `Quot.sound`.

[`docs/CORRESPONDENCE.md`](docs/CORRESPONDENCE.md) detalla qué afirmaciones
están demostradas en Lean, cuáles se prueban solo en Python y cuáles están
fuera del alcance. También aclara si la relación es igualdad o contención.
**Los teoremas prueban el modelo Lean, no el código Python.** La conexión
entre ambos lados se verifica mediante pruebas Python y casos generados.

## Auditoría y certificados

`rr_pf.audit` ofrece una referencia independiente basada en `Fraction`,
certificados verificables por terceros, generadores de casos con semilla y un
modo de doble ejecución y comparación. Es una capa opcional: importar
`rr_pf` no activa la auditoría.

```python
from rr_pf.audit import audit_mode, certificate_for_mne, run_audit
from fractions import Fraction
from rr_pf import MNE

run_audit(seed=20261129, n=100)["failed"]  # [] significa que todo pasó

with audit_mode():
    MNE(1, Fraction(1, 10)) + MNE(2)

cert = certificate_for_mne("mul", MNE(3), MNE(Fraction(1, 7)))
cert.to_json()  # un tercero puede verificarlo usando solo Fraction
```

Desde la terminal:

```bash
rr-pf audit --seed 20261129
rr-pf verify ops.jsonl
```

El primer comando ejecuta la auditoría y devuelve un informe JSON; termina con
código distinto de cero si encuentra fallos. El segundo reproduce un registro
JSONL de operaciones y certificados.

## Pruebas

```bash
pip install ".[test]"
pytest -q
```

La suite cubre la aritmética, el oráculo CSR, el generador de casos Lean, las
pruebas aleatorizadas de correspondencia, propiedades con Hypothesis,
validación adversaria de CSR, certificados, CLI y auditoría.

Las pruebas de distribución validan el SBOM CycloneDX 1.6 contra el esquema
versionado en `tests/schemas/` y comprueban el workflow de publicación.

El oráculo incluye una prueba con un mutante que elimina términos pequeños.
En ciertos tamaños, una comparación `float` contra `float` no detecta ese
error; el oráculo exacto sí lo hace.

## Compilación Lean

```bash
cd lean
lake exe cache get
lake build
```

La compilación debe terminar con `Build completed successfully`.

Toolchain: `leanprover/lean4:v4.14.0`, Mathlib `v4.14.0`.

## Cuándo NO usar RR-PF

- **Bucles numéricos de alto rendimiento.** Las fracciones exactas son lentas:
  sumar 100 000 términos tarda alrededor de 280 ms frente a cerca de 1 ms
  usando `float` en la medición documentada. Ejecuta
  `python bench.py --json bench.json` para medir en tu entorno.
- **Álgebra lineal densa de gran tamaño.** `ExactCSR` es un oráculo lento para
  pruebas, no un solver.
- **Trigonometría.** No implementa `sin`, `cos` ni `tan`; usa `mpmath.iv`.
- **Intervalos vacíos o no acotados.** No están representados.
- **Aplicaciones cuyo producto es una aproximación.** RR-PF intercambia tiempo
  y memoria por exactitud; no conviene pagar ese coste cuando no se necesita.

## Integración continua y publicación

`.github/workflows/ci.yml` ejecuta `pytest` sobre Python y `lake build` sobre
Lean, audita los axiomas de los teoremas clave y verifica que los casos Lean
generados estén actualizados.

- El job `distribution` se ejecuta en cada PR y push después de las pruebas
  Python y Lean. Construye el wheel y el sdist una sola vez, instala ambos
  artefactos en entornos aislados y ejecuta la suite contra el paquete
  instalado.
- El SBOM CycloneDX 1.6 se genera fuera de `dist/` y se conserva como
  artefacto separado; `dist/` contiene únicamente wheel y sdist.
- Para un tag `vX.Y.Z` que coincida exactamente con la versión del paquete,
  `publish` descarga los artefactos ya probados y verifica sus SHA-256 antes
  de publicarlos en PyPI mediante OIDC y el entorno GitHub `release`.
- La acción de publicación genera attestations de PyPI Publish para los
  archivos cargados. El job SLSA es distinto: utiliza los mismos hashes
  verificados y carga su provenance como asset del GitHub Release; no adjunta
  por sí solo una attestation SLSA individual a cada archivo de PyPI.

Para publicar: actualiza `version` en `pyproject.toml` y `__version__` en
`src/rr_pf/__init__.py`, integra los cambios en `main` y crea el tag del
commit final con el formato exacto `vX.Y.Z`. El validador del repositorio
rechaza cualquier discrepancia.

## Licencia

RR-PF se distribuye bajo Apache License 2.0. Consulta [`LICENSE`](LICENSE)
para conocer sus términos y el titular de los derechos.
