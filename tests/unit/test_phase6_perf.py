"""Phase 6 performance-budget and component-boundary guardrails."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "workers"))

import check_perf_budget  # noqa: E402


class PerformanceBudgetTests(unittest.TestCase):
    def test_repository_passes_its_own_budget(self):
        report = check_perf_budget.check(ROOT)
        self.assertEqual(report["violations"], [], report["violations"])
        self.assertTrue(report["ok"])
        self.assertGreaterEqual(report["metrics"]["components"]["sections"], 11)

    def test_budget_measures_the_lf_artifact_not_a_crlf_checkout(self):
        """Windows checkout line endings must not inflate the shipped budget."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bundle.js"
            path.write_bytes(b"line\r\nline\r\n")
            self.assertEqual(check_perf_budget._artifact_bytes(path), b"line\nline\n")
            self.assertEqual(len(check_perf_budget._artifact_bytes(path)), 10)

    def test_checker_flags_deferred_rule_and_unregistered_section(self):
        with tempfile.TemporaryDirectory() as folder:
            temp = Path(folder)
            budget = json.loads((ROOT / check_perf_budget.BUDGET_PATH).read_text(encoding="utf-8"))
            (temp / "packages/config").mkdir(parents=True)
            (temp / "packages/ui-kit").mkdir(parents=True)
            (temp / "apps/web").mkdir(parents=True)
            (temp / "apps/admin").mkdir(parents=True)
            (temp / check_perf_budget.BUDGET_PATH).write_text(json.dumps(budget), encoding="utf-8")
            (temp / check_perf_budget.MANIFEST_PATH).write_text('{"web":{}}', encoding="utf-8")
            for relative in budget["files"]:
                path = temp / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"")
            (temp / "apps/web/index.html").write_text(
                '<section id="unregistered"></section><script src="/x.js"></script>',
                encoding="utf-8")
            report = check_perf_budget.check(temp)
            joined = " | ".join(report["violations"])
            self.assertFalse(report["ok"])
            self.assertIn("not deferred", joined)
            self.assertIn("unregistered", joined)


class ComponentBoundaryTests(unittest.TestCase):
    def test_manifest_renderers_are_real_or_explicit_events(self):
        manifest = json.loads((ROOT / check_perf_budget.MANIFEST_PATH).read_text(encoding="utf-8"))
        bundle = (ROOT / "apps/web/app.js").read_text(encoding="utf-8")
        html = (ROOT / "apps/web/index.html").read_text(encoding="utf-8")
        for name, component in manifest["web"].items():
            with self.subTest(component=name):
                renderer = component["renderer"]
                if renderer in {"static"} or renderer.startswith("event:"):
                    if renderer.startswith("event:"):
                        selector = renderer.split(":", 1)[1].lstrip("#")
                        self.assertIn(f'id="{selector}"', html)
                    continue
                self.assertRegex(bundle, rf"\bfunction\s+{re.escape(renderer)}\b|"
                                       rf"\b(?:const|let)\s+{re.escape(renderer)}\b")

    def test_pure_helpers_are_fenced_for_extraction(self):
        bundle = (ROOT / "apps/web/app.js").read_text(encoding="utf-8")
        self.assertEqual(bundle.count("/*__PURE__*/"), 1)
        self.assertEqual(bundle.count("/*__/PURE__*/"), 1)
        self.assertGreater(bundle.index("/*__PURE__*/"),
                           0, "pure fence must not be at the start of the bundle")
        for helper in ("function filterMatches", "function groupMatches", "function matchSort"):
            self.assertIn(helper, bundle)

    def test_external_scripts_are_deferred(self):
        for app in ("web", "admin"):
            html = (ROOT / "apps" / app / "index.html").read_text(encoding="utf-8")
            for tag in re.findall(r"<script\b[^>]*>", html):
                if "src=" in tag and "application/ld+json" not in tag:
                    with self.subTest(app=app, tag=tag):
                        self.assertRegex(tag, r"\bdefer\b")


if __name__ == "__main__":
    unittest.main()
