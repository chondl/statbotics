"""The check of a value against the contract's shapes (``tests/data/season_file_shapes.json``),
for the subset of JSON Schema that file uses (its ``description`` names it). The frontend's
``tests/seasonShapes.test.mjs`` checks the same file with the same subset."""

import re
from typing import Any, Dict, List

_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "null": lambda v: v is None,
    "boolean": lambda v: isinstance(v, bool),
}
_KNOWN = {
    "type", "const", "enum", "properties", "required", "additionalProperties", "patternProperties",
    "items", "minItems", "maxItems", "$ref", "description",
}


def check(root: Dict[str, Any], schema: Dict[str, Any], value: Any, at: str = "$") -> List[str]:
    """Every way ``value`` differs from ``schema`` (``$ref`` resolved in ``root``), as
    ``path: problem`` lines; empty when it conforms. A keyword outside the subset raises."""
    unknown = set(schema) - _KNOWN
    if unknown:
        raise ValueError(f"{at}: keywords outside the checked subset: {sorted(unknown)}")
    if "$ref" in schema:
        name = schema["$ref"].removeprefix("#/$defs/")
        return check(root, root["$defs"][name], value, at)
    out: List[str] = []
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_TYPES[t](value) for t in types):
            return [f"{at}: {type(value).__name__} is not {types}"]
    if "const" in schema and value != schema["const"]:
        out.append(f"{at}: {value!r} is not {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        out.append(f"{at}: {value!r} is not one of {schema['enum']}")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                out.append(f"{at}: lacks {key!r}")
        patterns = schema.get("patternProperties", {})
        for key, item in value.items():
            if key in props:
                out += check(root, props[key], item, f"{at}.{key}")
                continue
            matched = [s for p, s in patterns.items() if re.search(p, key)]
            for s in matched:
                out += check(root, s, item, f"{at}.{key}")
            extra = schema.get("additionalProperties", True)
            if matched or extra is True:
                continue
            if extra is False:
                out.append(f"{at}: has {key!r}, not in the shape")
            else:
                out += check(root, extra, item, f"{at}.{key}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            out.append(f"{at}: {len(value)} items, fewer than {schema['minItems']}")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            out.append(f"{at}: {len(value)} items, more than {schema['maxItems']}")
        if "items" in schema:
            for i, item in enumerate(value):
                out += check(root, schema["items"], item, f"{at}[{i}]")
    return out
