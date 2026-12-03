# RR-PF: checklist de pre-release y configuración externa

Este documento separa los controles versionados en el repositorio de los
ajustes que solo puede confirmar o realizar el propietario en PyPI y GitHub.

## Estado del candidato 3.1.2

- Los PR #6 y #7 están integrados en `main`.
- `pyproject.toml`, `src/rr_pf/__init__.py` y la primera entrada de
  `CHANGELOG.md` declaran `3.1.2`.
- Estado comprobado el 2026-12-03: PyPI publica `3.1.1`; el tag más reciente
  del repositorio es `v3.1.1`. No existe todavía el tag `v3.1.2` ni un
  GitHub Release para `3.1.2`.
- El commit `18b0ba9a8796eae96a5cd3e6dcf99d6f06807679` pasó el CI
  (run #108): Python 3.10/3.12, Lean, validación de versión, build y pruebas
  de wheel y sdist. Los jobs `publish` y `provenance` se omitieron porque
  la ejecución fue un push a `main`, no un tag.
- No se debe crear todavía el tag ni iniciar una publicación hasta que esta
  revisión adicional esté integrada, el CI esté verde y se compruebe la
  configuración externa descrita abajo.
- Esta revisión no crea tags, no publica paquetes y no genera attestations.

## Controles que quedan en el repositorio

El workflow `.github/workflows/ci.yml` ejecuta
`tools/check_release_version.py` antes de construir las distribuciones. El
validador:

1. exige una versión estable `MAJOR.MINOR.PATCH` en `pyproject.toml`;
2. compara esa versión con `rr_pf.__version__` y la primera entrada de
   `CHANGELOG.md`;
3. cuando GitHub ejecuta el workflow para un tag, exige el nombre exacto
   `v<version>`. Para este candidato, únicamente `v3.1.2` es válido.

Por tanto, `v3.1.20`, `v3.1.2-rc1`, `v3.1.1` o un tag sin prefijo `v`
fallarán en `distribution`. Como `publish` depende de ese job, no podrá
publicar un tag rechazado. La comprobación también corre en PR y pushes de
ramas para detectar desalineaciones de versión antes de un release.

Los metadatos PEP 621 identifican a Arturo Salvador Balderas Hernández como
autor y mantenedor, con `DC PRACMATIC` como alias/firma de consultoría y
diseño de la misma persona. El alias también tiene un enlace público en
`project.urls`. No se ha añadido una dirección de correo.

## Configuración manual pendiente en PyPI

La cuenta propietaria observada para el proyecto existente `rr-pf` es
`dcpracmatic`. Inicia sesión en esa cuenta y abre el proyecto
[rr-pf en PyPI](https://pypi.org/project/rr-pf/) → **Settings → Publishing**.
Añade un Trusted Publisher de tipo **GitHub Actions** con estos valores:

| Campo de PyPI | Valor exacto |
|---|---|
| Project | `rr-pf` |
| Owner | `dcpracmatic-prog` |
| Repository name | `RR-PF` |
| Workflow filename | `ci.yml` |
| Environment name | `release` |

El campo **Owner** es el propietario GitHub del repositorio, no el nombre de
usuario de PyPI. El nombre del workflow es `ci.yml`, aunque el archivo viva
en `.github/workflows/ci.yml`. El entorno `release` debe coincidir con el
valor `environment: release` del job `publish`.

No se requiere crear ni guardar un API token de PyPI en GitHub: la acción usa
OIDC y el permiso `id-token: write`. Verifica que `dcpracmatic` conserva el
rol **Owner** del proyecto antes de registrar el publisher.

## Configuración manual pendiente en GitHub

En el repositorio
[dcpracmatic-prog/RR-PF](https://github.com/dcpracmatic-prog/RR-PF):

1. Abre **Settings → Environments** y crea el entorno `release` si no existe.
2. Configura **Required reviewers** con una persona autorizada que revise cada
   publicación. Activa la prevención de autoaprobación si está disponible.
3. Restringe los despliegues del entorno a tags permitidos. El validador del
   repositorio aplica la igualdad exacta `v<version>`; la restricción del
   entorno es una segunda barrera y no la sustituye.
4. Comprueba que el job `publish` aparece asociado al entorno `release` y que
   la aprobación se solicita antes de ejecutar la publicación.
5. Configura protección de `main` o un ruleset para exigir PR y checks verdes
   antes de integrar cambios. En la auditoría de partida, GitHub reportó
   `main` como no protegido; este ajuste no puede hacerse desde un archivo
   del repositorio.

La mera presencia de `environment: release` en YAML no demuestra que el
entorno exista ni que tenga revisores requeridos. Es una configuración de
GitHub que debe verificarse en Settings.

## Diferencia entre las attestations de PyPI y SLSA

Hay dos resultados distintos:

- **PyPI Publish attestation:** la acción oficial
  `pypa/gh-action-pypi-publish` la genera durante el upload con Trusted
  Publishing. Vincula los archivos publicados con la identidad OIDC del
  workflow autorizado.
- **SLSA Provenance:** el job `provenance` actual corre después de `publish`,
  recibe los hashes verificados y configura `upload-assets: true`. Su
  procedencia se sube como asset del GitHub Release. Esto no adjunta por sí
  mismo una attestation SLSA a cada wheel y sdist de PyPI.

Si el requisito de salida es que la sección **Security** de PyPI muestre
también SLSA Provenance por archivo, el workflow actual no lo completa: se
debe diseñar la generación y firma de attestations SLSA por distribución antes
del upload a PyPI. No se debe afirmar que existe una attestation SLSA en PyPI
hasta verificarla en los metadatos/Integrity API de cada archivo.

## Secuencia segura cuando se autorice el release

1. Integrar esta revisión después de que el PR y su CI estén aprobados.
2. Confirmar la configuración Trusted Publisher y el entorno GitHub `release`.
3. Comprobar que todos los jobs de CI pasan en el commit final de `main`.
4. Crear `v3.1.2` apuntando a ese commit final y empujar el tag.
5. Verificar el job `publish`, el release de PyPI, sus hashes y su PyPI Publish
   attestation.
6. Verificar que el job SLSA termina y que el asset de procedencia aparece en
   el GitHub Release. Si además se requiere SLSA dentro de PyPI, detener el
   release hasta implementar el flujo por archivo descrito arriba.

Comandos de referencia para el tag, que **no deben ejecutarse como parte de
esta revisión**:

```bash
git checkout main
git pull --ff-only
git tag -a v3.1.2 -m "RR-PF 3.1.2"
git push origin v3.1.2
```

## Nota de titularidad de la licencia

`LICENSE` identifica un único titular: `Arturo Salvador Balderas Hernández
(DC PRACMATIC)`. El nombre entre paréntesis es el alias/firma de la misma
persona; no representa a un segundo titular ni a una entidad separada. La
línea de copyright ya está actualizada en `main`.

## Referencias oficiales

- [PyPI: añadir un Trusted Publisher a un proyecto existente](https://docs.pypi.org/trusted-publishers/adding-a-publisher/)
- [PyPI: producir attestations](https://docs.pypi.org/attestations/producing-attestations/)
- [PyPI: tipos y verificación de provenance](https://docs.pypi.org/using-pypi/package-security/provenance/)
- [GitHub: revisar despliegues y aprobar entornos](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments)
- [GitHub: entornos de despliegue](https://docs.github.com/en/actions/concepts/workflows-and-actions/deployment-environments)
