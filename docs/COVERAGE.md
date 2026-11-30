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

`pytest -q` se ejecuta en CI con Python 3.10 y 3.12. La suite incluye
tests property-based de Hypothesis (casos nuevos en cada corrida), el
chequeo de casos Lean generados y **1 test lento** (`tests/test_slow.py`,
saltado por defecto; `pytest --run-slow` para correrlo). Las pruebas de
distribución validan el SBOM contra el esquema oficial CycloneDX 1.6 y
comprueban el cableado de los workflows.

## Intervalos (`MNE`, `src/rr_pf/core.py`)

| Función | Tests | Teorema Lean | Correspondencia | Auditoría externa |
|---|---|---|---|---|
| `__add__`, `__sub__` | sí (core, correspondencia, property) | `toBN_add`, `toBN_sub` (igualdad) | tests aleatorizados | — |
| `__mul__` | sí (core, correspondencia, property) | `mul_hull_sound` (contención Python ⊆ Lean) | tests aleatorizados | — |
| `__truediv__`, `__rtruediv__` | sí (core, correspondencia, property) | `div_hull_sound` (contención) | tests aleatorizados | — |
| `sqrt` | sí (core, property; ancho `<= 10**-digits` en puntos) | `lower_le_sqrt`, `sqrt_le_upper`, `upper_sub_lower_le`, `exactRoot_sound`, `pySqrt_enclosure` + 36 casos en `Cases.lean` (26 `SqrtCert` + 10 `SqrtInterval`; el archivo tiene 89 teoremas en total) | tests aleatorizados + casos generados | — |
| `exp`, `log` | sí (`test_transcendental.py`, 25 tests vs `Decimal` a 70/120 dígitos + 30 aleatorios con semilla; más 1 test lento para el borde `exp(1000)` en `tests/test_slow.py`) | **no** | — (Python solo) | — |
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
| Referencia independiente (`Fraction` sobre cotas) | sí (vía `run_audit` y modo audit) | **no** | No llama a la aritmética de `MNE` ni al camino CSR. Comparte fórmulas con la implementación en add/sub/mul/div: un error en la fórmula común no lo detectaría; por eso `sqrt` se verifica por propiedad (`lo² <= v <= hi²`, con `lo_out >= 0`) y `exp`/`log` contra `Decimal` (oráculo independiente, precisión ajustada a la magnitud). |
| Certificados (`Certificate`) | sí (round-trip, manipulado → `False`, JSONL + replay, dimensiones adversarias) | **no** | Verificables por terceros con solo `Fraction`. `exp`/`log` aún no tienen certificado. `verify_certificate` comprueba versión, regla e inputs; `matvec` verifica en CSR disperso y valida la longitud del vector antes de calcular, sin asignación densa basada en dimensiones no confiables. |
| Modo `audit_mode` | sí (incl. referencia manipulada → `AssertionError`) | **no** | Doble ejecución; lento a propósito. Cubre `add`/`sub`/`mul`/`div`, `neg`, `sqrt`, `exp`, `log`, `matvec` y `spmm`. |
| Generadores con semilla | sí (misma semilla → mismos casos, `n <= 0` rechazado) | **no** | `generate_interval_cases`, `generate_csr_cases`; el manifiesto lleva semilla y versión. `max_rows` y `max_cols` validan límites no negativos. |
| `run_audit` | sí (informe reproducible, `failed == []`) | **no** | Un comando para rerunear las comprobaciones del auditor. |
| CLI `rr-pf verify/audit/version` | sí (códigos de salida 0/1/2; `audit --n 0` y negativos rechazados por argparse) | **no** | Solo lee y reporta; una auditoría no puede completar con cero casos. |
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
  Los 130 restantes se clasifican así (129 equivalentes y 1
  cubierto por el test lento):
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
  - *Borde cubierto por test lento (1):* `_exp_bounds` con
    `|x| == 1000` (`>` → `>=`). Se decía no testeable porque
    `MNE(1000).exp(digits=0)` tarda minutos; Arturo ordenó
    cubrirlo igual: `tests/test_slow.py` lo cubre
    (`test_exp_1000_borde_de_la_guarda`, marcado `slow`, saltado
    por defecto, `pytest --run-slow`). Medido: 682 s (11m22s)
    en la corrida que pasa, 792 s con la máquina más cargada,
    559,63 s (9m19s) en la re-corrida tras partir los
    presupuestos de exp/log a la mitad (el test sigue pasando:
    el cambio no rompió el ancho <= 1).
    Por qué tarda: la reducción de rango hace m = 11 cuadrados;
    la serie de Taylor es 0,01 s (218 términos), pero cada
    cuadrado duplica los denominadores (4.422 bits antes de
    cuadrar, 9.054.209 bits al final, ~2,7 millones de dígitos
    decimales por entero) y el coste por cuadrado se multiplica
    por ~3,8 cada vez (0,29 s, 1,01 s, 3,21 s, 11,87 s, 47,33 s,
    176,68 s; el último cuadrado es el 73% del total). Además
    `exp()` calcula `_exp_bounds` dos veces (lo y hi del punto)
    y el `hi - lo` del assert de ancho cuesta otros ~168 s
    (dos multiplicaciones de 9M bits + mcd). El killer está
    probado a mano: con `>= 1000` el test falla en 1 s con
    `InvalidInputError`. Ojo para el oráculo: el enclosure mide
    <= 1 de ancho absoluto pero exp(1000) es ~1,97e434, así que
    el Decimal necesita prec >= 500 (con prec=60 el test falló
    aunque el enclosure era correcto: el Decimal se equivoca en
    ~1e374 absoluto); el test usa prec 500 y 600 y comprueba
    que coinciden hasta 1e-50. Y no comparar Fraction con
    Decimal directamente: esa conversión es cuadrática y tarda
    muchísimo; se pasa el Decimal a Fraction primero.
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
  60 (el cuelgue de arriba) y 14 más, clasificados por su diff:
  12 son bucles infinitos (el mutante rompe el avance del bucle:
  `r /= 2` → `r = 2` o `r *= 2`, `k += 1` → `k = 1` o `k -= 1`,
  `term * r / k` → `term * r * k`, `m /= 2` → `m = 2` o
  `m *= 2`, `m *= 2` → `m /= 2`, `atanh(1/3)` → `atanh(3)`,
  guarda de `log` `<= 0` → `< 0` que deja `log(0)` colgado en
  `m *= 2` con `m = 0`, y el criterio de parada de Taylor
  `2 * abs(...)` → `2 / abs(...)`); 1 converge demasiado lento
  (`_atanh_bounds` 22: el término pasa de decaer geométrico a
  decaer como `1/k`, así que hacen falta ~1e50 iteraciones); y 1
  es el mismo coste del dominio caro (`_exp_bounds` 9: la guarda
  `> 1000` → `> 1001` admite `exp(1001)`). mutmut los detecta
  por tiempo, no sobreviven. Los 128 supervivientes de `core.py` en la tabla de mutmut son los 130 clasificados arriba menos 2: `parse` 60, que pasó a timed out, y `__add__` 3, que la clasificación original daba por equivalente (guardas) y el test cazó. De esos 128, 127 son equivalentes (58 de mensajes, 29 de guardas, 37 de márgenes, 3 de rama muerta) y 1 —el borde `exp(1000)`— tiene killer explícito en `tests/test_slow.py`, pero mutmut lo cuenta como survived porque salta los tests lentos. El superviviente extra frente a la predicción
  (54 muertos en vez de 53) fue `__add__` 3 (`or True`: nunca
  envuelve el operando, así que `MNE(1) + 2` rompe).
- Re-corrida tras los arreglos de la validación adversaria
  (2026-11-29, 1.261 mutantes, 4,09 mut/s): **987 muertos
  (78,3%), 256 supervivientes (20,3%), 18 timed out (1,4%), 0
  sin comprobar.** Por archivo: `core.py` 668/826 muertos
  (80,9%), 140 supervivientes, 18 timed out; `oracle.py`
  319/435 muertos (73,3%), 116 supervivientes, 0 timed out.
  Frente a la corrida anterior: +115 mutantes (el código nuevo
  de los arreglos), +96 muertos, +16 supervivientes, +3 timed
  out. Los 256 supervivientes están todos clasificados: se
  revisaron 209 diffs uno por uno en las funciones tocadas por
  los arreglos (primera re-corrida, 261 supervivientes) y los
  timeouts; los 52 restantes viven en funciones no tocadas
  (`parse`, `__truediv__`, `_atanh_bounds`,
  `assert_within_bounds`, `_from_bounds`, `_sqrt_bounds`,
  `_is_square`, `__sub__`, `kahan_sum`, `matvec`, `__add__`,
  `__mul__`) y conservan la clasificación de la corrida
  anterior (mensajes, guardas, márgenes).
  **5 eran reales y se mataron con tests nuevos en
  `tests/test_validation_fixes.py`** (cada uno verificado a
  mano: el test pasa en limpio y falla con el mutante
  aplicado): `ExactCSR.__init__` 24 (`or` → `and`: la forma
  (5, -3) se aceptaba), 80 (`indptr[1:]` → `indptr[2:]`:
  indptr (0, 2, 1, 3) se aceptaba), 87 (`or` → `and`:
  desajuste de longitud de un solo lado se aceptaba);
  `MNE.from_dict` 31 (`or` → `and`: una sola cota no-texto se
  colaba); `MNE._exp_bounds` 39 (`bound` con `or True`: para
  valores negativos eps0 se multiplica por 3**|x| y el ancho
  de `exp(-10)` con digits=0 pasa de 4,9e-7 a ~1,8e28,
  presupuesto 1; los tests de ancho solo cubrían valores
  positivos). Un sexto, `ExactCSR.__init__` 97 (`j < ncols` →
  `j <= ncols`: el índice de columna igual a ncols se
  colaba), no estaba en esa lista: en la primera re-corrida lo
  mató un caso aleatorio de Hypothesis (`test_property.py`
  genera índices al azar) y en la segunda sobrevivió; se le
  añadió un killer determinista y la tercera corrida lo da por
  muerto. En total, 6 tests nuevos (8 casos) en
  `tests/test_validation_fixes.py`.
  El resto es equivalente: mensajes de error (la gran mayoría:
  `exact`, `_as_index`, `from_json`, `to_json`, `spmm`,
  `check_bounds`, `from_dict`, `__init__`); guardas redundantes
  (`exp` 12 y `_exp_bounds` 9: las dos guardas `> 1000` se
  respaldan; `log` 29/37/38: el argumento `kind` solo cambia el
  texto del error, la rama else es ln); márgenes con holgura
  medidos (9 mutantes de `_exp_bounds`: 22/23/24/25/44/52/57/
  73/75; peor ancho 0,50 del presupuesto y cero fallos de
  contención en una rejilla de 44 puntos de `exp` y 36 de `log`
  contra Decimal; `_log_bounds` todos equivalentes por álgebra
  o más estrictos); defecto más estricto (`exp`/`log` 1:
  digits 50 → 51); colisiones de hash legales (`__hash__` 3);
  y 3 con killer explícito en el test lento (`_exp_bounds` 8,
  `exp` 11 y 14: la guarda `>= 1000`; mutmut los cuenta
  supervivientes porque salta los lentos). Los 18 timed out son
  todos de `core.py`: 14 bucles infinitos (criterio invertido
  `2 *` → `2 /` o avance roto: `parse` 60, `_exp_bounds`
  27/28/69/81, `_atanh_bounds` 7/15/16, `_log_bounds`
  15/16/24/50/74, `log` 9), 2 convergencias demasiado lentas
  (`_atanh_bounds` 20/22: el término decae como `1/k`) y 2
  reales pero lentos (`exp` 9/15: pierden el pre-chequeo rápido
  y calculan `exp(999)` durante minutos; el test de rechazo
  rápido existe, mutmut los detecta por tiempo). Nota: la
  clasificación killed/timeout depende un poco del tiempo de la
  máquina: `_atanh_bounds` 7 salió killed en una corrida y
  timeout en la siguiente, sin tocar el código.

## Distribución

| Pieza | Estado |
|---|---|
| Versionado semántico + `CHANGELOG.md` | sí; 3.1.2 es el fix del bug CSR (3.1.1 lo llevaba y debió ser 3.1.2). |
| Builds deterministas | sí; el job `distribution` construye wheel y sdist en cada PR/push con `SOURCE_DATE_EPOCH`; sdist normalizado con `tools/normalize_sdist.py` (mtimes de miembros, uid/gid y header gzip); dos builds dan el mismo SHA-256 en wheel y sdist. |
| SBOM | sí; `tools/generate_sbom.py` genera CycloneDX 1.6 con wheels y sdists como componentes `file`, hashes SHA-256 y sin timestamps. Se valida contra el esquema oficial guardado en `tests/schemas/`. Se sube como artefacto independiente fuera de `dist/`; PyPI recibe solo wheel y sdist. |
| Provenance SLSA | **configurado, pendiente de primer tag**: `distribution` construye y prueba en cada PR/push; `publish` descarga ese artefacto exacto y coteja otra vez sus hashes antes de subirlo a PyPI; `provenance` depende de `publish` y recibe los mismos SHA-256. No afirmar que existe una attestation hasta verificarla en un release etiquetado. |
| `py.typed` + type hints | sí, en la API pública. |

## Fuera de alcance (declarado, no olvidado)

- Los teoremas Lean no cubren el código Python (ver arriba).
- `mpmath.iv` es la alternativa para trigonométricas.
- Sin intervalo vacío ni no acotado.
- `exp`/`log` no tienen teorema Lean ni certificado todavía.
- La provenance SLSA no se ha validado todavía en un release con tag; el job atestigua, después de publicar, los archivos construidos y probados en `distribution` y verificados de nuevo antes de PyPI.
- El benchmark (`bench.py`) mide, no prueba: una sola corrida no
  significa nada; la mediana de 5 repeticiones con cargas fijas es
  lo que se publica.
