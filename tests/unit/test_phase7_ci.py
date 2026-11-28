"""Phase 7 guardrails: one gate definition drives CI and local runs."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from infra.ci import gates  # noqa: E402

WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"


class GateDefinitionTests(unittest.TestCase):
    def test_all_required_groups_are_defined(self):
        self.assertEqual(tuple(gates.GATES), gates.GROUP_ORDER)
        commands = "\n".join(" ".join(argv) for entries in gates.GATES.values()
                             for _name, argv, _optional in entries)
        for token in ("compileall", "check_perf_budget.py", "check_seo.py",
                      "node", "--check",
                      "database/migrate.py", "verify", "unittest", "discover",
                      "tests/unit", "tests/integration", "tests/e2e"):
            with self.subTest(token=token):
                self.assertIn(token, commands)

    def test_node_checks_are_optional_for_local_runs(self):
        node_gates = [(name, optional) for name, _argv, optional
                      in gates.GATES["static"] if name.startswith("node:")]
        self.assertEqual(len(node_gates), 2)
        self.assertTrue(all(optional for _name, optional in node_gates))

    def test_failing_and_missing_optional_commands_are_reported(self):
        failed = gates.execute("expected-failure",
                               (sys.executable, "-c", "import sys; sys.exit(3)"),
                               gates.ROOT)
        self.assertEqual(failed["status"], "fail")
        skipped = gates.execute("expected-skip",
                                ("kooora-missing-ci-tool",), gates.ROOT,
                                optional=True)
        self.assertEqual(skipped["status"], "skip")


class WorkflowTests(unittest.TestCase):
    def test_workflow_runs_every_gate_group(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        for token in ("name: CI gates", "push:", "pull_request:", "main",
                      "actions/setup-python@v5", "actions/setup-node@v4"):
            with self.subTest(token=token):
                self.assertIn(token, text)
        for group in gates.GROUP_ORDER:
            with self.subTest(group=group):
                self.assertIn(f"--group {group}", text)

    def test_images_are_built_and_smoke_tested(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("Dockerfile.free", text)
        self.assertIn("Dockerfile.admin", text)
        self.assertIn("/api/health/ready", text)
        self.assertIn("needs: [static, unit, integration, e2e]", text)


if __name__ == "__main__":
    unittest.main()
