"""Phase 3 guardrails for the versioned, schema-validated API."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.api.http.compat import legacy_path
from services.api.http.routes import ROUTER
from services.api.http.validation import S, ValidationError

DOMAINS = ("system", "matches", "leagues", "teams", "players", "news",
           "community", "ratings", "auth", "admin")


def legacy_route_surface() -> tuple[set[str], set[str]]:
    src = (ROOT / "services/api/server.py").read_text(encoding="utf-8")
    literal: set[str] = set()
    prefix: set[str] = set()
    for match in re.finditer(r"(?:p\.path|p)\s*==\s*(['\"])(/[^'\"]+)\1", src):
        literal.add(match.group(2))
    for match in re.finditer(r"(?:p\.path|p)\s+in\s*\{([^}]+)\}", src):
        literal.update(path for _, path in re.findall(r"(['\"])(/[^'\"]+)\1", match.group(1)))
    for match in re.finditer(r"(?:p\.path|p)\.startswith\((['\"])(/[^'\"]+)\1\)", src):
        prefix.add(match.group(2))
    return literal, prefix


class VersionedRouterTests(unittest.TestCase):
    def test_routes_are_all_versioned_and_have_explicit_schemas(self):
        self.assertGreaterEqual(len(ROUTER.routes), 120)
        signatures = set()
        for route in ROUTER.routes:
            with self.subTest(route=f"{route.method} {route.template}"):
                self.assertTrue(route.template.startswith("/api/v1/"))
                self.assertIsNotNone(route.query)
                self.assertIsNotNone(route.body)
                self.assertTrue(callable(route.controller))
                signatures.add((route.method, route.template))
        self.assertEqual(len(signatures), len(ROUTER.routes), "duplicate routes found")

    def test_every_route_maps_to_an_existing_gateway_endpoint(self):
        literal, prefix = legacy_route_surface()
        for route in ROUTER.routes:
            # These two are served by the versioned layer itself, not by a
            # legacy gateway route.
            if route.controller.__name__ in {"openapi_document", "swagger_ui"}:
                continue
            concrete = legacy_path(route.template)
            for name in re.findall(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}", route.template):
                concrete = concrete.replace("{" + name + "}", "sample")
            with self.subTest(route=f"{route.method} {route.template}"):
                self.assertTrue(
                    concrete in literal or any(concrete.startswith(p) for p in prefix),
                    f"{route.template} -> {concrete} has no gateway implementation")

    def test_openapi_document_is_complete(self):
        document = ROUTER.openapi()
        self.assertEqual(document["openapi"], "3.1.0")
        self.assertEqual(document["servers"][0]["url"], "/api/v1")
        self.assertIn("bearerAuth", document["components"]["securitySchemes"])
        self.assertEqual(len(document["paths"]), len({r.template for r in ROUTER.routes}))
        operation = document["paths"]["/api/v1/calendar"]["get"]
        required = {p["name"] for p in operation["parameters"] if p["required"]}
        self.assertEqual(required, {"from"})
        self.assertIn("/api/v1/auth/register", document["paths"])
        self.assertIn("requestBody", document["paths"]["/api/v1/auth/register"]["post"])
        self.assertTrue(document["tags"])

    def test_domain_layers_are_present(self):
        for domain in DOMAINS:
            with self.subTest(domain=domain):
                for module in ("router", "controller", "service", "repository"):
                    imported = __import__(f"services.api.{domain}.{module}", fromlist=["*"])
                    self.assertTrue(hasattr(imported, "__doc__"))
                router = __import__(f"services.api.{domain}.router", fromlist=["register"])
                self.assertTrue(callable(router.register))
                service = __import__(f"services.api.{domain}.service", fromlist=["describe"])
                self.assertEqual(service.describe()["domain"], domain)


class ValidationTests(unittest.TestCase):
    def test_defaults_types_and_ranges(self):
        schema = S.obj({
            "limit": S.int().min(1).max(100).default(50),
            "team": S.str().min(1).max(20),
            "live": S.bool().optional(),
            "kind": S.enum("team", "league"),
            "options": S.list(S.str().min(1)).min(2).max(3),
        })
        parsed = schema.validate({"limit": "5", "team": "  Al Ahly ", "live": "yes",
                                  "kind": "team", "options": ["a", "b"]})
        self.assertEqual(parsed, {"limit": 5, "team": "Al Ahly", "live": True,
                                  "kind": "team", "options": ["a", "b"]})
        self.assertEqual(schema.validate({"team": "x", "kind": "league",
                                          "options": ["a", "b"]})["limit"], 50)

    def test_all_issues_are_returned_with_clear_paths(self):
        schema = S.obj({
            "email": S.str().pattern(r"[^@\s]+@[^@\s]+\.[^@\s]+"),
            "age": S.int().min(18).max(100),
        })
        with self.assertRaises(ValidationError) as ctx:
            schema.validate({"email": "not-an-email", "age": "12"})
        issues = {issue.path: issue.code for issue in ctx.exception.issues}
        self.assertEqual(issues, {"email": "pattern", "age": "range"})
        self.assertEqual(ctx.exception.issues[0].as_dict()["path"], "email")

    def test_nested_object_schema_is_validated_and_emitted(self):
        schema = S.obj({"subscription": S.nested(S.obj({"endpoint": S.str().min(1)}))})
        self.assertEqual(schema.validate({"subscription": {"endpoint": "url"}}),
                         {"subscription": {"endpoint": "url"}})
        with self.assertRaises(ValidationError):
            schema.validate({"subscription": {"endpoint": ""}})
        self.assertEqual(schema.openapi()["properties"]["subscription"]["type"], "object")


if __name__ == "__main__":
    unittest.main()
