"""Request dispatch for ``/api/v1/...``: match, authorize, validate, invoke."""
from __future__ import annotations

import urllib.parse

from services.api.http.router import ROUTER
from services.api.http.validation import ValidationError

# v1 admin paths map to the same server-side policy as legacy admin paths.
from services.api.admin import auth as admin_auth


def dispatch_versioned(handler, method: str, parsed, query: dict, body: dict | None) -> None:
    route, params = ROUTER.match(method, parsed.path)
    if route is None:
        handler.send_json({"error": "unknown versioned endpoint",
                           "detail": f"no {method} route for {parsed.path}"}, 404)
        return

    # Authorization stays server-side and is applied before controllers run.
    canonical = parsed.path.replace("/api/v1/admin", "/api/admin", 1)
    if admin_auth.is_admin_path(canonical) and not admin_auth.is_public_admin_path(canonical):
        if not handler.principal():
            handler.send_json({"error": "authentication required"}, 401)
            return
        if not admin_auth.authorize(canonical, handler.principal()):
            handler.send_json({"error": "insufficient role"}, 403)
            return
    # Fan/account routes keep their server-side checks in the handler reached
    # by the compat controller, so no browser-supplied field can bypass them.

    try:
        clean_query = route.query.validate(query)
        clean_body = route.body.validate(body or {})
    except ValidationError as exc:
        handler.send_json({"error": "validation_failed",
                           "issues": [issue.as_dict() for issue in exc.issues]}, 400)
        return

    result = route.controller(handler, params, clean_query, clean_body)
    if result is None:
        return  # controller sent its own response (compat adapter / docs)
    if isinstance(result, tuple):
        payload, status = result
    else:
        payload, status = result, 200
    handler.send_json(payload, status)
