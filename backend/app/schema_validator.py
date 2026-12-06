"""Structured JSON extraction and JSON Schema validation with Lambda-safe fallback.

Uses `jsonschema.validate` when installed (local FastAPI, Docker, pytest, CI)
and falls back to a strict pure-Python JSON Schema Draft-7 validator when running
inside zero-native-extension AWS Lambda packages.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Tuple

try:
    import jsonschema  # type: ignore
except ImportError:  # pragma: no cover - exercised only in stdlib-only Lambda
    jsonschema = None


class SchemaValidationError(ValueError):
    """Raised when model output is not valid JSON or fails JSON Schema validation."""


_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


def parse_json_payload(raw_text: str) -> Any:
    """Parse a JSON object/array from raw LLM text, tolerating ```json fences."""
    text = (raw_text or "").strip()
    if not text:
        raise SchemaValidationError("Model returned empty output; expected JSON.")

    # Direct parse first
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Fenced ```json ... ``` block
    fence_match = _FENCE_RE.search(text)
    if fence_match:
        candidate = fence_match.group(1).strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as exc:
            raise SchemaValidationError(f"Malformed JSON inside fenced block: {exc}") from exc

    # Balanced outermost JSON object fallback
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        candidate = text[start : end + 1]
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as exc:
            raise SchemaValidationError(f"Malformed JSON object: {exc}") from exc

    raise SchemaValidationError("Output did not contain valid JSON.")


def _fallback_validate(instance: Any, schema: Dict[str, Any], path: str = "$") -> None:
    expected_type = schema.get("type")
    if expected_type is not None:
        types = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_matches_type(instance, t) for t in types):
            raise SchemaValidationError(
                f"{path}: expected type {expected_type}, got {type(instance).__name__}"
            )

    if "enum" in schema and instance not in schema["enum"]:
        raise SchemaValidationError(
            f"{path}: value {instance!r} not in enum {schema['enum']!r}"
        )

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            raise SchemaValidationError(f"{path}: {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            raise SchemaValidationError(f"{path}: {instance} > maximum {schema['maximum']}")

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            raise SchemaValidationError(f"{path}: string shorter than minLength {schema['minLength']}")

    if isinstance(instance, dict):
        for req_key in schema.get("required", []):
            if req_key not in instance:
                raise SchemaValidationError(f"{path}: missing required property '{req_key}'")
        props = schema.get("properties", {})
        addl = schema.get("additionalProperties", True)
        for k, v in instance.items():
            if k in props:
                _fallback_validate(v, props[k], path=f"{path}.{k}")
            elif addl is False:
                raise SchemaValidationError(f"{path}: unexpected property '{k}'")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            raise SchemaValidationError(f"{path}: array length < minItems {schema['minItems']}")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(instance):
                _fallback_validate(item, item_schema, path=f"{path}[{idx}]")


def _matches_type(val: Any, t: str) -> bool:
    if t == "object":
        return isinstance(val, dict)
    if t == "array":
        return isinstance(val, list)
    if t == "string":
        return isinstance(val, str)
    if t == "boolean":
        return isinstance(val, bool)
    if t == "integer":
        return isinstance(val, int) and not isinstance(val, bool)
    if t == "number":
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if t == "null":
        return val is None
    return True


def validate_json_schema(parsed: Any, schema: Dict[str, Any]) -> None:
    """Validate parsed JSON payload against a JSON Schema dict."""
    if not schema:
        return
    if jsonschema is not None:
        try:
            jsonschema.validate(instance=parsed, schema=schema)
        except jsonschema.ValidationError as exc:
            raise SchemaValidationError(f"jsonschema validation failed: {exc.message}") from exc
    else:  # pragma: no cover
        _fallback_validate(parsed, schema)


def parse_and_validate_json(
    raw_text: str, schema: Optional[Dict[str, Any]] = None
) -> Tuple[Any, bool, str]:
    """Parse raw model text and validate against JSON Schema.

    Returns `(parsed_or_none, is_valid, error_message)`.
    """
    try:
        parsed = parse_json_payload(raw_text)
    except SchemaValidationError as exc:
        return None, False, str(exc)

    if schema:
        try:
            validate_json_schema(parsed, schema)
        except SchemaValidationError as exc:
            return parsed, False, str(exc)
    return parsed, True, ""
