"""RFC 6902 JSON Patch subset for declarative edition/errata/house-rule overlays (DP-09)."""

from __future__ import annotations

import copy
from typing import Any

from .types import ValidationError


def _unescape(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def _parse_pointer(pointer: str) -> list[str]:
    if not pointer:
        return []
    if not pointer.startswith("/"):
        raise ValidationError(f"Invalid JSON Pointer {pointer!r}: must start with '/'")
    return [_unescape(p) for p in pointer[1:].split("/")]


def _resolve_parent(doc: Any, parts: list[str]) -> tuple[Any, str]:
    cur = doc
    for part in parts[:-1]:
        if isinstance(cur, dict):
            if part not in cur:
                raise ValidationError(f"JSON Pointer segment {part!r} not found")
            cur = cur[part]
        elif isinstance(cur, list):
            try:
                idx = int(part)
            except ValueError as exc:
                raise ValidationError(f"List index {part!r} must be an integer") from exc
            if idx < 0 or idx >= len(cur):
                raise ValidationError(f"List index {idx} out of range")
            cur = cur[idx]
        else:
            raise ValidationError(f"Cannot traverse into non-container at segment {part!r}")
    return cur, parts[-1]


def apply_json_patch(document: dict[str, Any], patches: list[dict[str, Any]], overlay_id: str = "<overlay>") -> dict[str, Any]:
    """Return a deep-copied document with RFC 6902 add/replace/remove/test ops applied."""
    out = copy.deepcopy(document)
    for idx, op_obj in enumerate(patches):
        op = op_obj.get("op")
        path = str(op_obj.get("path", ""))
        parts = _parse_pointer(path)
        if not parts:
            raise ValidationError(f"Overlay {overlay_id} patch #{idx}: root patch not allowed")
        parent, key = _resolve_parent(out, parts)

        if op == "add":
            val = copy.deepcopy(op_obj.get("value"))
            if isinstance(parent, dict):
                parent[key] = val
            elif isinstance(parent, list):
                if key == "-":
                    parent.append(val)
                else:
                    parent.insert(int(key), val)
            else:
                raise ValidationError(f"Overlay {overlay_id} patch #{idx}: cannot add at {path}")
        elif op == "replace":
            val = copy.deepcopy(op_obj.get("value"))
            if isinstance(parent, dict):
                if key not in parent:
                    raise ValidationError(f"Overlay {overlay_id} patch #{idx}: replace target missing at {path}")
                parent[key] = val
            elif isinstance(parent, list):
                pos = int(key)
                if pos < 0 or pos >= len(parent):
                    raise ValidationError(f"Overlay {overlay_id} patch #{idx}: index out of range at {path}")
                parent[pos] = val
            else:
                raise ValidationError(f"Overlay {overlay_id} patch #{idx}: cannot replace at {path}")
        elif op == "remove":
            if isinstance(parent, dict):
                if key not in parent:
                    raise ValidationError(f"Overlay {overlay_id} patch #{idx}: remove target missing at {path}")
                del parent[key]
            elif isinstance(parent, list):
                pos = int(key)
                if pos < 0 or pos >= len(parent):
                    raise ValidationError(f"Overlay {overlay_id} patch #{idx}: index out of range at {path}")
                del parent[pos]
            else:
                raise ValidationError(f"Overlay {overlay_id} patch #{idx}: cannot remove at {path}")
        elif op == "test":
            actual = parent.get(key) if isinstance(parent, dict) else parent[int(key)]
            if actual != op_obj.get("value"):
                raise ValidationError(f"Overlay {overlay_id} patch #{idx}: test failed at {path} (got {actual!r})")
        else:
            raise ValidationError(f"Overlay {overlay_id} patch #{idx}: unsupported op {op!r}")
    return out


def apply_overlays(
    base_doc: dict[str, Any],
    overlays: dict[str, dict[str, Any]],
    selected_ids: list[str],
) -> dict[str, Any]:
    """Validate conflicts and apply selected overlays in order."""
    chosen = set(selected_ids)
    for oid in selected_ids:
        if oid not in overlays:
            raise ValidationError(f"Unknown overlay: {oid!r}")
        for conflict in overlays[oid].get("conflicts_with", []):
            if conflict in chosen:
                raise ValidationError(f"Overlay {oid!r} conflicts with {conflict!r}")
    doc = copy.deepcopy(base_doc)
    for oid in selected_ids:
        doc = apply_json_patch(doc, overlays[oid].get("patches", []), overlay_id=oid)
    return doc
