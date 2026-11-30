"""Release metadata and tag validation regressions."""
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
CHECKER = REPO / "tools" / "check_release_version.py"


def make_fixture(root: Path, project_version: str = "3.1.2",
                 module_version: str = "3.1.2", changelog_version: str = "3.1.2") -> None:
    (root / "src" / "rr_pf").mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "rr-pf"\nversion = "{project_version}"\n',
        encoding="utf-8",
    )
    (root / "src" / "rr_pf" / "__init__.py").write_text(
        f'__version__ = "{module_version}"\n',
        encoding="utf-8",
    )
    (root / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## [{changelog_version}] — release\n",
        encoding="utf-8",
    )


def run_check(root: Path, ref: str = "") -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.pop("GITHUB_REF", None)
    return subprocess.run(
        [sys.executable, str(CHECKER), "--root", str(root), "--ref", ref],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def test_accepts_consistent_metadata_on_branch(tmp_path):
    make_fixture(tmp_path)
    result = run_check(tmp_path, "refs/heads/main")
    assert result.returncode == 0, result.stderr
    assert "3.1.2" in result.stdout


def test_accepts_exact_version_tag(tmp_path):
    make_fixture(tmp_path)
    result = run_check(tmp_path, "refs/tags/v3.1.2")
    assert result.returncode == 0, result.stderr
    assert "v3.1.2" in result.stdout


@pytest.mark.parametrize("ref", [
    "refs/tags/v3.1.20",
    "refs/tags/v3.1.2-rc1",
    "refs/tags/3.1.2",
    "refs/tags/v3.1.1",
])
def test_rejects_tag_that_does_not_exactly_match_version(tmp_path, ref):
    make_fixture(tmp_path)
    result = run_check(tmp_path, ref)
    assert result.returncode == 1
    assert "must be exactly v3.1.2" in result.stderr


@pytest.mark.parametrize("field", ["project", "module", "changelog"])
def test_rejects_version_drift_between_release_sources(tmp_path, field):
    values = {"project": "3.1.2", "module": "3.1.2", "changelog": "3.1.2"}
    values[field] = "3.1.3"
    make_fixture(tmp_path, values["project"], values["module"], values["changelog"])
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert "version declarations differ" in result.stderr


@pytest.mark.parametrize("invalid_version", ["3.1", "3.1.2rc1", "03.1.2", "v3.1.2"])
def test_rejects_non_stable_semver_project_version(tmp_path, invalid_version):
    make_fixture(tmp_path, project_version=invalid_version,
                 module_version=invalid_version, changelog_version=invalid_version)
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert "stable MAJOR.MINOR.PATCH" in result.stderr


def test_distribution_job_checks_release_ref_before_building():
    ci_path = REPO / ".github" / "workflows" / "ci.yml"
    ci = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
    distribution = ci["jobs"]["distribution"]
    steps = distribution["steps"]
    validation = next(
        step for step in steps
        if step.get("name") == "Validate release metadata and exact tag"
    )
    build = next(
        step for step in steps
        if step.get("name", "").startswith("Build sdist and wheel")
    )
    assert validation["run"] == "python tools/check_release_version.py"
    assert validation["env"]["GITHUB_REF"] == "${{ github.ref }}"
    assert steps.index(validation) < steps.index(build)
    assert ci["jobs"]["publish"]["needs"] == ["distribution"]
    assert ci["jobs"]["provenance"]["needs"] == ["publish"]
