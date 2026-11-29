# Matriz de cobertura honesta — RR-PF 3.1.2

Esta tabla dice, por cada función pública, qué está probado, qué
está solo testeado y qué no está cubierto. Es deliberadamente
conservadora: el mayor riesgo reputacional de una librería que
promete garantías formales es el overclaiming.

## Lo que significan las columnas

- **Tests**: hay tests que la ejercitan (y cuántos / con qué).
- **Teorema Lean**: hay un teorema en `lean/RRPF` sobre el modelo.
- **Correspondencia**: cómo se conecta el teorema Lean con el
  código Python. **Los teoremas Lean no cubren el código Python.**
  El código Python no se extrae de Lean. La correspondencia es por
  inspección más tests aleatorizados con semilla fija
  (`tests/test_correspondence.py`, 400 casos por propiedad, semilla
  20261123) y property-based tests (`tests/test_property.py`). Si
  cambias un lado sin cambiar el otro, solo los tests lo notan.
- **Auditoría externa**: si la auditoría externa la miró y qué
  encontró. La auditoría usó casos al azar y raíces; sus corridas
  no eran reproducibles (sin semilla registrada) — por eso 3.1.2
  añade generadores con semilla y `rr_pf.audit`.

Suite actual: **139 tests** (`pytest -q`), más Hypothesis
(7 tests property-based, casos nuevos en cada corrida) y el chequeo
de casos Lean generados.

## Intervalos (`MNE`, `src/rr_pf/core.py`)

| Función | Tests | Teorema Lean | Correspondencia | Auditoría externa |
|---|---|---|---|---|
| `__add__`, `__sub__` | sí (core, correspondencia, property) | `toBN_add`, `toBN_sub` (igualdad) | tests aleatorizados | — |
| `__mul__` | sí (core, correspondencia, property) | `mul_hull_sound` (contención Python ⊆ Lean) | tests aleatorizados | — |
| `__truediv__`, `__rtruediv__` | sí (core, correspondencia, property) | `div_hull_sound` (contención) | tests aleatorizados | — |
| `sqrt` | sí (core, property; ancho `<= 10**-digits` en puntos) | `lower_le_sqrt`, `sqrt_le_upper`, `upper_sub_lower_le`, `exactRoot_sound`, `pySqrt_enclosure` + 89 casos en `Cases.lean` | tests aleatorizados + casos generados | — |
| `exp`, `log` | sí (`test_transcendental.py`, 25 tests vs `Decimal` a 70/120 dígitos + 30 aleatorios con semilla) | **no** | — (Python solo) | — |
| `parse` | sí | `periodic_closed`, `periodic_series` (solo la forma cerrada; el regex y la inferencia de `...` son Python solo) | forma cerrada testeada; parsing no probado en Lean | — |
| `from_float` | sí | `den_dyadic_pow_two` | testeado | — |
| `contains` (escalar) | sí | `mem_iff` | tests aleatorizados | — |
| `contains` (intervalo) | sí | **no** (lectura de subconjunto; `mem_iff` es puntual) | Python solo | — |
| `__eq__`, `__hash__`, `__str__`, `__repr__` | sí | **no** | Python solo | — |
| `as_fraction` | sí | **no** (la lectura decimal de `MNE(0.1)` es convención Python, sin floats en Lean) | Python solo | — |
| `kahan_sum` / `exact_sum` | sí | **no** | Python solo. El nombre `kahan_sum` engaña: no compensa redondeo; el docstring lo dice y `exact_sum` es el nombre honesto. | — |
| `to_dict`/`from_dict`, `to_json`/`from_json` | sí (round-trip, versión desconocida, no-dict) | **no** | Python solo; formato v1, `from_dict` rechaza versiones desconocidas | — |

**No implementado.** Trigonométricas (`sin`, `cos`, `tan`):
no existen. La razón es técnica, no de pereza: necesitan un π
riguroso con cotas y reducción de rango con error acotado, y eso
es un proyecto aparte con riesgo real de enclosure incorrecto.
`exp`/`log` sí se implementaron porque son monótonas y sus series
tienen resto explícito. Alternativa documentada: `mpmath.iv`
(intervalos con `mpmath`, sin exactitud racional). Si alguien las
necesita, el camino es ese, no un `sin` aproximado dentro de
`MNE`.

**Sin intervalo vacío ni infinito.** No hay valor que los
represente: `_from_bounds(lo > hi)` levanta `IntervalDomainError`
y `MNE(float('inf'))` levanta `ValueError`. Ver
`tests/test_edges.py`.

## Oráculo CSR (`src/rr_pf/oracle.py`)

| Función | Tests | Teorema Lean | Correspondencia | Auditoría externa |
|---|---|---|---|---|
| `ExactCSR`, `matvec` | sí (core, property, fuzz 200 casos/corrida vs referencia densa) | **no** | referencia densa independiente en `rr_pf.audit` | **bug real encontrado**: la validación usaba `int()` y truncaba índices (`0.9` → `0`, `1.9` → `1`, `2.9` → `2`, `"0"` y `True` aceptados). Corregido en 3.1.2 con `operator.index` + `CSRValidationError`. Regresión en `test_oracle.py` y `test_audit.py`. |
| `spmm` | sí (incl. `ncols=0` → `[[]]`, caso que un mutante pasaba por alto) | **no** | comprobado por columnas contra `matvec` | — |
| `check_bounds`, `assert_within_bounds` | sí (incl. NaN con campos completos del `Violation`) | **no** | Python solo | — |
| `exact` | sí | **no** | Python solo; rechaza `float` y `bool` a propósito | — |

Decisión documentada (no accidente): los índices dentro de una
fila no tienen que estar ordenados y una columna puede repetirse;
los duplicados **se suman** (equivalente denso). Lo que se rechaza
es cualquier cosa que cambie de columna un valor por
reinterpretación silenciosa.

## Auditoría continua (`src/rr_pf/audit.py`, CLI)

| Pieza | Tests | Teorema Lean | Notas |
|---|---|---|---|
| Referencia independiente (`Fraction` sobre cotas) | sí (vía `run_audit` y modo audit) | **no** | No llama a la aritmética de `MNE` ni al camino CSR. Comparte fórmulas con la implementación en add/sub/mul/div: un error en la fórmula común no lo detectaría; por eso `sqrt` se verifica por propiedad (`lo² <= v <= hi²`). |
| Certificados (`Certificate`) | sí (round-trip, manipulado → `False`, JSONL + replay) | **no** | Verificables por terceros con solo `Fraction`. `exp`/`log` aún no tienen certificado. |
| Modo `audit_mode` | sí (incl. referencia manipulada → `AssertionError`) | **no** | Doble ejecución; lento a propósito. |
| Generadores con semilla | sí (misma semilla → mismos casos) | **no** | `generate_interval_cases`, `generate_csr_cases`; el manifiesto lleva semilla y versión. |
| `run_audit` | sí (informe reproducible, `failed == []`) | **no** | Un comando para rerunear las comprobaciones del auditor. |
| CLI `rr-pf verify/audit/version` | sí (códigos de salida 0/1/2) | **no** | Solo lee y reporta; no escribe nada. |
| `rr_pf.testing` (`assert_interval_contains`, `assert_interval_within`) | sí | **no** | Helpers para tests de consumidores; levantan `AssertionError` con el detalle. |

## Mutation testing (3.1.2, 2026-11-29)

`python -m mutmut run` (config en `pyproject.toml`, `[tool.mutmut]`;
`mutants/` y `.mutmut-cache/` ignorados en git). Los tests nuevos
que matan mutantes viven en `tests/test_mutation.py` y citan cada
mutante por nombre.

- `oracle.py`: **292/404 mutantes muertos (72,3%)** en la corrida
  final. Supervivientes: la gran mayoría son mutantes de mensajes
  de error (cambiar el texto o poner `None`): equivalentes en
  comportamiento, porque los tests comprueban el tipo de excepción,
  no el mensaje, y el mensaje no es API. Otros son guardas
  redundantes (el chequeo de `dtype kind == 'b'` para
  `numpy.bool_`: `operator.index` ya lo rechaza). 4 supervivientes
  **sí** eran reales y se corrigieron con tests: `spmm` con
  `ncols=0` (K=1 en vez de 0), campos del `Violation` en
  `check_bounds` (fila/columna/aproximación/esperado en `None`),
  `from_dict` con `or` → `and` (un no-dict daba `AttributeError`
  en vez de `ValueError`). Nota: en la corrida anterior eran
  285 muertos y 7 timed out; esos 7 pasaron a muertos en la
  final sin tocar el oráculo ni sus tests (los mismos 112
  supervivientes): la clasificación de timeout depende del
  tiempo de la máquina, no del código.
- `core.py`: primera corrida, **183 supervivientes de 742**.
  Se revisaron los 183 diffs uno por uno. **54 eran reales** y se
  mataron con 13 tests nuevos en `tests/test_mutation.py`:
  `MNE(MNE, err)` con el radio al revés (2), inferencia de `...`
  en `parse` (17), `to_json` sin `sort_keys` (3), `contains` en
  el borde inferior (1), aritmética con escalares (3: `__add__`
  3 y 4, `__sub__` 4), argumentos de `_audit_check` bajo
  `audit_mode` (18), validación de `digits` en `exp`/`log` (6),
  `__eq__` (2) y `__str__` (2).
  Los 130 restantes son equivalentes, clasificados así:
  - *Mensajes de error (58):* solo cambia el texto del mensaje o
    lo pone en `None`. El mensaje no es API; los tests comprueban
    el tipo de excepción.
  - *Guardas equivalentes (30):* el mutante no cambia el
    comportamiento observable. Ejemplos: `_is_square(0)` (el
    camino por `_sqrt_bounds` ya da `(0, 0)`); `MNE(MNE)` como
    copia; los dos chequeos de cero en `__truediv__` (el
    recíproco levanta `ZeroDivisionError` igual); el bucle de
    `parse` para `...` (parar antes o después deja un dígito
    repetido más o menos en la parte finita y el valor no
    cambia); `hash` de intervalos distinto (las colisiones de
    hash son legales; dict/set siguen funcionando por `__eq__`).
  - *Márgenes con holgura (37):* el mutante afloja o aprieta un
    margen interno de seguridad, pero el contrato se sigue
    cumpliendo. Medido: el peor ancho de `exp` con el mutante
    más agresivo (`4 ** (m + 1)` → `4 * (m + 1)`) es 0,83 del
    presupuesto `10**-digits` (en `v = 9`, escaneo exacto con
    `Fraction`); con `eps0` duplicado el ancho llega justo al
    presupuesto (`<=`, no lo supera). La contención no depende
    de `eps0`: el resto de Taylor está acotado por `eps0` por
    la propia regla de parada del bucle.
  - *Rama defensiva muerta (3):* el `lo <= 0` de `_exp_bounds`
    (clamp a 0) no puede ejecutarse: `eps0 <= 1/4` siempre y el
    total es `>= exp(-1/2) > 0,6`, así que `total - eps0 > 0`.
  - *Borde no testeable (1):* `_exp_bounds` con `|x| == 1000`
    (`>` → `>=`). Distinguirlo exige calcular `exp(1000)`,
    que tarda más de 5 minutos (denominadores que se duplican
    en cada cuadrado); no hay test que lo cubra a coste
    razonable y se deja documentado aquí en vez de fingir
    cobertura.
  - *Cuelgue (1):* `parse__mutmut_60` (`i -= 1` → `i = 1`).
    Solo se distingue con una entrada que lo deja en bucle
    infinito (`"1.33..."`); con los tests nuevos pasa a
    "timed out", no a "survived".
- Corrida final (2026-11-29, 1.146 mutantes, 4,46 mut/s):
  **891 muertos (77,7%), 240 supervivientes (20,9%), 15 timed
  out (1,3%), 0 saltados.** Por archivo: `core.py` 599/742
  muertos (80,7%), 128 supervivientes, 15 timed out;
  `oracle.py` 292/404 muertos (72,3%), 112 supervivientes,
  0 timed out. Los 15 timed out son todos de `core.py`: `parse`
  60 (el cuelgue de arriba) y 14 mutantes de `_exp_bounds`,
  `_atanh_bounds` y `_log_bounds` que hacen el cálculo
  extremadamente lento (bucles de Taylor/atanh con el criterio
  de parada debilitado); mutmut los detecta por tiempo, no
  sobreviven. Los 128 supervivientes de `core.py` son los 130
  clasificados arriba menos 2: `parse` 60, que pasó a timed out,
  y `__add__` 3, que la clasificación original daba por
  equivalente (guardas) y el test cazó: 58 de mensajes, 29 de
  guardas, 37 de márgenes, 3 de rama muerta y el borde
  `exp(1000)`. El superviviente extra frente a la predicción
  (54 muertos en vez de 53) fue `__add__` 3 (`or True`: nunca
  envuelve el operando, así que `MNE(1) + 2` rompe).

## Distribución

| Pieza | Estado |
|---|---|
| Versionado semántico + `CHANGELOG.md` | sí; 3.1.2 es el fix del bug CSR (3.1.1 lo llevaba y debió ser 3.1.2). |
| Builds deterministas | sí; `SOURCE_DATE_EPOCH` desde el commit del tag en `ci.yml`. |
| SBOM | sí; `tools/generate_sbom.py` (CycloneDX 1.6, sin timestamps, determinista byte a byte, testeado). Se sube como artefacto en el release. |
| Provenance SLSA | **configurado, sin verificar**: `.github/workflows/slsa.yml` corre por primera vez en el tag `v3.1.2`. Si falla ahí, el release a PyPI no se ve afectado (workflow separado) y el fallo queda visible en Actions. No afirmar que existe attestation hasta verlo correr. |
| `py.typed` + type hints | sí, en la API pública. |

## Fuera de alcance (declarado, no olvidado)

- Los teoremas Lean no cubren el código Python (ver arriba).
- `mpmath.iv` es la alternativa para trigonométricas.
- Sin intervalo vacío ni no acotado.
- `exp`/`log` no tienen teorema Lean ni certificado todavía.
- La provenance SLSA no ha corrido aún.
- El benchmark (`bench.py`) mide, no prueba: una sola corrida no
  significa nada; la mediana de 5 repeticiones con cargas fijas es
  lo que se publica.
