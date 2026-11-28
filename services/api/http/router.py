"""Versioned API router with a generated OpenAPI 3.1 document.

Every route carries explicit query/body schemas (see ``validation.py``), a
domain tag and a controller. The router is the single source of truth used by
both request dispatch and Swagger documentation.
"""
from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass
from typing import Callable

from services.api.http.validation import Schema

_PLACEHOLDER = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


@dataclass(frozen=True)
class Route:
    method: str
    template: str
    domain: str
    controller: Callable
    query: Schema
    body: Schema
    summary: str = ""
    auth: str | None = None
    deprecated: bool = False

    def __post_init__(self):
        if not isinstance(self.query, Schema) or not isinstance(self.body, Schema):
            raise TypeError(f"route {self.method} {self.template} needs explicit query and body schemas")
        if self.method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
            raise ValueError(f"unsupported method: {self.method}")

    @property
    def pattern(self) -> re.Pattern:
        pieces = []
        position = 0
        for match in _PLACEHOLDER.finditer(self.template):
            pieces.append(re.escape(self.template[position:match.start()]))
            pieces.append(f"(?P<{match.group(1)}>[^/]+)")
            position = match.end()
        pieces.append(re.escape(self.template[position:]))
        return re.compile("^" + "".join(pieces) + "$")

    def parameters(self) -> list[dict]:
        params = []
        for name in _PLACEHOLDER.findall(self.template):
            params.append({"name": name, "in": "path", "required": True,
                           "schema": {"type": "string"}})
        for name, field in self.query.fields.items():
            params.append({"name": name, "in": "query", "required": field.required_flag,
                           "schema": field.openapi(),
                           **({"description": field.description} if field.description else {})})
        return params

    def operation(self) -> dict:
        operation: dict = {
            "summary": self.summary or f"{self.method} {self.template}",
            "operationId": re.sub(r"[^a-zA-Z0-9]+", "_", f"{self.method}_{self.template}").strip("_"),
            "tags": [self.domain],
            "responses": {
                "200": {"description": "Success"},
                "400": {"description": "Validation failed"},
                "401": {"description": "Authentication required"} if self.auth else None,
                "404": {"description": "Not found"},
            },
        }
        operation["responses"] = {k: v for k, v in operation["responses"].items() if v}
        params = self.parameters()
        if params:
            operation["parameters"] = params
        if self.method in {"POST", "PUT", "PATCH"}:
            operation["requestBody"] = {"required": True, "content": {
                "application/json": {"schema": self.body.openapi()}}}
        if self.deprecated:
            operation["deprecated"] = True
        if self.auth:
            operation["security"] = [{"bearerAuth": []}]
        return operation


class Router:
    def __init__(self):
        self.routes: list[Route] = []

    def add(self, method: str, template: str, domain: str, controller: Callable,
            query: Schema, body: Schema, **kwargs) -> Route:
        route = Route(method, template, domain, controller, query, body, **kwargs)
        duplicate = next((r for r in self.routes
                          if r.method == route.method and r.template == route.template), None)
        if duplicate:
            raise ValueError(f"duplicate route {method} {template}")
        self.routes.append(route)
        return route

    def match(self, method: str, path: str) -> tuple[Route | None, dict[str, str]]:
        for route in self.routes:
            if route.method != method:
                continue
            match = route.pattern.fullmatch(path)
            if match:
                return route, {k: urllib.parse.unquote(v)
                               for k, v in match.groupdict().items()}
        return None, {}

    def openapi(self) -> dict:
        paths: dict[str, dict] = {}
        for route in sorted(self.routes, key=lambda r: (r.template, r.method)):
            paths.setdefault(route.template, {})[route.method.lower()] = route.operation()
        return {
            "openapi": "3.1.0",
            "info": {
                "title": "KOOORA PRO API",
                "version": "1.0.0",
                "description": "Versioned domain API. Every request is schema-validated; "
                               "admin routes require a Bearer session token.",
            },
            "servers": [{"url": "/api/v1", "description": "Version 1"}],
            "paths": paths,
            "components": {"securitySchemes": {
                "bearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "session-token"}
            }},
            "tags": [{"name": name} for name in sorted({r.domain for r in self.routes})],
        }


ROUTER = Router()
