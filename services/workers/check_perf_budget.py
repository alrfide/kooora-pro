#!/usr/bin/env python3
"""Enforce the Phase 6 web/admin performance budget and component registry.

Runs without third-party dependencies so it can be used in CI and unit tests::

    python services/workers/check_perf_budget.py
"""
from __future__ import annotations

import gzip
import json
import re
import sys
from pathlib import Path

ROOT_DEFAULT = Path(__file__).resolve().parents[2]
BUDGET_PATH = "packages/config/performance-budget.json"
MANIFEST_PATH = "packages/ui-kit/component-manifest.json"


def _load(root: Path, relative: str) -> dict:
    with (root / relative).open(encoding="utf-8") as handle:
        return json.load(handle)


def _artifact_bytes(path: Path) -> bytes:
    """Bytes of the artifact that ships, with CRLF collapsed to LF.

    Budgets describe the Linux/Docker build (LF). A Windows checkout with
    ``core.autocrlf=true`` used to add one byte per line and fail this gate on
    a developer machine even though CI and production were under budget.
    """
    return path.read_bytes().replace(b"\r\n", b"\n")


def check(root: Path | str | None = None) -> dict:
    root = Path(root) if root else ROOT_DEFAULT
    budget = _load(root, BUDGET_PATH)
    manifest = _load(root, MANIFEST_PATH)
    violations: list[str] = []
    metrics: dict[str, dict] = {}

    for relative, limit in budget["files"].items():
        path = root / relative
        if not path.is_file():
            violations.append(f"missing file: {relative}")
            continue
        size = len(_artifact_bytes(path))
        metrics[relative] = {"bytes": size, "limit": limit}
        if size > limit:
            violations.append(f"{relative}: {size} bytes exceeds {limit}")

    for relative, limit in budget["gzip"].items():
        path = root / relative
        if not path.is_file():
            continue
        size = len(gzip.compress(_artifact_bytes(path), 9))
        metrics.setdefault(relative, {})["gzip"] = size
        metrics[relative]["gzip_limit"] = limit
        if size > limit:
            violations.append(f"{relative}: {size} gzip bytes exceeds {limit}")

    totals = {
        "web": sum(len(_artifact_bytes(root / p)) for p in
                   ("apps/web/app.js", "apps/web/style.css", "apps/web/index.html")
                   if (root / p).is_file()),
        "admin": sum(len(_artifact_bytes(root / p)) for p in
                     ("apps/admin/admin.js", "apps/admin/style.css", "apps/admin/index.html")
                     if (root / p).is_file()),
    }
    metrics["initial_payload"] = totals
    for app, total in totals.items():
        limit = budget["initial_payload"][app]
        if total > limit:
            violations.append(f"initial {app} payload: {total} bytes exceeds {limit}")

    rules = budget["html_rules"]
    for app in ("web", "admin"):
        html_path = root / "apps" / app / "index.html"
        if not html_path.is_file():
            continue
        html = html_path.read_text(encoding="utf-8")
        for tag in re.findall(r"<script\b[^>]*>", html):
            if "src=" not in tag or "application/ld+json" in tag:
                continue
            if rules.get("defer_external_scripts") and not re.search(r"\bdefer\b", tag):
                violations.append(f"{app}: external script is not deferred: {tag[:80]}")
            if rules.get("no_remote_runtime_assets") and re.search(r'src=["\']https?://', tag):
                violations.append(f"{app}: remote runtime script: {tag[:80]}")
        if rules.get("no_remote_runtime_assets"):
            for tag in re.findall(r"<link\b[^>]*>", html):
                if not re.search(r'rel=["\'][^"\']*(stylesheet|preload|font)', tag):
                    continue  # canonical/OG links are metadata, not runtime assets
                if re.search(r'href=["\']https?://', tag):
                    violations.append(f"{app}: remote stylesheet: {tag[:80]}")

    if rules.get("component_manifest_covers_sections"):
        html = (root / "apps/web/index.html").read_text(encoding="utf-8")
        sections = set(re.findall(r'<section id="([^"]+)"', html))
        registered = set(manifest.get("web", {}))
        for section in sorted(sections - registered):
            violations.append(f"web section #{section} is not in component-manifest.json")
        for name, component in manifest.get("web", {}).items():
            expected = f"#{name}"
            if component.get("root") != expected:
                violations.append(f"component {name}: root must be {expected}")
        metrics["components"] = {"sections": len(sections), "registered": len(registered)}

    return {"ok": not violations, "metrics": metrics, "violations": violations}


def main() -> int:
    report = check()
    for name, values in report["metrics"].items():
        if isinstance(values, dict) and "bytes" in values:
            print(f"{name}: {values['bytes']}/{values['limit']} bytes "
                  f"(gzip {values.get('gzip', '-')}/{values.get('gzip_limit', '-')})")
    if report["ok"]:
        print("PERF BUDGET: PASS")
        return 0
    for violation in report["violations"]:
        print(f"PERF BUDGET FAIL: {violation}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
