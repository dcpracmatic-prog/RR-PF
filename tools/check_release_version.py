#!/usr/bin/env python3
"""Validate RR-PF release version metadata and the exact Git tag name.

This script intentionally uses only the Python standard library and supports
the project's full Python >=3.10 range.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

_VERSION_RE = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")


class ReleaseValidationError(ValueError):
    """Raised when release metadata or a release tag is inconsistent."""


def _extract_project_version(pyproject_text: str) -> str:
    section = re.search(r"(?ms)^\[project\]\s*(.*?)(?=^\[|\Z)", pyproject_text)
    if section is None:
        raise ReleaseValidationError("pyproject.toml has no [project] section")
    match = re.search(r"""(?m)^version\s*=\s*["']([^"']+)["']\s*(?:#.*)?$""", section.group(1))
    if match is None:
        raise ReleaseValidationError("[project].version is missing or is not a literal string")
    return match.group(1)


def _extract_module_version(module_text: str) -> str:
    match = re.search(r"""(?m)^__version__\s*=\s*["']([^"']+)["']\s*$""", module_text)
    if match is None:
        raise ReleaseValidationError("src/rr_pf/__init__.py has no literal __version__")
    return match.group(1)


def _extract_changelog_version(changelog_text: str) -> str:
    match = re.search(r"(?m)^## \[([^\]]+)\]", changelog_text)
    if match is None:
        raise ReleaseValidationError("CHANGELOG.md has no top-level version entry")
    return match.group(1)


def validate_release(root: Path, github_ref: str = "") -> str:
    """Validate the three version declarations and, for tags, the exact ref."""
    root = Path(root)
    try:
        project_version = _extract_project_version(
            (root / "pyproject.toml").read_text(encoding="utf-8")
        )
        module_version = _extract_module_version(
            (root / "src" / "rr_pf" / "__init__.py").read_text(encoding="utf-8")
        )
        changelog_version = _extract_changelog_version(
            (root / "CHANGELOG.md").read_text(encoding="utf-8")
        )
    except OSError as exc:
        raise ReleaseValidationError(f"could not read release metadata: {exc}") from exc

    if not _VERSION_RE.fullmatch(project_version):
        raise ReleaseValidationError(
            f"project version {project_version!r} must be stable MAJOR.MINOR.PATCH"
        )

    declared = {
        "pyproject.toml": project_version,
        "src/rr_pf/__init__.py": module_version,
        "CHANGELOG.md": changelog_version,
    }
    mismatches = {name: value for name, value in declared.items() if value != project_version}
    if mismatches:
        details = ", ".join(f"{name}={value!r}" for name, value in mismatches.items())
        raise ReleaseValidationError(
            f"version declarations differ; pyproject.toml={project_version!r}, {details}"
        )

    if github_ref.startswith("refs/tags/"):
        expected_ref = f"refs/tags/v{project_version}"
        if github_ref != expected_ref:
            raise ReleaseValidationError(
                f"release tag must be exactly v{project_version}; received {github_ref!r}"
            )

    return project_version


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="repository root (defaults to the parent of tools/)",
    )
    parser.add_argument(
        "--ref",
        default=os.environ.get("GITHUB_REF", ""),
        help="GitHub ref; defaults to GITHUB_REF",
    )
    args = parser.parse_args()

    try:
        version = validate_release(args.root, args.ref)
    except ReleaseValidationError as exc:
        print(f"release validation failed: {exc}", file=sys.stderr)
        return 1

    if args.ref.startswith("refs/tags/"):
        print(f"release metadata and tag validated: v{version}")
    else:
        print(f"release metadata validated: {version} (non-tag ref)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
