"""Typed, fail-fast environment configuration.

The gateway used to scatter ``int(os.getenv(...))`` and ad-hoc truthiness
checks across modules: a typo such as ``PORT=80oo`` crashed deep in startup
with a bare ``ValueError``, and a mistaken production value silently fell
back to an unsafe default. This module is the single validator.

Getters raise :class:`ConfigError` with the variable name and the accepted
shape, never with the secret value. ``validate()`` additionally checks
cross-variable dependencies and, in production or when
``KOOORA_STRICT_ENV=true``, refuses to start unless the deployment is
complete.
"""
from __future__ import annotations

import json
import os
from typing import Any, Mapping

TRUTHY = frozenset({"1", "true", "yes", "on"})
FALSY = frozenset({"", "0", "false", "no", "off"})
STAFF_ROLES = frozenset({"admin", "editor", "reviewer", "analyst"})
TOPOLOGIES = ("single", "multi", "multi_instance", "distributed")
PLACEHOLDER_DOMAIN = "kooora.example.com"


class ConfigError(ValueError):
    """Raised when the process environment is malformed or incomplete."""


def _source(environ: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if environ is None else environ


def _raw(name: str, environ: Mapping[str, str] | None = None) -> str:
    value = _source(environ).get(name)
    return "" if value is None else str(value).strip()


def boolean(name: str, default: bool = False,
            environ: Mapping[str, str] | None = None) -> bool:
    value = _raw(name, environ).lower()
    if not value:
        return default
    if value in TRUTHY:
        return True
    if value in FALSY:
        return False
    raise ConfigError(f"{name} must be one of: {', '.join(sorted(TRUTHY | FALSY))}")


def integer(name: str, default: int | None = None, *, minimum: int | None = None,
            maximum: int | None = None,
            environ: Mapping[str, str] | None = None) -> int | None:
    value = _raw(name, environ)
    if not value:
        return default
    try:
        number = int(value)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc
    if minimum is not None and number < minimum:
        raise ConfigError(f"{name} must be >= {minimum}")
    if maximum is not None and number > maximum:
        raise ConfigError(f"{name} must be <= {maximum}")
    return number


def number(name: str, default: float | None = None, *, minimum: float | None = None,
           environ: Mapping[str, str] | None = None) -> float | None:
    value = _raw(name, environ)
    if not value:
        return default
    try:
        result = float(value)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number") from exc
    if minimum is not None and result < minimum:
        raise ConfigError(f"{name} must be >= {minimum}")
    return result


def choice(name: str, allowed: tuple[str, ...] | list[str], default: str = "",
           environ: Mapping[str, str] | None = None) -> str:
    value = _raw(name, environ).lower()
    if not value:
        return default
    if value not in allowed:
        raise ConfigError(f"{name} must be one of: {', '.join(str(v) for v in allowed)}")
    return value


def text(name: str, default: str = "",
         environ: Mapping[str, str] | None = None) -> str:
    value = _raw(name, environ)
    return value or default


def json_object(name: str, environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    value = _raw(name, environ)
    if not value:
        return {}
    try:
        parsed = json.loads(value)
    except ValueError as exc:
        raise ConfigError(f"{name} must be valid JSON") from exc
    if not isinstance(parsed, dict):
        raise ConfigError(f"{name} must be a JSON object")
    return parsed


def public_domain_configured(environ: Mapping[str, str] | None = None) -> bool:
    domain = text("PUBLIC_DOMAIN", environ=environ)
    return bool(domain) and PLACEHOLDER_DOMAIN not in domain


def multi_instance(environ: Mapping[str, str] | None = None) -> bool:
    return choice("APP_TOPOLOGY", TOPOLOGIES, "single", environ) != "single"


def is_strict(environ: Mapping[str, str] | None = None) -> bool:
    mode = choice("KOOORA_ENV", ("development", "staging", "production"),
                  "development", environ)
    return mode == "production" or boolean("KOOORA_STRICT_ENV", False, environ)


def _safe(call, default):
    try:
        return call()
    except ConfigError:
        return default


def validate(environ: Mapping[str, str] | None = None, strict: bool | None = None) -> dict:
    """Validate all known variables; raise a combined error on any problem."""
    errors: list[str] = []

    def check(call) -> None:
        try:
            call()
        except ConfigError as exc:
            errors.append(str(exc))

    checks = (
        lambda: integer("PORT", 8080, minimum=1, maximum=65535, environ=environ),
        lambda: integer("API_CACHE_TTL", 20, minimum=0, environ=environ),
        lambda: integer("API_HTTP_TTL", 20, minimum=0, environ=environ),
        lambda: integer("API_HTTP_STALE", 60, minimum=0, environ=environ),
        lambda: integer("CDN_TTL", 120, minimum=0, environ=environ),
        lambda: integer("CDN_STALE", 300, minimum=0, environ=environ),
        lambda: integer("SEARCH_CACHE_TTL", 30, minimum=0, environ=environ),
        lambda: integer("PROVIDER_CACHE_SECONDS", 30, minimum=0, environ=environ),
        lambda: integer("ESPN_DAYS_BACK", 3, minimum=0, environ=environ),
        lambda: integer("ESPN_DAYS_FORWARD", 7, minimum=0, environ=environ),
        lambda: integer("PUSH_POLL_SECONDS", 15, minimum=5, environ=environ),
        lambda: integer("OPENLIGADB_SEASON", 2026, minimum=1900, maximum=2100,
                        environ=environ),
        lambda: boolean("SESSION_STORE_REQUIRE_REDIS", False, environ),
        lambda: boolean("STREAM_EVENTS_REQUIRE_REDIS", False, environ),
        lambda: boolean("ADS_ENABLED", False, environ),
        lambda: boolean("PREMIUM_ENABLED", False, environ),
        lambda: boolean("KOOORA_STRICT_ENV", False, environ),
        lambda: choice("KOOORA_ENV", ("development", "staging", "production"),
                       "development", environ),
        lambda: choice("APP_TOPOLOGY", TOPOLOGIES, "single", environ),
        lambda: choice("KOOORA_PRIMARY_BACKEND", ("sqlite", "postgres"),
                       "sqlite", environ),
        lambda: choice("KOOORA_CANONICAL_BACKEND", ("sqlite", "postgres"),
                       "sqlite", environ),
        lambda: choice("MONETIZATION_MODE", ("off", "test", "live"), "off", environ),
        lambda: choice("DATA_PROVIDER", ("", "espn", "api-football",
                                         "thesportsdb", "openligadb",
                                         "football-json", "football-data"),
                       "", environ),
        lambda: json_object("ADMIN_ACCOUNTS_JSON", environ),
    )
    for item in checks:
        check(item)

    for prefix in ("OPENMATCHROOM", "FOOTBALL_PORTAL"):
        if not text(prefix + "_URL", environ=environ):
            continue
        check(lambda p=prefix: number(p + "_TIMEOUT", 8.0, minimum=0.001,
                                      environ=environ))
        for suffix, minimum in (("_RETRIES", 0), ("_PAGE_SIZE", 1),
                                ("_MAX_PAGES", 1)):
            check(lambda p=prefix, s=suffix, m=minimum: integer(
                p + s, 2 if s == "_RETRIES" else 100, minimum=m,
                environ=environ))

    accounts = _safe(lambda: json_object("ADMIN_ACCOUNTS_JSON", environ), {})
    for username, account in accounts.items():
        if (not isinstance(account, dict)
                or account.get("role") not in STAFF_ROLES
                or not str(account.get("password_hash", "")).strip()):
            errors.append(f"ADMIN_ACCOUNTS_JSON entry '{username}' needs an allowed role and password_hash")

    vapid_public = text("VAPID_PUBLIC_KEY", environ=environ)
    vapid_private = text("VAPID_PRIVATE_KEY", environ=environ)
    if bool(vapid_public) != bool(vapid_private):
        errors.append("VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY must both be set or both be unset")

    provider = _safe(lambda: choice("DATA_PROVIDER", ("", "espn", "api-football",
                                                      "thesportsdb", "openligadb",
                                                      "football-json", "football-data"),
                                    "", environ), "")
    if provider == "api-football" and not text("APIFOOTBALL_KEY", environ=environ):
        errors.append("DATA_PROVIDER=api-football requires APIFOOTBALL_KEY")
    if provider == "football-data" and not text("FOOTBALL_DATA_TOKEN", environ=environ):
        errors.append("DATA_PROVIDER=football-data requires FOOTBALL_DATA_TOKEN")

    redis_required = (_safe(lambda: boolean("SESSION_STORE_REQUIRE_REDIS", False,
                                           environ), False)
                      or _safe(lambda: boolean("STREAM_EVENTS_REQUIRE_REDIS", False,
                                               environ), False))
    if redis_required and not text("REDIS_URL", environ=environ):
        errors.append("REDIS_URL is required when shared sessions or stream events are enforced")

    primary = _safe(lambda: choice("KOOORA_PRIMARY_BACKEND", ("sqlite", "postgres"),
                                   "sqlite", environ), "sqlite")
    if primary == "postgres" and not (text("PRIMARY_DATABASE_URL", environ=environ)
                                      or text("POSTGRES_URL", environ=environ)):
        errors.append("KOOORA_PRIMARY_BACKEND=postgres requires PRIMARY_DATABASE_URL or POSTGRES_URL")
    canonical = _safe(lambda: choice("KOOORA_CANONICAL_BACKEND", ("sqlite", "postgres"),
                                     "sqlite", environ), "sqlite")
    if canonical == "postgres" and not (text("CANONICAL_DATABASE_URL", environ=environ)
                                        or text("POSTGRES_URL", environ=environ)):
        errors.append("KOOORA_CANONICAL_BACKEND=postgres requires CANONICAL_DATABASE_URL or POSTGRES_URL")

    if errors:
        raise ConfigError("invalid environment:\n- " + "\n- ".join(errors))

    strict_mode = _safe(lambda: is_strict(environ), False) if strict is None else strict
    summary = {
        "strict": strict_mode,
        "topology": "multi" if _safe(lambda: multi_instance(environ), False) else "single",
        "primary_backend": primary,
        "canonical_backend": canonical,
    }
    if strict_mode:
        missing: list[str] = []
        if not public_domain_configured(environ):
            missing.append("PUBLIC_DOMAIN must be a real host (not the placeholder)")
        if not text("ADMIN_PASSWORD_PBKDF2", environ=environ) and not accounts:
            missing.append("set ADMIN_PASSWORD_PBKDF2 or ADMIN_ACCOUNTS_JSON before serving admin routes")
        if summary["topology"] == "multi":
            if primary != "postgres":
                missing.append("multi-instance topology requires KOOORA_PRIMARY_BACKEND=postgres")
            if not text("REDIS_URL", environ=environ):
                missing.append("multi-instance topology requires REDIS_URL")
            if not boolean("SESSION_STORE_REQUIRE_REDIS", False, environ):
                missing.append("multi-instance topology requires SESSION_STORE_REQUIRE_REDIS=true")
            if not boolean("STREAM_EVENTS_REQUIRE_REDIS", False, environ):
                missing.append("multi-instance topology requires STREAM_EVENTS_REQUIRE_REDIS=true")
        if _safe(lambda: choice("MONETIZATION_MODE", ("off", "test", "live"),
                                "off", environ), "off") == "live":
            missing.append("MONETIZATION_MODE=live is unavailable; use off or test until a real provider ships")
        if missing:
            raise ConfigError("production environment is incomplete:\n- " + "\n- ".join(missing))
    return summary
