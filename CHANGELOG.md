# Changelog

Todos los cambios notables de RR-PF. El formato sigue
[Keep a Changelog](https://keepachangelog.com/) y el versionado es
semántico estricto: un fix de un bug publicado sube el patch, aunque
el cambio sea de una línea. 3.1.1 llevó un fix y debió ser 3.1.2;
esta versión corrige ese error de versionado además del bug.

## [3.1.2] — 2026-11-29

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
- Distribución: builds con `SOURCE_DATE_EPOCH` (deterministas),
  SBOM CycloneDX (`tools/generate_sbom.py`) y provenance SLSA
  (`.github/workflows/slsa.yml`, pendiente de verificar en el
  primer release con tag).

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
