# Versioned API (Phase 3)

## Base URL and discovery

- Versioned base: **`/api/v1`**. The unversioned `/api/...` surface remains as
  a compatibility bridge while clients migrate; every new route is declared
  once in the versioned router.
- OpenAPI 3.1 document: `GET /api/v1/openapi.json`.
- Swagger UI: `GET /api/v1/docs`.
- The document is generated from the same `Route` objects that dispatch
  requests, so documentation cannot drift from the router.

## Domain layout

```
services/api/<domain>/router.py         route declarations + schemas
services/api/<domain>/controller.py     thin versioned controllers
services/api/<domain>/service.py        business rules (backend agnostic)
services/api/<domain>/repository.py     data access via PrimaryStore
services/api/http/router.py             route registry + OpenAPI generator
services/api/http/validation.py         Joi/Zod-style schema DSL
services/api/http/schemas.py            named query/body schemas
services/api/http/dispatch.py           authorize -> validate -> invoke
services/api/http/compat.py             adapter to legacy gateway handlers
```

Domains: `system`, `matches`, `leagues`, `teams`, `players`, `news`,
`community`, `ratings`, `auth`, `admin`.

## Mandatory validation

A route cannot be registered without an explicit query schema and body schema
(`S.empty()` is required for routes with no parameters). Validation happens
**before** controllers run. All problems are returned together:

```json
{
  "error": "validation_failed",
  "issues": [
    {"path": "from", "code": "pattern", "message": "from has an invalid format"},
    {"path": "limit", "code": "range", "message": "limit must be at most 100"}
  ]
}
```

Supported field types: `S.str()`, `S.int()`, `S.number()`, `S.bool()`,
`S.enum(...)`, `S.list(item)`, `S.nested(schema)`. Chainable rules include
`.required()`, `.optional()`, `.default(value)`, `.min()`, `.max()`,
`.pattern()`, `.items()`, `.describe()` and `.strict()`. JSON Schema fragments
are emitted for OpenAPI from the same objects.

## Authentication and authorization

- Fan tokens use the existing user session store; `auth: "user"` routes are
  marked in OpenAPI with bearer security and still enforce identity in their
  handlers.
- Staff routes under `/api/v1/admin/...` are mapped to the same centralized
  role policy as `/api/admin/...` **before** a controller executes. Login is
  the only public staff endpoint. Roles fail closed; client-supplied role
  headers are ignored.
- Responses: `401 {"error":"authentication required"}`,
  `403 {"error":"insufficient role"}`.

## Compatibility bridge

`services/api/http/compat.py` maps each v1 template to the gateway handler that
already implements it, forwarding validated path params and bodies. This keeps
the phase incremental: domain `service.py`/`repository.py` files now own the
business/data layers, and handlers can be moved behind the versioned
controllers one domain at a time without breaking deployed clients.

## Verification

```powershell
python -m unittest tests.unit.test_phase3_api -v
python -m unittest tests.integration.test_phase3_api -v
python -m unittest discover -s tests -v
```

The tests assert: every route is versioned and has schemas, every compat target
exists in the gateway, OpenAPI is complete, validation reports clear issues,
Swagger is served, and admin v1 routes keep the server-side gate.
