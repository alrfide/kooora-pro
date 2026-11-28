"""Phase 8 guardrails: typed environment validation and fail-fast policy."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.api import env  # noqa: E402


class TypedGetterTests(unittest.TestCase):
    def test_boolean_aliases_and_typos(self):
        for value in ("1", "true", "YES", " on "):
            with self.subTest(value=value):
                self.assertTrue(env.boolean("FLAG", environ={"FLAG": value}))
        for value in ("0", "false", "no", "off", ""):
            with self.subTest(value=value):
                self.assertFalse(env.boolean("FLAG", environ={"FLAG": value}))
        with self.assertRaises(env.ConfigError) as ctx:
            env.boolean("FLAG", environ={"FLAG": "yess"})
        self.assertIn("FLAG must be one of", str(ctx.exception))

    def test_integer_bounds_and_number(self):
        self.assertEqual(env.integer("PORT", 8080, minimum=1, maximum=65535,
                                     environ={"PORT": "9000"}), 9000)
        for values in ({"PORT": "80oo"}, {"PORT": "0"}, {"PORT": "70000"}):
            with self.subTest(values=values), self.assertRaises(env.ConfigError):
                env.integer("PORT", 8080, minimum=1, maximum=65535,
                            environ=values)
        self.assertEqual(env.number("TIMEOUT", 8.0, minimum=0.001,
                                    environ={"TIMEOUT": "2.5"}), 2.5)
        with self.assertRaises(env.ConfigError):
            env.number("TIMEOUT", 8.0, minimum=0.001,
                       environ={"TIMEOUT": "0"})

    def test_choice_and_json_object(self):
        self.assertEqual(env.choice("MODE", ("off", "test"), "off",
                                    environ={"MODE": "TEST"}), "test")
        with self.assertRaises(env.ConfigError):
            env.choice("MODE", ("off", "test"), "off", environ={"MODE": "live"})
        self.assertEqual(env.json_object("ACCOUNTS", environ={"ACCOUNTS": '{"a":1}'}),
                         {"a": 1})
        for value in ("[1]", "{bad"):
            with self.subTest(value=value), self.assertRaises(env.ConfigError):
                env.json_object("ACCOUNTS", environ={"ACCOUNTS": value})


class ValidationTests(unittest.TestCase):
    def test_defaults_are_valid_in_development(self):
        report = env.validate(environ={})
        self.assertFalse(report["strict"])
        self.assertEqual(report["topology"], "single")
        self.assertEqual(report["primary_backend"], "sqlite")

    def test_malformed_values_are_reported_without_secrets(self):
        bad = {"PORT": "80oo", "SESSION_STORE_REQUIRE_REDIS": "yess",
               "API_HTTP_TTL": "-1", "ADMIN_ACCOUNTS_JSON": "[1]",
               "KOOORA_PRIMARY_BACKEND": "mysql"}
        with self.assertRaises(env.ConfigError) as ctx:
            env.validate(environ=bad)
        message = str(ctx.exception)
        for token in ("PORT", "SESSION_STORE_REQUIRE_REDIS", "API_HTTP_TTL",
                      "ADMIN_ACCOUNTS_JSON", "KOOORA_PRIMARY_BACKEND"):
            with self.subTest(token=token):
                self.assertIn(token, message)
        self.assertNotIn("[1]", message)

    def test_production_requires_public_domain_and_admin_credential(self):
        with self.assertRaises(env.ConfigError) as ctx:
            env.validate(environ={"KOOORA_ENV": "production"})
        message = str(ctx.exception)
        self.assertIn("PUBLIC_DOMAIN", message)
        self.assertIn("ADMIN_PASSWORD_PBKDF2", message)

        report = env.validate(environ={"KOOORA_ENV": "production",
                                       "PUBLIC_DOMAIN": "kooora.pro",
                                       "ADMIN_PASSWORD_PBKDF2": "pbkdf2-hash"})
        self.assertTrue(report["strict"])

    def test_multi_instance_requires_shared_database_and_sessions(self):
        base = {"KOOORA_ENV": "production", "PUBLIC_DOMAIN": "kooora.pro",
                "ADMIN_PASSWORD_PBKDF2": "hash", "APP_TOPOLOGY": "multi"}
        with self.assertRaises(env.ConfigError) as ctx:
            env.validate(environ=base)
        message = str(ctx.exception)
        for token in ("KOOORA_PRIMARY_BACKEND=postgres", "REDIS_URL",
                      "SESSION_STORE_REQUIRE_REDIS=true",
                      "STREAM_EVENTS_REQUIRE_REDIS=true"):
            with self.subTest(token=token):
                self.assertIn(token, message)

        complete = dict(base, **{
            "KOOORA_PRIMARY_BACKEND": "postgres",
            "PRIMARY_DATABASE_URL": "postgres://db/kooora",
            "REDIS_URL": "redis://cache:6379/0",
            "SESSION_STORE_REQUIRE_REDIS": "true",
            "STREAM_EVENTS_REQUIRE_REDIS": "true",
        })
        self.assertTrue(env.validate(environ=complete)["strict"])

    def test_provider_and_vapid_dependencies(self):
        with self.assertRaises(env.ConfigError) as ctx:
            env.validate(environ={"DATA_PROVIDER": "api-football"})
        self.assertIn("APIFOOTBALL_KEY", str(ctx.exception))
        for partial in ({"VAPID_PUBLIC_KEY": "public-only"},
                        {"VAPID_PRIVATE_KEY": "private-only"}):
            with self.subTest(partial=partial), self.assertRaises(env.ConfigError):
                env.validate(environ=partial)

    def test_admin_accounts_roles_are_checked(self):
        bad = {"ADMIN_ACCOUNTS_JSON": json.dumps(
            {"bob": {"role": "superuser", "password_hash": "hash"}})}
        with self.assertRaises(env.ConfigError) as ctx:
            env.validate(environ=bad)
        self.assertIn("ADMIN_ACCOUNTS_JSON entry 'bob'", str(ctx.exception))
        good = {"ADMIN_ACCOUNTS_JSON": json.dumps(
            {"bob": {"role": "editor", "password_hash": "hash"}})}
        self.assertTrue(env.validate(environ=good))

    def test_strict_flag_is_equivalent_to_production(self):
        with self.assertRaises(env.ConfigError) as ctx:
            env.validate(environ={"KOOORA_STRICT_ENV": "true"})
        self.assertIn("production environment is incomplete", str(ctx.exception))


class EntrypointTests(unittest.TestCase):
    def test_services_validate_before_starting(self):
        expected = {
            "services/api/server.py": "ENVIRONMENT=env_config.validate()",
            "services/api/admin/app.py": "env_config.validate()",
            "services/workers/push_worker.py": "env_config.validate()",
        }
        for relative, token in expected.items():
            with self.subTest(file=relative):
                self.assertIn(token, (ROOT / relative).read_text(encoding="utf-8"))

    def test_cache_policy_uses_typed_ttls(self):
        source = (ROOT / "services/api/http/cache_policy.py").read_text(encoding="utf-8")
        self.assertIn("env_config.integer(\"API_HTTP_TTL\"", source)
        self.assertNotIn("int(os.getenv(\"API_HTTP_TTL\"", source)

    def test_env_example_documents_validated_keys(self):
        example = (ROOT / ".env.example").read_text(encoding="utf-8")
        for key in ("KOOORA_ENV", "PORT", "APP_TOPOLOGY", "PUBLIC_DOMAIN",
                    "ADMIN_PASSWORD_PBKDF2", "ADMIN_ACCOUNTS_JSON", "REDIS_URL",
                    "SESSION_STORE_REQUIRE_REDIS", "STREAM_EVENTS_REQUIRE_REDIS",
                    "API_HTTP_TTL", "CDN_TTL", "MONETIZATION_MODE",
                    "VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY"):
            with self.subTest(key=key):
                self.assertIn(key, example)


if __name__ == "__main__":
    unittest.main()
