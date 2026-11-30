"""Guard against function-level re-imports shadowing module-level names.

Audit cycle 21 (2026-11-30): the cycle-18 search fallback added
``from services.api.persistence import CanonicalStore`` inside
``Handler.do_GET``. In Python that binding makes ``CanonicalStore`` a
``do_GET`` local for the WHOLE method, so every other branch that used
the module-level import first -- top-assists, player profiles, season
ratings, team of the week, match ratings, match centre, analytics --
raised ``UnboundLocalError`` and died with an empty 502, while search
itself (whose branch runs the import first) and the SEO pages (separate
methods) kept working, which hid the breakage for hours. The same trap
had already bitten ``GlobalDataHub`` on 2026-11-29 and been patched with
an in-branch import instead of at the root. The rule is now: a name
imported at module level is NEVER re-imported inside a function.
"""
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _module_names(tree):
    names = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            names |= {a.asname or a.name.split('.')[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names |= {a.asname or a.name for a in node.names}
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                              ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
    return names


def _shadows(path):
    """(function, line, name) for every function-level import that binds a
    name already bound at module level in the same file."""
    tree = ast.parse(path.read_text())
    module = _module_names(tree)
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for sub in ast.walk(node):
            if sub is node:
                continue
            if isinstance(sub, ast.ImportFrom):
                for alias in sub.names:
                    bound = alias.asname or alias.name
                    if bound in module:
                        found.append((node.name, sub.lineno, bound))
            elif isinstance(sub, ast.Import):
                for alias in sub.names:
                    bound = alias.asname or alias.name.split('.')[0]
                    if bound in module:
                        found.append((node.name, sub.lineno, bound))
    return found


class NoShadowedImportsTests(unittest.TestCase):
    def test_gateway_has_no_shadowed_imports(self):
        path = ROOT / "services" / "api" / "server.py"
        self.assertEqual(_shadows(path), [],
                         "function-level re-import of a module-level name "
                         "in server.py (see audit cycle 21)")

    def test_services_tree_has_no_shadowed_imports(self):
        bad = []
        for path in sorted((ROOT / "services").rglob("*.py")):
            for func, line, name in _shadows(path):
                bad.append(f"{path.relative_to(ROOT)}:{line} "
                           f"{func}() shadows {name}")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
