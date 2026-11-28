"""Joi/Zod-style declarative validation for the versioned API.

Schemas are explicit per route: a route cannot be registered without a query
schema and a body schema. Failures are collected, not fail-fast, so a client
receives every problem in one clear response::

    {"error":"validation_failed","issues":[
      {"path":"limit","code":"range","message":"limit must be between 1 and 250"}]}

The DSL is deliberately small and dependency-free: ``S.str()``, ``S.int()``,
``S.bool()``, ``S.enum()``, ``S.list()`` and ``S.obj()`` with chainable
``.optional()``, ``.default()``, ``.min()``, ``.max()``, ``.pattern()`` and
``.items()`` modifiers. It also emits JSON Schema fragments for OpenAPI.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

_MISSING = object()


@dataclass(frozen=True)
class Issue(Exception):
    path: str
    code: str
    message: str

    def __post_init__(self):
        Exception.__init__(self, self.message)

    def as_dict(self) -> dict:
        return {"path": self.path, "code": self.code, "message": self.message}


class ValidationError(ValueError):
    def __init__(self, issues: list[Issue]):
        self.issues = issues
        super().__init__("; ".join(i.message for i in issues))


@dataclass
class Field:
    kind: str = "str"
    required_flag: bool = True
    default_value: Any = _MISSING
    minimum: int | float | None = None
    maximum: int | float | None = None
    pattern_expr: str | None = None
    allowed: tuple | None = None
    item: "Field | None" = None
    description: str = ""
    coerce: bool = True

    def required(self, value: bool = True) -> "Field":
        self.required_flag = value
        return self

    def optional(self) -> "Field":
        self.required_flag = False
        return self

    def default(self, value: Any) -> "Field":
        self.required_flag = False
        self.default_value = value
        return self

    def min(self, value: int | float) -> "Field":
        self.minimum = value
        return self

    def max(self, value: int | float) -> "Field":
        self.maximum = value
        return self

    def pattern(self, expression: str) -> "Field":
        self.pattern_expr = expression
        return self

    def enum(self, *values) -> "Field":
        self.allowed = tuple(values)
        return self

    def items(self, item: "Field") -> "Field":
        self.item = item
        return self

    def describe(self, text: str) -> "Field":
        self.description = text
        return self

    def strict(self) -> "Field":
        self.coerce = False
        return self

    # -- validation -----------------------------------------------------
    def validate(self, path: str, value: Any) -> Any:
        if value is _MISSING or value is None:
            if self.default_value is not _MISSING:
                return self.default_value
            if self.required_flag:
                raise Issue(path, "required", f"{path} is required")
            return _MISSING
        value = self._unwrap(path, value)
        try:
            parsed = self._parse(path, value)
        except Issue:
            raise
        self._check_range(path, parsed)
        return parsed

    def _unwrap(self, path: str, value: Any) -> Any:
        # parse_qs produces lists; scalar query fields take the first value.
        if isinstance(value, list):
            if self.kind == "list":
                return value
            if not value:
                return ""
            return value[0]
        return value

    def _parse(self, path: str, value: Any) -> Any:
        if self.allowed is not None:
            text = str(value).strip()
            if text not in {str(v) for v in self.allowed}:
                raise Issue(path, "enum", f"{path} must be one of: {', '.join(str(v) for v in self.allowed)}")
            return next(v for v in self.allowed if str(v) == text)
        if self.kind == "str":
            parsed = str(value).strip()
            if self.pattern_expr and not re.fullmatch(self.pattern_expr, parsed):
                raise Issue(path, "pattern", f"{path} has an invalid format")
            return parsed
        if self.kind == "int":
            if isinstance(value, bool):
                raise Issue(path, "type", f"{path} must be an integer")
            try:
                parsed = int(value)
            except (TypeError, ValueError):
                raise Issue(path, "type", f"{path} must be an integer")
            if self.coerce is False and not isinstance(value, int):
                raise Issue(path, "type", f"{path} must be an integer")
            return parsed
        if self.kind == "number":
            try:
                return float(value)
            except (TypeError, ValueError):
                raise Issue(path, "type", f"{path} must be a number")
        if self.kind == "bool":
            if isinstance(value, bool):
                return value
            text = str(value).strip().lower()
            if text in {"1", "true", "yes", "on"}:
                return True
            if text in {"0", "false", "no", "off"}:
                return False
            raise Issue(path, "type", f"{path} must be true or false")
        if self.kind == "list":
            if not isinstance(value, list):
                raise Issue(path, "type", f"{path} must be a list")
            if self.item is not None:
                parsed = []
                for i, item in enumerate(value):
                    result = self.item.validate(f"{path}[{i}]", item)
                    if result is not _MISSING:
                        parsed.append(result)
                return parsed
            return list(value)
        if self.kind == "object":
            if not isinstance(value, dict):
                raise Issue(path, "type", f"{path} must be an object")
            if isinstance(self.item, Schema):
                try:
                    return self.item.validate(value)
                except ValidationError as exc:
                    raise Issue(path, "type", exc.issues[0].message)
            return dict(value)
        raise Issue(path, "type", f"unsupported field type: {self.kind}")

    def _check_range(self, path: str, value: Any) -> None:
        if self.kind in {"str", "list"}:
            size = len(value)
            label = "characters" if self.kind == "str" else "items"
            if self.minimum is not None and size < self.minimum:
                raise Issue(path, "range", f"{path} must contain at least {self.minimum} {label}")
            if self.maximum is not None and size > self.maximum:
                raise Issue(path, "range", f"{path} must contain at most {self.maximum} {label}")
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            if self.minimum is not None and value < self.minimum:
                raise Issue(path, "range", f"{path} must be at least {self.minimum}")
            if self.maximum is not None and value > self.maximum:
                raise Issue(path, "range", f"{path} must be at most {self.maximum}")

    def openapi(self) -> dict:
        mapping = {"str": "string", "int": "integer", "number": "number",
                   "bool": "boolean", "list": "array", "object": "object"}
        if self.kind == "object" and isinstance(self.item, Schema):
            return self.item.openapi()
        spec: dict = {"type": mapping[self.kind]}
        if self.kind == "list" and self.item is not None:
            spec["items"] = self.item.openapi()
        if self.allowed is not None:
            spec["enum"] = list(self.allowed)
        if self.minimum is not None and self.kind not in {"str", "list"}:
            spec["minimum"] = self.minimum
        if self.maximum is not None and self.kind not in {"str", "list"}:
            spec["maximum"] = self.maximum
        if self.minimum is not None and self.kind == "str":
            spec["minLength"] = self.minimum
        if self.maximum is not None and self.kind == "str":
            spec["maxLength"] = self.maximum
        if self.pattern_expr:
            spec["pattern"] = self.pattern_expr
        if self.description:
            spec["description"] = self.description
        return spec


@dataclass
class Schema:
    fields: dict[str, Field] = field(default_factory=dict)
    allow_unknown: bool = True
    description: str = ""

    def validate(self, data: Any) -> dict:
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise ValidationError([Issue("body", "type", "request body must be a JSON object")])
        result: dict = {}
        issues: list[Issue] = []
        for name, rule in self.fields.items():
            try:
                parsed = rule.validate(name, data.get(name, _MISSING))
            except Issue as issue:
                issues.append(issue)
                continue
            if parsed is not _MISSING:
                result[name] = parsed
        if not self.allow_unknown:
            for name in sorted(set(data) - set(self.fields)):
                issues.append(Issue(name, "unknown", f"{name} is not an accepted field"))
        if issues:
            raise ValidationError(issues)
        return result

    def openapi(self) -> dict:
        properties = {name: rule.openapi() for name, rule in self.fields.items()}
        required = [name for name, rule in self.fields.items() if rule.required_flag]
        spec: dict = {"type": "object", "properties": properties, "additionalProperties": self.allow_unknown}
        if required:
            spec["required"] = required
        if self.description:
            spec["description"] = self.description
        return spec


class _S:
    """Factory aliases: ``S.str()``, ``S.int()``, ``S.enum(...)`` etc."""

    def str(self) -> Field:
        return Field("str")

    def int(self) -> Field:
        return Field("int")

    def number(self) -> Field:
        return Field("number")

    def bool(self) -> Field:
        return Field("bool")

    def enum(self, *values) -> Field:
        return Field("str").enum(*values)

    def list(self, item: Field | None = None) -> Field:
        return Field("list", item=item)

    def nested(self, schema: Schema) -> Field:
        return Field("object", item=schema)

    def obj(self, fields: dict[str, Field] | None = None, *, allow_unknown: bool = True,
            description: str = "") -> Schema:
        return Schema(fields or {}, allow_unknown=allow_unknown, description=description)

    def empty(self, description: str = "No parameters") -> Schema:
        return self.obj({}, allow_unknown=True, description=description)


S = _S()
DATE = r"\d{4}-\d{2}-\d{2}"

__all__ = ["S", "DATE", "Field", "Issue", "Schema", "ValidationError"]
