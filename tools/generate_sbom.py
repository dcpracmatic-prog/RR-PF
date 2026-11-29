"""Genera un SBOM CycloneDX mínimo para el release de rr-pf.

Uso::

    python tools/generate_sbom.py --out dist/sbom.json [--dist dist]

Lee nombre, versión y dependencias de ``pyproject.toml`` y lista
cada archivo de ``dist/`` (sdist, wheel) con su SHA-256. No usa la
red ni dependencias nuevas: solo la stdlib. La salida es
determinista (sin timestamps): dos corridas sobre el mismo ``dist/``
dan el mismo archivo byte a byte.

Esto no es una auditoría de la cadena de suministro por sí solo:
es el inventario que la hace posible. La provenance SLSA la genera
``.github/workflows/slsa.yml`` en el release.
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
    return {"name": name, "version": version, "description": "",
            "license": "Apache-2.0", "dependencies": []}


def generate(root: Path, dist: Path) -> dict:
    meta = _read_pyproject(root / "pyproject.toml")
    artifacts = []
    for f in sorted(dist.iterdir(), key=lambda p: p.name):
        if f.is_file() and f.name != "sbom.json":
            digest = hashlib.sha256(f.read_bytes()).hexdigest()
            artifacts.append({
                "type": "file",
                "name": f.name,
                "hashes": [{"alg": "SHA-256", "content": digest}],
            })
    component = {
        "type": "library",
        "bom-ref": f"{meta['name']}@{meta['version']}",
        "name": meta["name"],
        "version": meta["version"],
        "description": meta["description"],
        "licenses": [{"license": {"id": meta["license"]}}],
    }
    components = [component]
    for dep in meta["dependencies"]:
        components.append({
            "type": "library",
            "bom-ref": dep,
            "name": dep,
            "licenses": [{"license": {"id": "NOASSERTION"}}],
        })
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {"component": component},
        "components": components,
        "artifacts": artifacts,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Genera el SBOM CycloneDX de rr-pf.")
    parser.add_argument("--out", required=True)
    parser.add_argument("--dist", default="dist")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    sbom = generate(Path(args.root), Path(args.dist))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(sbom, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(f"SBOM en {out} ({len(sbom['components'])} componentes, "
          f"{len(sbom['artifacts'])} artefactos)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
