"""Genera un SBOM CycloneDX 1.6 determinista para los artefactos de rr-pf.

Uso::

    python tools/generate_sbom.py --out /tmp/rr-pf-sbom.cdx.json --dist dist

Los hashes de los wheels y sdists se representan como componentes CycloneDX
de tipo "file". El SBOM se escribe fuera de ``dist/``, que queda reservado
exclusivamente para los archivos que se publican en PyPI.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


def _read_pyproject(path: Path) -> dict:
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10
        tomllib = None
    if tomllib is not None:
        with open(path, "rb") as fh:
            data = tomllib.load(fh)
        project = data["project"]
        return {
            "name": project["name"],
            "version": project["version"],
            "description": project.get("description", ""),
            "license": "Apache-2.0",
            "dependencies": list(project.get("dependencies", [])),
        }
    text = path.read_text(encoding="utf-8")
    name = re.search(r'^name = "([^"]+)"', text, re.M).group(1)
    version = re.search(r'^version = "([^"]+)"', text, re.M).group(1)
    return {
        "name": name,
        "version": version,
        "description": "",
        "license": "Apache-2.0",
        "dependencies": [],
    }


def _pypi_name(requirement: str) -> str:
    """Return a PEP 503 normalized name from a PEP 508 requirement."""
    match = re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement)
    if not match:
        raise ValueError(f"Dependencia no reconocida en pyproject.toml: {requirement!r}")
    return re.sub(r"[-_.]+", "-", match.group(1)).lower()


def generate(root: Path, dist: Path) -> dict:
    meta = _read_pyproject(root / "pyproject.toml")
    if not dist.is_dir():
        raise FileNotFoundError(f"No existe el directorio de distribuciones: {dist}")

    package_ref = f"pkg:pypi/{_pypi_name(meta['name'])}@{meta['version']}"
    package_component = {
        "type": "library",
        "bom-ref": package_ref,
        "name": meta["name"],
        "version": meta["version"],
        "description": meta["description"],
        "licenses": [{"license": {"id": meta["license"]}}],
        "purl": package_ref,
    }

    file_components = []
    for artifact in sorted(dist.iterdir(), key=lambda item: item.name):
        if not artifact.is_file():
            continue
        if artifact.suffix == ".whl":
            mime_type = "application/zip"
        elif artifact.name.endswith(".tar.gz"):
            mime_type = "application/gzip"
        else:
            raise ValueError(
                f"Archivo inesperado en dist/: {artifact.name}. "
                "Solo se admiten wheels y sdists."
            )
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        file_components.append({
            "type": "file",
            "bom-ref": f"urn:rr-pf:file:{artifact.name}",
            "name": artifact.name,
            "version": meta["version"],
            "mime-type": mime_type,
            "hashes": [{"alg": "SHA-256", "content": digest}],
        })

    if not file_components:
        raise ValueError(f"No hay wheels ni sdists en {dist}")

    dependency_components = {}
    dependency_refs = []
    for requirement in sorted(meta["dependencies"]):
        name = _pypi_name(requirement)
        ref = f"pkg:pypi/{name}"
        dependency_refs.append(ref)
        dependency_components.setdefault(ref, {
            "type": "library",
            "bom-ref": ref,
            "name": name,
            "purl": ref,
            "properties": [],
        })["properties"].append({
            "name": "rr-pf:requirement",
            "value": requirement,
        })

    components = file_components + [
        dependency_components[ref] for ref in sorted(dependency_components)
    ]
    bom = {
        "$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json",
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {"component": package_component},
        "components": components,
    }
    if dependency_refs:
        unique_refs = sorted(set(dependency_refs))
        bom["dependencies"] = [
            {"ref": package_ref, "dependsOn": unique_refs},
            *({"ref": ref, "dependsOn": []} for ref in unique_refs),
        ]
    return bom


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Genera el SBOM CycloneDX 1.6 de rr-pf.")
    parser.add_argument("--out", required=True)
    parser.add_argument("--dist", default="dist")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    sbom = generate(Path(args.root), Path(args.dist))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(sbom, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(f"SBOM en {out} ({len(sbom['components'])} componentes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
