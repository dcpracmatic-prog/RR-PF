# Changelog

Todos los cambios notables de RR-PF. El formato sigue
[Keep a Changelog](https://keepachangelog.com/) y el versionado es
semántico estricto: un fix de un bug publicado sube el patch, aunque
el cambio sea de una línea. 3.1.1 llevó un fix y debió ser 3.1.2;
esta versión corrige ese error de versionado además del bug.

## [3.1.2] — 2026-11-29

### Corregido (validación del parser, 2026-12-03)

- `MNE.parse` convierte los errores de sintaxis de fracciones (por ejemplo,
  `"1/"`) en `InvalidInputError`, de forma coherente con el resto de los
  errores de entrada tipados. Un denominador cero (`"1/0"`) conserva
  `ZeroDivisionError`, porque es un error aritmético y no de formato.

### Corregido (bug real, encontrado por auditoría externa)

- **Validación CSR: `int()` truncaba los índices.** En 3.1.1
  `ExactCSR` construía `shape`, `indptr` e `indices` con `int(value)`,
  así que `indices=[0.9]` se aceptaba como columna `0`, `indptr`
  `1.9` como `1` y `shape=(2.9, 2)` como `(2, 2)`, y también se
  aceptaban `"0"` y `True`. Una matriz construida así multiplicaba
  la columna equivocada sin ningún error. Ahora los índices se
  validan con `operator.index`: enteros reales (incluido
  `numpy.int64`) sí; `float`, `str`, `Fraction`, `Decimal` y `bool`
  se rechazan con `CSRValidationError`. `shape` debe ser un par.
  Los duplicados dentro de una fila siguen permitidos y se suman
  (equivalente denso), documentado en `ExactCSR`.

### Corregido (validación adversaria, 2026-11-29)

Una validación independiente (dos agentes adversarios + re-corrida
limpia de mutmut) encontró dos bugs reales y varios leves, todos
arreglados en esta misma versión, aún sin publicar:

- **`verify_certificate` aceptaba certificados `sqrt` con raíz
  negativa** (`[-2, -2]` para `[4, 4]`): la rama `sqrt` solo pedía
  `lo_out² <= lo_in` y `hi_out² >= hi_in`, que la raíz negativa
  también cumple. Ahora exige `lo_out >= 0`, y además comprueba
  que la versión sea la de esta librería, que la regla sea la que
  la librería emite para esa operación y que los inputs tengan la
  forma exacta (en `sqrt`, la etiqueta `digits=N` con N entero no
  negativo).
- **`audit_mode` no verificaba `neg`, `sqrt`, `exp`, `log` ni
  `spmm`**, aunque su docstring prometía cada operación. Ahora
  los cubre todos: `neg` contra la referencia en `Fraction`,
  `sqrt` por su propiedad definitoria, `exp`/`log` contra
  `Decimal` (oráculo independiente, precisión ajustada a la
  magnitud) y `spmm` contra el producto denso exacto.
- **`ExactCSR.from_dict`/`from_json` rechazaban datos corruptos
  con `KeyError`/`TypeError` crudos** (campo ausente, `data` con
  float). Ahora dan `ValueError`, como promete el contrato.
- **`MNE.from_dict` aceptaba cotas no-texto en silencio**: un
  float `0.1` se leía como su valor binario y `True` como 1. Ahora
  las cotas deben ser texto exacto.
- **Versión `1.0` y `True` aceptadas como versión 1** (en `MNE`,
  `ExactCSR` y `Certificate.from_dict`): ahora la versión debe ser
  el entero `1`. `Certificate.from_dict` valida además todos los
  campos (sin `KeyError` ni coerciones silenciosas).
- **`ExactCSR` aceptaba `data="12"` como dos entradas**: un str
  no es una secuencia de entradas; ahora se rechaza, igual que un
  `data` no iterable.
- **Ancho de intervalo de `exp`/`log`**: el resultado era el rango
  real más hasta `2·10**-digits` (cada extremo aportaba su error).
  Los presupuestos se ajustaron a la mitad, así que ahora el ancho
  es el rango real más `10**-digits`, como prometen los docstrings
  y el README.
- **`exp([999, 1001])` tardaba minutos antes de rechazar**: la
  guarda se comprobaba por extremo dentro de `_exp_bounds`. Ahora
  `exp` comprueba el intervalo entero antes de calcular nada y
  rechaza al instante.
- **El sdist NO era byte-determinista** (la afirmación de esta
  entrada era falsa): no solo el header gzip llevaba la hora
  actual, también 13 miembros del tar (archivos generados por el
  build). `tools/normalize_sdist.py` reescribe el tar con mtimes,
  uid/gid y nombres normalizados a `SOURCE_DATE_EPOCH` y el header
  gzip con ese mtime; el job de publicación de `ci.yml` lo usa.
  Verificado: dos builds dan el mismo sha256 en wheel y sdist.
- Comentario inexacto en `exact()`: `numpy.bool_` no define
  `__index__` en este NumPy; se rechaza por dtype kind `'b'`
  antes de esa rama, y el comentario lo dice ahora.
- La fila de `sqrt` en `docs/COVERAGE.md` decía 89 casos en
  `Cases.lean`: son 36 (26 `SqrtCert` + 10 `SqrtInterval`); 89 es
  el total de teoremas del archivo.
- El número del bench que el validador dijo que no reproducía
  (~280 ms para la suma exacta de 100k) sí reproduce en limpio
  (274 ms medidos): lo había medido con la máquina cargada. Sin
  cambios.

### Añadido

- `rr_pf.audit`: referencia independiente en `Fraction`,
  certificados verificables por terceros (`Certificate`,
  `certificate_for_mne`, `certificate_for_matvec`,
  `verify_certificate`), generadores con semilla
  (`generate_interval_cases`, `generate_csr_cases`), modo
  `audit_mode` (doble ejecución + comparación), log JSONL
  (`append_log`, `replay_log`) y suite de auditoría
  (`run_audit`, un comando para rerunear las comprobaciones).
- CLI `rr-pf`: `verify <log.jsonl>`, `audit [--seed N] [--n N]`,
  `version`. También `python -m rr_pf`.
- Errores tipados (`rr_pf.errors`, todos subclase de `ValueError`):
  `CSRValidationError`, `IntervalDomainError`, `InvalidInputError`.
- Serialización estable versionada (v1) para `MNE` y `ExactCSR`
  (`to_dict`/`from_dict`, `to_json`/`from_json`); `from_dict`
  rechaza versiones desconocidas.
- `exp` y `log` rigurosos para intervalos (`MNE.exp`, `MNE.log`),
  con cotas racionales explícitas. Trigonométricas: no
  implementadas, documentado en `docs/COVERAGE.md`.
- `rr_pf.testing`: `assert_interval_contains`,
  `assert_interval_within` para los tests de los consumidores.
- `exact_sum` como nombre honesto de `kahan_sum` (que sigue como
  alias; el docstring dice explícito que no compensa redondeo).
- `py.typed` y type hints en la API pública. Interop NumPy
  documentada: enteros `__index__` aceptados en índices y en
  `exact()`; `float` y `bool` de NumPy rechazados.
- Tests property-based con Hypothesis (`tests/test_property.py`),
  fuzzing de validación CSR y mutation testing (ver
  `docs/COVERAGE.md`).
- `bench.py` como harness reproducible (mediana de N repeticiones,
  informe JSON) y sección "Cuándo NO usar RR-PF" en el README.
- `docs/COVERAGE.md`: matriz honesta función → test → teorema Lean
  → correspondencia → auditoría externa.
- Distribución: builds con `SOURCE_DATE_EPOCH`; SBOM CycloneDX 1.6
  con componentes `file` y hashes, validado contra el esquema oficial
  versionado en `tests/schemas/`; el SBOM se conserva como artefacto
  separado fuera de `dist/`, que solo contiene wheel y sdist.
  El job `distribution` construye una sola vez y prueba los wheels y sdists
  en cada PR/push; sube esos mismos archivos. El job `publish` descarga el
  artefacto, coteja sus SHA-256 y lo publica a PyPI; SLSA depende de esa
  publicación y recibe los hashes verificados. La atestación queda pendiente
  de verificar en el primer release etiquetado.

### Correcciones de revisión del PR #6 (2026-11-30)

- `verify_certificate` valida `matvec` directamente sobre CSR disperso;
  comprueba antes la longitud del vector y no reconstruye matrices densas
  usando dimensiones declaradas por certificados no confiables.
- Los generadores y `run_audit` rechazan cantidades de casos no positivas;
  el CLI convierte `--n 0` y valores negativos en errores de argumentos,
  nunca en auditorías vacías con código de éxito.
- El SBOM usa componentes CycloneDX `file` en `components`, sin la
  propiedad raíz no estándar `artifacts`. La prueba valida el documento
  contra el esquema oficial CycloneDX 1.6, sin depender de la red.
- El job `distribution` construye y prueba wheel y sdist en cada PR/push;
  el job `publish` descarga esos mismos archivos y verifica sus SHA-256
  antes de publicarlos. SLSA depende de la publicación y recibe esos hashes
  verificados. El SBOM se sube por separado y nunca entra en `dist/`.

## [3.1.1] — 2026-11-26

- Release con CI unificada y publicación a PyPI por OIDC al
  pushear un tag `v*`. Lean: `sqrt`, `parse`, `from_float` en
  alcance; oráculo `spmm` y `check_bounds`; CI con auditoría de
  axiomas (22) y chequeo de casos generados.
- Incluyó el merge del PR #2: `__rtruediv__`, `__hash__`
  consistente con `__eq__` y `contains()` real para intervalos.

## [3.1.0] — 2026-11-24

- Base consolidada (merge del PR #1): `MNE` como intervalos
  racionales exactos, oráculo `ExactCSR`/`csr_matvec_exact`,
  modelo Lean 4 (`BoundedNum`, `RInterval`) con teoremas sin
  `sorry`, tests de correspondencia aleatorizados con semilla fija
  y `docs/CORRESPONDENCE.md`.
