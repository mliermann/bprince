"""Generic lookup table evaluator supporting exact, range, matrix_2d, and weighted tables."""

from __future__ import annotations

from typing import Any

from .types import ValidationError


def match_range_key(pattern: str, value: Any) -> bool:
    """Match DSL/table range pattern ('..8', '9..11', '12..', exact scalar, or '_')."""
    pat = str(pattern).strip()
    if pat in ("_", "*", "default"):
        return True
    if ".." in pat:
        lo_s, hi_s = pat.split("..", 1)
        try:
            num = float(value)
        except (TypeError, ValueError):
            return False
        if lo_s.strip() and num < float(lo_s.strip()):
            return False
        if hi_s.strip() and num > float(hi_s.strip()):
            return False
        return True
    return str(value) == pat


def _apply_bounds_policy(table_id: str, policy: dict[str, Any] | str, entries: dict[str, Any], key: Any) -> Any:
    mode = policy if isinstance(policy, str) else str(policy.get("mode", "error"))
    if mode == "default_zero":
        return 0
    if mode == "default":
        return policy.get("value", policy.get("default")) if isinstance(policy, dict) else None
    if mode == "clamp_split" and isinstance(policy, dict):
        num = int(key)
        if num < int(policy["min_key"]):
            return policy.get("below_min", 0)
        if num > int(policy["max_key"]):
            return policy.get("above_max", 0)
        return policy.get("default_value", 0)
    if mode == "clamp":
        int_keys = sorted(int(k) for k in entries if str(k).lstrip("-").isdigit())
        if int_keys:
            num = int(key)
            if num < int_keys[0]:
                return entries[str(int_keys[0])]
            if num > int_keys[-1]:
                return entries[str(int_keys[-1])]
            # nearest lower key
            chosen = int_keys[0]
            for k in int_keys:
                if k <= num:
                    chosen = k
            return entries[str(chosen)]
    if mode == "wrap":
        int_keys = sorted(int(k) for k in entries if str(k).lstrip("-").isdigit())
        if int_keys:
            span = int_keys[-1] - int_keys[0] + 1
            wrapped = int_keys[0] + ((int(key) - int_keys[0]) % span)
            if str(wrapped) in entries:
                return entries[str(wrapped)]
    raise ValidationError(f"Key {key!r} out of bounds in table {table_id!r} (policy={mode!r})")


def lookup_table(table: dict[str, Any], key: Any, *, clamp_override: bool = False) -> Any:
    tid = str(table.get("id", "<unnamed>"))
    kind = str(table.get("kind", "exact"))
    entries = table.get("entries", {})
    policy = "clamp" if clamp_override else table.get("bounds_policy", "error")

    if kind == "exact":
        sk = str(key)
        if sk in entries:
            return entries[sk]
        if "_" in entries:
            return entries["_"]
        return _apply_bounds_policy(tid, policy, entries, key)

    if kind == "range":
        for pat, val in entries.items():
            if match_range_key(pat, key):
                return val
        return _apply_bounds_policy(tid, policy, entries, key)

    if kind == "weighted":
        # entries is list of {"weight": N, "value": ...} or dict mapping value -> weight
        total = 0
        if isinstance(entries, dict):
            target = int(key)
            for val, w in entries.items():
                total += int(w)
                if target <= total:
                    return val
            return _apply_bounds_policy(tid, policy, entries, key)
        if isinstance(entries, list):
            target = int(key)
            for row in entries:
                total += int(row.get("weight", 1))
                if target <= total:
                    return row.get("value")
            raise ValidationError(f"Weighted key {key!r} exceeds total weight {total} in table {tid!r}")

    raise ValidationError(f"Unsupported 1D table kind {kind!r} in table {tid!r}")


def lookup_table_2d(table: dict[str, Any], row: Any, col: Any) -> Any:
    tid = str(table.get("id", "<unnamed>"))
    kind = str(table.get("kind", "matrix_2d"))
    if kind != "matrix_2d":
        raise ValidationError(f"Table {tid!r} is kind {kind!r}, expected 'matrix_2d'")
    rows = table.get("entries", {})
    policy = table.get("bounds_policy", "error")
    sr = str(row)
    if sr in rows:
        row_map = rows[sr]
    else:
        for pat, val in rows.items():
            if match_range_key(pat, row):
                row_map = val
                break
        else:
            mode = policy if isinstance(policy, str) else str(policy.get("mode", "error"))
            if mode == "clamp":
                row_map = _apply_bounds_policy(tid, "clamp", rows, row)
            else:
                raise ValidationError(f"Row {row!r} not found in matrix_2d table {tid!r}")

    sc = str(col)
    if sc in row_map:
        return row_map[sc]
    for pat, val in row_map.items():
        if match_range_key(pat, col):
            return val
    return _apply_bounds_policy(f"{tid}[{sr}]", policy, row_map, col)
