"""Adapter from a versioned route to the existing gateway handler.

Phase 3 introduces the versioned contract and validation layer without a
big-bang rewrite of 2000 lines of endpoint logic. Each ``/api/v1/...`` route is
registered with a controller built here: it maps path parameters back to the
legacy ``/api/...`` route, reuses the handler's response helpers and lets the
existing server-side authorization run unchanged. Domain services are being
extracted behind these adapters (see the domain ``service.py`` modules).
"""
from __future__ import annotations

import urllib.parse
from typing import Callable

from services.api.http.validation import Schema, S


# A few legacy routes live outside the /api prefix; versioned clients should
# not have to know that historical detail.
_LEGACY_OVERRIDES = {
    "/api/v1/pay/test/{token}/confirm": "/pay/test/{token}/confirm",
}


def legacy_path(template: str) -> str:
    """Map a versioned template to the gateway route that implements it."""
    return _LEGACY_OVERRIDES.get(template) or (
        "/api/" + template[len("/api/v1/"):]
        if template.startswith("/api/v1/") else "/api/" + template.lstrip("/"))


def compat(template: str, method: str = "GET") -> Callable:
    """Return a controller that forwards a validated v1 call to the gateway."""
    legacy = legacy_path(template)

    def controller(handler, params: dict, query: dict, body: dict):
        target = legacy
        for name, value in params.items():
            target = target.replace("{" + name + "}", urllib.parse.quote(str(value), safe=""))
        original_path = handler.path
        original_body = getattr(handler, "_v1_body", None)
        query_string = urllib.parse.urlparse(original_path).query
        handler.path = target + ("?" + query_string if query_string else "")
        handler._v1_body = body if isinstance(body, dict) else {}
        handler._v1_compat = True
        try:
            if method == "GET":
                handler.do_GET()
            else:
                handler.do_POST()
        finally:
            handler.path = original_path
            handler._v1_body = original_body
            handler._v1_compat = False
        return None  # response already sent by the gateway handler

    controller.__name__ = f"compat_{method.lower()}_{legacy.strip('/').replace('/', '_')}"
    controller.__doc__ = f"Versioned adapter for {method} {template} -> {legacy}"
    return controller


def openapi_controller(router) -> Callable:
    def controller(handler, params, query, body):
        return router.openapi(), 200

    controller.__name__ = "openapi_document"
    return controller


def docs_controller(router) -> Callable:
    from services.api.http.docs import swagger_html

    def controller(handler, params, query, body):
        handler.send_text(swagger_html(), "text/html; charset=utf-8",
                          cache_control="public, max-age=3600")
        return None

    controller.__name__ = "swagger_ui"
    return controller


def empty() -> Schema:
    return S.empty()
