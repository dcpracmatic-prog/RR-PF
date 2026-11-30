"""Tests de distribución: SBOM CycloneDX oficial y workflows de release."""
import json
import subprocess
import sys
from pathlib import Path

import jsonschema
import yaml
from referencing import Registry, Resource

REPO = Path(__file__).resolve().parent.parent
SCHEMA = REPO / "tests" / "schemas" / "bom-1.6.schema.json"


def test_sbom_determinista_y_valido_con_esquema_oficial(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "rr_pf-3.1.2-py3-none-any.whl").write_bytes(b"wheel")
    (dist / "rr_pf-3.1.2.tar.gz").write_bytes(b"sdist")
    outs = []
    for name in ("a.cdx.json", "b.cdx.json"):
        out = tmp_path / name
        r = subprocess.run(
            [sys.executable, str(REPO / "tools" / "generate_sbom.py"),
             "--out", str(out), "--dist", str(dist), "--root", str(REPO)],
            capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        outs.append(out.read_bytes())

    assert outs[0] == outs[1]  # determinista byte a byte
    sbom = json.loads(outs[0])
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft7Validator.check_schema(schema)
    registry = jsonschema.validators.Draft7Validator(
        schema,
        registry=Registry()
        .with_resource(
            "http://cyclonedx.org/schema/spdx.schema.json",
            Resource.from_contents(
                json.loads((SCHEMA.parent / "spdx.schema.json").read_text(encoding="utf-8"))
            ),
        )
        .with_resource(
            "http://cyclonedx.org/schema/jsf-0.82.schema.json",
            Resource.from_contents(
                json.loads((SCHEMA.parent / "jsf-0.82.schema.json").read_text(encoding="utf-8"))
            ),
        ),
    )
    registry.validate(sbom)

    assert sbom["$schema"] == "http://cyclonedx.org/schema/bom-1.6.schema.json"
    assert sbom["bomFormat"] == "CycloneDX" and sbom["specVersion"] == "1.6"
    assert "artifacts" not in sbom
    comp = sbom["metadata"]["component"]
    assert (comp["name"], comp["version"]) == ("rr-pf", "3.1.2")
    files = [c for c in sbom["components"] if c["type"] == "file"]
    assert len(files) == 2
    assert {c["name"] for c in files} == {
        "rr_pf-3.1.2-py3-none-any.whl", "rr_pf-3.1.2.tar.gz"
    }
    assert all(len(c["hashes"][0]["content"]) == 64 for c in files)


def test_workflows_yaml_validos_y_slsa_usa_hashes_publicados():
    ci_path = REPO / ".github" / "workflows" / "ci.yml"
    ci = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
    assert {"python", "lean", "distribution", "publish", "provenance"} <= set(ci["jobs"])

    distribution = ci["jobs"]["distribution"]
    assert distribution["needs"] == ["python", "lean"]
    build = next(s for s in distribution["steps"]
                 if s.get("name", "").startswith("Build sdist"))
    sbom = next(s for s in distribution["steps"]
                if s.get("name", "").startswith("Generate CycloneDX"))
    wheel_test = next(s for s in distribution["steps"]
                      if s.get("name", "").startswith("Test exact wheel"))
    sdist_test = next(s for s in distribution["steps"]
                      if s.get("name", "").startswith("Test exact sdist"))
    hash_step = next(s for s in distribution["steps"]
                     if s.get("id") == "hash")
    dist_upload = next(s for s in distribution["steps"]
                       if s.get("name", "").startswith("Upload distributions"))
    download_roundtrip = next(s for s in distribution["steps"]
                              if s.get("name", "").startswith("Download the uploaded distribution"))
    verify_roundtrip = next(s for s in distribution["steps"]
                            if s.get("name", "").startswith("Verify artifact round-trip"))
    sbom_upload = next(s for s in distribution["steps"]
                       if s.get("name", "").startswith("Upload SBOM"))

    assert "SOURCE_DATE_EPOCH" in build["run"]
    assert "normalize_sdist.py" in build["run"]
    assert '--out "$RUNNER_TEMP/' in sbom["run"]
    assert "dist/sbom.json" not in sbom["run"]
    assert "pytest" in wheel_test["run"] and "dist/*.whl" in wheel_test["run"]
    assert "pytest" in sdist_test["run"] and "dist/*.tar.gz" in sdist_test["run"]
    assert distribution["steps"].index(wheel_test) < distribution["steps"].index(hash_step)
    assert distribution["steps"].index(sdist_test) < distribution["steps"].index(hash_step)
    assert distribution["steps"].index(hash_step) < distribution["steps"].index(dist_upload)
    assert "dist-${{ github.sha }}" in dist_upload["with"]["name"]
    assert download_roundtrip["uses"] == "actions/download-artifact@v4"
    assert download_roundtrip["with"]["name"] == dist_upload["with"]["name"]
    assert "sha256sum" in verify_roundtrip["run"] and "EXPECTED_HASHES" in verify_roundtrip["env"]
    assert distribution["steps"].index(dist_upload) < distribution["steps"].index(download_roundtrip)
    assert distribution["steps"].index(download_roundtrip) < distribution["steps"].index(verify_roundtrip)
    assert distribution["steps"].index(verify_roundtrip) < distribution["steps"].index(sbom_upload)
    assert "sbom-${{ github.sha }}" in sbom_upload["with"]["name"]
    assert distribution["outputs"]["hashes"] == "${{ steps.hash.outputs.hashes }}"

    publish = ci["jobs"]["publish"]
    assert publish["needs"] == ["distribution"]
    assert publish["if"] == "startsWith(github.ref, 'refs/tags/v')"
    download = next(s for s in publish["steps"]
                    if s.get("name", "").startswith("Download the exact tested"))
    verify = next(s for s in publish["steps"]
                  if s.get("name", "").startswith("Verify downloaded files"))
    publish_step = next(s for s in publish["steps"]
                        if s.get("name") == "Publish to PyPI")
    assert download["with"]["name"] == "dist-${{ github.sha }}"
    assert "sha256sum" in verify["run"] and "EXPECTED_HASHES" in verify["env"]
    assert publish["steps"].index(download) < publish["steps"].index(verify)
    assert publish["steps"].index(verify) < publish["steps"].index(publish_step)
    assert publish_step["with"]["packages-dir"] == "dist/"
    assert publish["outputs"]["hashes"] == "${{ needs.distribution.outputs.hashes }}"

    provenance = ci["jobs"]["provenance"]
    assert provenance["needs"] == ["publish"]
    assert "slsa-github-generator" in provenance["uses"]
    assert provenance["with"]["base64-subjects"] == "${{ needs.publish.outputs.hashes }}"
    assert provenance["with"]["upload-assets"] is True
    assert not (REPO / ".github" / "workflows" / "slsa.yml").exists()
