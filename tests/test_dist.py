"""Tests de distribución (#6): SBOM determinista y workflows válidos."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def test_sbom_determinista_y_con_version(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "rr_pf-3.1.2-py3-none-any.whl").write_bytes(b"x")
    (dist / "rr_pf-3.1.2.tar.gz").write_bytes(b"y")
    outs = []
    for name in ("a.json", "b.json"):
        out = tmp_path / name
        r = subprocess.run(
            [sys.executable, str(REPO / "tools" / "generate_sbom.py"),
             "--out", str(out), "--dist", str(dist), "--root", str(REPO)],
            capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        outs.append(out.read_bytes())
    assert outs[0] == outs[1]  # determinista byte a byte
    sbom = json.loads(outs[0])
    assert sbom["bomFormat"] == "CycloneDX" and sbom["specVersion"] == "1.6"
    comp = sbom["metadata"]["component"]
    assert (comp["name"], comp["version"]) == ("rr-pf", "3.1.2")
    assert len(sbom["artifacts"]) == 2
    assert all(len(a["hashes"][0]["content"]) == 64 for a in sbom["artifacts"])


def test_workflows_yaml_validos_y_con_slsa():
    yaml = pytest.importorskip("yaml")
    ci = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text())
    assert "python" in ci["jobs"] and "publish" in ci["jobs"]
    publish = ci["jobs"]["publish"]
    build_step = next(s for s in publish["steps"]
                      if s.get("name", "").startswith("Build sdist"))
    assert "SOURCE_DATE_EPOCH" in build_step["run"]
    assert "generate_sbom.py" in build_step["run"]
    slsa = yaml.safe_load((REPO / ".github" / "workflows" / "slsa.yml").read_text())
    assert "provenance" in slsa["jobs"]
    assert "slsa-github-generator" in str(slsa["jobs"]["provenance"]["uses"])
