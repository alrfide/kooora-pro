#!/usr/bin/env python3
"""Run the repository's CI gates locally or from GitHub Actions.

The same commands are used in both places so a green local run means a green
pipeline. No third-party Python packages are required; Node is only needed for
the two JavaScript syntax checks and is skipped when unavailable locally.

Usage::

    python infra/ci/gates.py --group static
    python infra/ci/gates.py --group unit
    python infra/ci/gates.py --group integration
    python infra/ci/gates.py --group e2e
    python infra/ci/gates.py --group all
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable

# Ordered so smoke/build jobs can depend on cheap checks first. Each entry is
# (name, argv, optional). Optional tools are skipped when not installed.
GATES: dict[str, list[tuple[str, tuple[str, ...], bool]]] = {
    "static": [
        ("compileall", (PY, "-m", "compileall", "-q",
                        "services", "tests", "database", "infra"), False),
        ("perf-budget", (PY, "services/workers/check_perf_budget.py"), False),
        ("seo:i18n", (PY, "services/workers/check_seo.py"), False),
        ("node:web-bundle", ("node", "--check", "apps/web/app.js"), True),
        ("node:admin-bundle", ("node", "--check", "apps/admin/admin.js"), True),
        ("migrations:verify", (PY, "database/migrate.py", "verify"), False),
    ],
    "unit": [
        ("unittest:unit", (PY, "-m", "unittest", "discover", "-s", "tests/unit", "-v"), False),
    ],
    "integration": [
        ("unittest:integration",
         (PY, "-m", "unittest", "discover", "-s", "tests/integration", "-v"), False),
    ],
    "e2e": [
        ("unittest:e2e", (PY, "-m", "unittest", "discover", "-s", "tests/e2e", "-v"), False),
    ],
}
GROUP_ORDER = ("static", "unit", "integration", "e2e")


def execute(name: str, argv: tuple[str, ...], root: Path,
            optional: bool = False) -> dict[str, str]:
    """Run one gate and return a small status record for the summary."""
    command = list(argv)
    if optional and shutil.which(command[0]) is None:
        print(f"SKIP  {name} ({command[0]} not installed)")
        return {"name": name, "status": "skip", "detail": "tool unavailable"}
    try:
        result = subprocess.run(command, cwd=root, text=True,
                                capture_output=True, check=False)
    except OSError as exc:
        print(f"FAIL  {name}: {exc}")
        return {"name": name, "status": "fail", "detail": str(exc)}
    if result.returncode == 0:
        print(f"PASS  {name}")
        return {"name": name, "status": "pass", "detail": ""}
    print(f"FAIL  {name} (exit {result.returncode})")
    tail = (result.stdout + result.stderr).strip().splitlines()[-25:]
    for line in tail:
        print(f"      {line}")
    return {"name": name, "status": "fail",
            "detail": f"exit {result.returncode}"}


def run_groups(groups: list[str], root: Path = ROOT) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for group in groups:
        print(f"== {group} ==")
        for name, argv, optional in GATES[group]:
            results.append(execute(name, argv, root, optional))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=(*GROUP_ORDER, "all"), default="all",
                        help="gate group to run (default: all)")
    parser.add_argument("--root", type=Path, default=ROOT,
                        help="repository root (default: this file's project root)")
    args = parser.parse_args(argv)
    groups = list(GROUP_ORDER) if args.group == "all" else [args.group]
    results = run_groups(groups, args.root)
    failed = [item for item in results if item["status"] == "fail"]
    skipped = [item for item in results if item["status"] == "skip"]
    print(f"CI GATES: {len(results) - len(failed) - len(skipped)} passed, "
          f"{len(skipped)} skipped, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
