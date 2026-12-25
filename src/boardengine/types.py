"""Common value helpers, Decimal JSON codecs, and typed exceptions for boardengine."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

ENGINE_VERSION = "0.1.0"
_DICE_RE = re.compile(r"^\s*(\d+)[dD](\d+)\s*([+-]\s*\d+)?\s*$")


class BoardEngineError(Exception):
    """Base error for all boardengine failures."""


class ValidationError(BoardEngineError):
    """Raised when a pack, IR document, table, or overlay fails validation."""


class ManifestError(ValidationError):
    """Raised when a game pack manifest fails pre-flight completeness checks."""


class BDGLSyntaxError(ValidationError):
    """Raised when a .bdgl source file fails to parse or compile."""

    def __init__(self, message: str, line: int | None = None, source: str | None = None) -> None:
        self.line = line
        self.source = source
        prefix = f"{source}:{line}: " if source and line is not None else (f"line {line}: " if line is not None else "")
        super().__init__(f"{prefix}{message}")


class GasLimitExceeded(BoardEngineError):
    """Raised when VM execution exceeds its configured instruction budget."""


class StackDepthExceeded(BoardEngineError):
    """Raised when VM call_stack exceeds max_stack_depth."""


class HookDepthExceeded(BoardEngineError):
    """Raised when nested hook invocations exceed max_hook_depth."""


class RulesetMismatchError(BoardEngineError):
    """Raised when a save's ruleset_hash does not match the loaded pack/overlays."""


def parse_dice_formula(formula: str) -> tuple[int, int, int]:
    """Parse '2d6+1' / '1d6-2' / '3d6' into (count, sides, modifier)."""
    m = _DICE_RE.match(formula)
    if not m:
        raise ValidationError(f"Invalid dice formula: {formula!r}")
    count = int(m.group(1))
    sides = int(m.group(2))
    mod = int(m.group(3).replace(" ", "")) if m.group(3) else 0
    if count < 1 or count > 100 or sides < 2 or sides > 1000:
        raise ValidationError(f"Dice formula out of bounds: {formula!r}")
    return count, sides, mod


def encode_value(value: Any) -> Any:
    """Convert runtime values (including Decimal and sets) into deterministic JSON-safe values."""
    if isinstance(value, Decimal):
        return {"$decimal": format(value.normalize(), "f") if value != 0 else "0"}
    if isinstance(value, set):
        return sorted(encode_value(v) for v in value)
    if isinstance(value, list):
        return [encode_value(v) for v in value]
    if isinstance(value, dict):
        return {str(k): encode_value(v) for k, v in value.items()}
    return value


def decode_value(value: Any) -> Any:
    """Restore JSON-encoded values (including Decimal markers)."""
    if isinstance(value, list):
        return [decode_value(v) for v in value]
    if isinstance(value, dict):
        if len(value) == 1 and "$decimal" in value:
            try:
                return Decimal(str(value["$decimal"]))
            except InvalidOperation as exc:
                raise ValidationError(f"Invalid decimal value: {value['$decimal']!r}") from exc
        return {k: decode_value(v) for k, v in value.items()}
    return value


def to_decimal(value: Any) -> Decimal:
    """Coerce int, Decimal, float, or numeric string to exact Decimal."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return Decimal(1 if value else 0)
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, str):
        return Decimal(value.strip())
    raise ValidationError(f"Cannot convert {value!r} to Decimal")


def canonical_json(data: Any) -> str:
    """Deterministic compact JSON serialization for ruleset hashing."""
    return json.dumps(encode_value(data), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_json(data: Any) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()


def safe_format_template(template: str, params: dict[str, Any] | None = None) -> str:
    """Format a localization string safely without exposing arbitrary attribute/code access."""
    if not params:
        return template
    out = template
    for key, val in params.items():
        if isinstance(val, Decimal):
            text = format(val.normalize(), "f") if val != 0 else "0"
        else:
            text = str(val)
        out = out.replace("{" + str(key) + "}", text)
        out = out.replace("{" + str(key) + ":g}", text)
    return out
