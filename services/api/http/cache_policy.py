"""Single source of truth for browser/CDN cache behaviour.

Dynamic HTML and every authenticated endpoint stay ``no-store``. Public API
GETs and immutable static assets get explicit browser and CDN lifetimes, and
ETags are derived from file metadata so conditional requests are cheap.
"""
from __future__ import annotations

from pathlib import Path

from services.api import env as env_config

# Public, non-personalized data only. Admin, fan-account, community and
# payment surfaces are deliberately absent.
_PUBLIC_API_PREFIXES = (
    "/api/matches", "/api/calendar", "/api/leagues", "/api/teams",
    "/api/events", "/api/news", "/api/reports", "/api/search",
    "/api/hub/", "/api/scouting/", "/api/stats/", "/api/ratings/",
    "/api/predictions/", "/api/analytics/", "/api/broadcast/",
    "/api/catalog/", "/api/integration/status", "/api/push/config",
    "/api/monetization/config",
)
_PUBLIC_API_EXACT = {
    "/api/v1/openapi.json": 3600,
}
_DENY_API_PREFIXES = (
    "/api/admin", "/api/auth", "/api/community", "/api/favorites",
    "/api/notifications", "/api/notification-preferences", "/api/premium",
    "/api/personalized", "/api/account", "/api/pay", "/pay/",
    "/api/health", "/api/stream", "/api/v1/docs",
)

_API_TTL = env_config.integer("API_HTTP_TTL", 20, minimum=0)
_API_STALE = env_config.integer("API_HTTP_STALE", 60, minimum=0)
_CDN_TTL = env_config.integer("CDN_TTL", 120, minimum=0)
_CDN_STALE = env_config.integer("CDN_STALE", 300, minimum=0)

_STATIC_TTL = {
    "/service-worker.js": 0,
    "/app.js": 3600,
    "/style.css": 3600,
    "/manifest.webmanifest": 3600,
    "/monetization.js": 3600,
    "/teams-ar.json": 86400,
}
_STATIC_PREFIXES = ("/icons/", "/screenshots/")
_STATIC_SUFFIXES = (".png", ".jpg", ".jpeg", ".svg", ".webp", ".ico", ".txt")


def canonical_api_path(path: str) -> str:
    """Strip the version prefix so public/private policy is shared."""
    return "/api" + path[len("/api/v1"):] if path.startswith("/api/v1/") else path


def is_cacheable_static(path: str) -> bool:
    if path in _STATIC_TTL:
        return True
    if any(path.startswith(prefix) for prefix in _STATIC_PREFIXES):
        return True
    lowered = path.lower()
    return any(lowered.endswith(suffix) for suffix in _STATIC_SUFFIXES)


def is_cacheable_api_get(path: str, method: str = "GET") -> bool:
    if method.upper() not in {"GET", "HEAD"}:
        return False
    if path in _PUBLIC_API_EXACT:
        return True
    canonical = canonical_api_path(path)
    if any(canonical.startswith(prefix) for prefix in _DENY_API_PREFIXES):
        return False
    return any(canonical.startswith(prefix) for prefix in _PUBLIC_API_PREFIXES)


def static_headers(path: str) -> dict[str, str]:
    if path == "/service-worker.js":
        cache_control = "no-cache, max-age=0, must-revalidate"
    elif path in _STATIC_TTL:
        cache_control = f"public, max-age={_STATIC_TTL[path]}"
    else:
        cache_control = "public, max-age=604800, immutable"
    return {
        "Cache-Control": cache_control,
        "CDN-Cache-Control": cache_control,
        "Surrogate-Control": cache_control.split(", immutable")[0],
        "Vary": "Accept-Encoding",
        "X-Cache-Policy": "static",
    }


def api_headers(path: str) -> dict[str, str]:
    ttl = _PUBLIC_API_EXACT.get(path, _API_TTL)
    return {
        "Cache-Control": f"public, max-age={ttl}, stale-while-revalidate={_API_STALE}",
        "CDN-Cache-Control": f"public, s-maxage={_CDN_TTL}, stale-while-revalidate={_CDN_STALE}",
        "Surrogate-Control": f"max-age={_CDN_TTL}, stale-while-revalidate={_CDN_STALE}",
        "Vary": "Accept-Encoding, Authorization",
        "X-Cache-Policy": "public-api",
    }


def headers_for(path: str, status: int = 200, method: str = "GET") -> dict[str, str]:
    if status >= 400:
        return {"Cache-Control": "no-store"}
    if is_cacheable_static(path):
        return static_headers(path)
    if is_cacheable_api_get(path, method):
        return api_headers(path)
    return {"Cache-Control": "no-store"}


def file_etag(path: str | Path) -> str:
    stat = Path(path).stat()
    return f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'


def normalize_key(method: str, path: str, query: str = "") -> str:
    """Stable cache key independent of query-parameter order."""
    import urllib.parse

    normalized = urllib.parse.urlencode(
        sorted(urllib.parse.parse_qsl(query, keep_blank_values=True)))
    return f"{method.upper()}:{path}" + (f"?{normalized}" if normalized else "")
