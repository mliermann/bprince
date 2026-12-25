"""Safe expression parser (string -> canonical JSON AST) and pure evaluator (zero eval/exec)."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable

from .state import Entity, WorldState
from .tables import lookup_table, lookup_table_2d
from .topology import BaseTopology
from .types import ValidationError, safe_format_template, to_decimal

# ---------------------------------------------------------------------------
# Tokenizer & Recursive-Descent Parser
# ---------------------------------------------------------------------------

_TOKEN_SPEC = [
    ("WS", r"\s+"),
    ("NUMBER", r"\d+\.\d+|\d+"),
    ("STRING", r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\''),
    ("OP2", r"==|!=|<=|>=|//"),
    ("OP1", r"[+\-*/%<>(),.\[\]{}:?]"),
    ("VAR_DOLLAR", r"\$[A-Za-z_][A-Za-z0-9_]*"),
    ("IDENT", r"[A-Za-z_][A-Za-z0-9_]*"),
]
_TOKEN_RE = re.compile("|".join(f"(?P<{name}>{pat})" for name, pat in _TOKEN_SPEC))


@dataclass(frozen=True)
class _Tok:
    kind: str
    value: str
    pos: int


def _tokenize(src: str) -> list[_Tok]:
    tokens: list[_Tok] = []
    pos = 0
    while pos < len(src):
        m = _TOKEN_RE.match(src, pos)
        if not m:
            raise ValidationError(f"Unexpected character {src[pos]!r} at position {pos} in expression {src!r}")
        kind = m.lastgroup or ""
        val = m.group()
        pos = m.end()
        if kind != "WS":
            tokens.append(_Tok(kind, val, m.start()))
    return tokens


class _ExprParser:
    def __init__(self, tokens: list[_Tok], raw: str) -> None:
        self.tokens = tokens
        self.raw = raw
        self.pos = 0

    def peek(self, offset: int = 0) -> _Tok | None:
        idx = self.pos + offset
        return self.tokens[idx] if 0 <= idx < len(self.tokens) else None

    def consume(self) -> _Tok:
        tok = self.peek()
        if tok is None:
            raise ValidationError(f"Unexpected end of expression: {self.raw!r}")
        self.pos += 1
        return tok

    def match(self, value: str) -> bool:
        tok = self.peek()
        if tok and tok.value == value:
            self.pos += 1
            return True
        return False

    def expect(self, value: str) -> _Tok:
        tok = self.peek()
        if not tok or tok.value != value:
            got = tok.value if tok else "EOF"
            raise ValidationError(f"Expected {value!r} but got {got!r} in expression {self.raw!r}")
        self.pos += 1
        return tok

    def parse(self) -> Any:
        if not self.tokens:
            raise ValidationError("Empty expression")
        node = self.parse_ternary()
        if self.pos < len(self.tokens):
            raise ValidationError(f"Unexpected token {self.tokens[self.pos].value!r} in expression {self.raw!r}")
        return node

    def parse_ternary(self) -> Any:
        cond = self.parse_or()
        if self.match("?"):
            then_expr = self.parse_ternary()
            self.expect(":")
            else_expr = self.parse_ternary()
            return {"if": cond, "then": then_expr, "else": else_expr}
        return cond

    def parse_or(self) -> Any:
        left = self.parse_and()
        while self.peek() and self.peek().kind == "IDENT" and self.peek().value == "or":  # type: ignore[union-attr]
            self.consume()
            right = self.parse_and()
            left = {"op": "or", "left": left, "right": right}
        return left

    def parse_and(self) -> Any:
        left = self.parse_not()
        while self.peek() and self.peek().kind == "IDENT" and self.peek().value == "and":  # type: ignore[union-attr]
            self.consume()
            right = self.parse_not()
            left = {"op": "and", "left": left, "right": right}
        return left

    def parse_not(self) -> Any:
        tok = self.peek()
        if tok and tok.kind == "IDENT" and tok.value == "not":
            self.consume()
            return {"op": "not", "arg": self.parse_not()}
        return self.parse_compare()

    def parse_compare(self) -> Any:
        left = self.parse_add()
        while True:
            tok = self.peek()
            if not tok:
                break
            if tok.value in ("==", "!=", "<", "<=", ">", ">="):
                op = self.consume().value
                left = {"op": op, "left": left, "right": self.parse_add()}
            elif tok.kind == "IDENT" and tok.value == "in":
                self.consume()
                left = {"op": "in", "left": left, "right": self.parse_add()}
            elif tok.kind == "IDENT" and tok.value == "not" and self.peek(1) and self.peek(1).value == "in":  # type: ignore[union-attr]
                self.consume()
                self.consume()
                left = {"op": "not", "arg": {"op": "in", "left": left, "right": self.parse_add()}}
            else:
                break
        return left

    def parse_add(self) -> Any:
        left = self.parse_mul()
        while self.peek() and self.peek().value in ("+", "-"):  # type: ignore[union-attr]
            op = self.consume().value
            left = {"op": op, "left": left, "right": self.parse_mul()}
        return left

    def parse_mul(self) -> Any:
        left = self.parse_unary()
        while self.peek() and self.peek().value in ("*", "/", "//", "%"):  # type: ignore[union-attr]
            op = self.consume().value
            left = {"op": op, "left": left, "right": self.parse_unary()}
        return left

    def parse_unary(self) -> Any:
        tok = self.peek()
        if tok and tok.value == "-":
            self.consume()
            return {"op": "neg", "arg": self.parse_unary()}
        if tok and tok.value == "+":
            self.consume()
            return self.parse_unary()
        return self.parse_postfix()

    def parse_postfix(self) -> Any:
        node = self.parse_primary()
        while True:
            if self.match("."):
                tok = self.consume()
                if tok.kind not in ("IDENT", "NUMBER"):
                    raise ValidationError(f"Expected field name after '.' in {self.raw!r}, got {tok.value!r}")
                node = {"get": [node, tok.value]}
            elif self.match("["):
                idx_expr = self.parse_ternary()
                self.expect("]")
                node = {"get": [node, idx_expr]}
            else:
                break
        return node

    def parse_primary(self) -> Any:
        tok = self.consume()
        if tok.kind == "NUMBER":
            if "." in tok.value:
                return {"$decimal": tok.value}
            return int(tok.value)
        if tok.kind == "STRING":
            raw_s = tok.value[1:-1]
            return bytes(raw_s, "utf-8").decode("unicode_escape")
        if tok.kind == "VAR_DOLLAR":
            return {"var": tok.value[1:]}
        if tok.value == "(":
            expr = self.parse_ternary()
            self.expect(")")
            return expr
        if tok.value == "[":
            items: list[Any] = []
            if not self.match("]"):
                while True:
                    items.append(self.parse_ternary())
                    if self.match(","):
                        if self.peek() and self.peek().value == "]":  # type: ignore[union-attr]
                            self.consume()
                            break
                        continue
                    self.expect("]")
                    break
            return {"list": items}
        if tok.value == "{":
            pairs: dict[str, Any] = {}
            if not self.match("}"):
                while True:
                    k_tok = self.consume()
                    if k_tok.kind == "STRING":
                        key = bytes(k_tok.value[1:-1], "utf-8").decode("unicode_escape")
                    elif k_tok.kind == "IDENT":
                        key = k_tok.value
                    else:
                        raise ValidationError(f"Expected map key in {self.raw!r}, got {k_tok.value!r}")
                    self.expect(":")
                    pairs[key] = self.parse_ternary()
                    if self.match(","):
                        if self.peek() and self.peek().value == "}":  # type: ignore[union-attr]
                            self.consume()
                            break
                        continue
                    self.expect("}")
                    break
            return {"map": pairs}
        if tok.kind == "IDENT":
            if tok.value in ("true", "True"):
                return True
            if tok.value in ("false", "False"):
                return False
            if tok.value in ("null", "None"):
                return None
            # Function call?
            if self.match("("):
                args: list[Any] = []
                if not self.match(")"):
                    while True:
                        args.append(self.parse_ternary())
                        if self.match(","):
                            continue
                        self.expect(")")
                        break
                return {"fn": tok.value, "args": args}
            return {"var": tok.value}
        raise ValidationError(f"Unexpected token {tok.value!r} in expression {self.raw!r}")


def parse_expr(source: Any) -> Any:
    """Compile a string expression (or pass through an existing AST/literal) into canonical JSON AST."""
    if isinstance(source, str):
        return _ExprParser(_tokenize(source), source).parse()
    return source


# ---------------------------------------------------------------------------
# Pure Side-Effect-Free AST Evaluator
# ---------------------------------------------------------------------------

@dataclass
class EvalContext:
    state: WorldState
    topology: BaseTopology
    tables: dict[str, dict[str, Any]]
    locales: dict[str, str]
    locals: dict[str, Any]
    event: dict[str, Any] | None = None
    self_entity: Entity | None = None


def _entity_from_ref(state: WorldState, ref: Any) -> Entity | None:
    if isinstance(ref, Entity):
        return ref
    if isinstance(ref, str):
        return state.entities.get(ref)
    if isinstance(ref, dict) and "id" in ref and isinstance(ref["id"], str):
        return state.entities.get(ref["id"])
    return None


def _safe_get(obj: Any, key: Any, state: WorldState) -> Any:
    if obj is None:
        return None
    if isinstance(obj, Entity):
        k = str(key)
        if k == "id":
            return obj.id
        if k == "archetype":
            return obj.archetype
        if k == "owner_seat":
            return obj.owner_seat
        if k == "owner_id":
            return obj.data.get("owner_id")
        if k == "zone_id":
            return obj.zone_id
        if k == "location_id":
            return obj.location_id
        if k == "stats":
            return obj.stats
        if k == "tags":
            return sorted(obj.tags)
        if k == "data":
            return obj.data
        if k == "children":
            return list(obj.children)
        if k in obj.stats:
            return obj.stats[k]
        return obj.data.get(k)
    if isinstance(obj, dict):
        return obj.get(key if key in obj else str(key))
    if isinstance(obj, (list, tuple)) and isinstance(key, int):
        return obj[key] if 0 <= key < len(obj) else None
    if isinstance(obj, str):
        # Allow dotted access on entity IDs directly!
        ent = state.entities.get(obj)
        if ent is not None:
            return _safe_get(ent, key, state)
    return None


def _numeric_binop(op: str, left: Any, right: Any) -> Any:
    if op == "+" and (isinstance(left, str) or isinstance(right, str)):
        return f"{left}{right}"
    if op == "+" and isinstance(left, list) and isinstance(right, list):
        return left + right
    if isinstance(left, Decimal) or isinstance(right, Decimal):
        ld, rd = to_decimal(left), to_decimal(right)
        if op == "+":
            return ld + rd
        if op == "-":
            return ld - rd
        if op == "*":
            return ld * rd
        if op == "/":
            return Decimal(0) if rd == 0 else (ld / rd)
        if op == "//":
            return 0 if rd == 0 else int(ld // rd)
        if op == "%":
            return Decimal(0) if rd == 0 else (ld % rd)
    if op == "+":
        return left + right
    if op == "-":
        return left - right
    if op == "*":
        return left * right
    if op == "/":
        return 0 if right == 0 else left / right
    if op == "//":
        return 0 if right == 0 else left // right
    if op == "%":
        return 0 if right == 0 else left % right
    raise ValidationError(f"Unsupported binary arithmetic operator {op!r}")


def _call_builtin(name: str, args: list[Any], ctx: EvalContext) -> Any:
    state = ctx.state
    fns: dict[str, Callable[..., Any]] = {
        "min": lambda *a: min(a[0]) if len(a) == 1 and isinstance(a[0], list) else min(a),
        "max": lambda *a: max(a[0]) if len(a) == 1 and isinstance(a[0], list) else max(a),
        "clamp": lambda x, lo, hi: max(lo, min(hi, x)),
        "ceil": lambda x: int(math.ceil(float(x))),
        "floor": lambda x: int(math.floor(float(x))),
        "round": lambda x, n=0: round(x, int(n)),
        "abs": abs,
        "int": lambda x: int(x),
        "bool": lambda x: bool(x),
        "str": lambda x: str(x),
        "decimal": lambda x: to_decimal(x),
        "len": len,
        "sum": sum,
        "any": any,
        "all": all,
        "first": lambda xs: xs[0] if xs else None,
        "contains": lambda container, item: item in container if container is not None else False,
        "keys": lambda d: list(d.keys()) if isinstance(d, dict) else [],
        "values": lambda d: list(d.values()) if isinstance(d, dict) else [],
        "get": lambda d, k, default=None: _builtin_get(state, d, k, default),
        "id_of": lambda x: x.id if isinstance(x, Entity) else (str(x) if x is not None else None),
        "filter_tag": lambda ents, tag: [e for e in (ents or []) if _builtin_has_tag(state, ctx, e, str(tag))],
        "count_tag": lambda ents, tag: sum(1 for e in (ents or []) if _builtin_has_tag(state, ctx, e, str(tag))),
        "sort_by": lambda items, key, desc=False: sorted(list(items or []), key=lambda item: _sort_key_val(state, item, str(key)), reverse=bool(desc)),
        "slice": lambda xs, a, b=None: (xs[int(a) : int(b) if b is not None else None] if isinstance(xs, str) else list(xs)[int(a) : int(b) if b is not None else None]) if xs is not None else [],
        "join": lambda sep, xs: str(sep).join(str(x) for x in (xs or [])),
        "range": lambda *a: _safe_range(*a),
        "concat": lambda *xs: [item for seq in xs if seq for item in seq],
        "find_by_id": lambda eid: state.entities.get(str(eid)),
        "entities": lambda tag_or_zone: _builtin_entities(state, str(tag_or_zone)),
        "zone_items": lambda zid: [state.entities[e] for e in state.zones[str(zid)].entity_ids if e in state.entities] if str(zid) in state.zones else [],
        "has_tag": lambda target, tag: _builtin_has_tag(state, ctx, target, str(tag)),
        "stat": lambda ent, key, default=0: _builtin_stat(state, ent, str(key), default),
        "node": lambda nid: (n.to_dict() if (n := ctx.topology.get_node(str(nid))) else None),
        "node_has_tag": lambda nid, tag: (str(tag) in n.tags) if (n := ctx.topology.get_node(str(nid))) else False,
        "nodes_with_tag": lambda tag: [nid for nid, nd in ctx.topology.nodes.items() if str(tag) in nd.tags],
        "neighbors": lambda nid, edge_tag=None: ctx.topology.neighbors(str(nid), str(edge_tag) if edge_tag else None),
        "distance": lambda a, b: ctx.topology.distance(str(a), str(b)),
        "edge_exists": lambda a, b: (str(a), str(b)) in ctx.topology.edges,
        "edge_attr": lambda a, b, key, default=None: ctx.topology.edge_attr(str(a), str(b), str(key), default),
        "bfs_nearest": lambda nid, tag, max_dist=50: ctx.topology.bfs_nearest(str(nid), lambda n: str(tag) in n.tags or n.terrain == str(tag), int(max_dist)),
        "lookup": lambda tid, key, clamp=False: lookup_table(ctx.tables[str(tid)], key, clamp_override=bool(clamp)),
        "lookup2d": lambda tid, row, col: lookup_table_2d(ctx.tables[str(tid)], row, col),
        "table_has": lambda tid, key: _builtin_table_has(ctx.tables, str(tid), key),
        "locale_has": lambda key: str(key) in ctx.locales,
        "format_num": lambda n: format(n.normalize(), "f") if isinstance(n, Decimal) and n != 0 else ("0" if isinstance(n, Decimal) else str(n)),
        "t": lambda key, params=None: safe_format_template(ctx.locales.get(str(key), str(key)), params if isinstance(params, dict) else None),
    }
    if name not in fns:
        raise ValidationError(f"Unknown builtin function: {name!r}")
    return fns[name](*args)


def _builtin_get(state: WorldState, obj: Any, key: Any, default: Any) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, obj.get(str(key), default))
    val = _safe_get(obj, key, state)
    return default if val is None else val


def _sort_key_val(state: WorldState, item: Any, key: str) -> Any:
    v = _safe_get(item, key, state)
    return (0, v) if isinstance(v, (int, float, Decimal)) else (1, str(v or ""))


def _safe_range(*args: Any) -> list[int]:
    if len(args) == 1:
        r = list(range(int(args[0])))
    elif len(args) == 2:
        r = list(range(int(args[0]), int(args[1])))
    elif len(args) == 3:
        r = list(range(int(args[0]), int(args[1]), int(args[2])))
    else:
        raise ValidationError("range() takes 1 to 3 arguments")
    if len(r) > 500:
        raise ValidationError("range() exceeded max 500 items")
    return r


def _builtin_table_has(tables: dict[str, dict[str, Any]], tid: str, key: Any) -> bool:
    tbl = tables.get(tid)
    if not tbl:
        return False
    entries = tbl.get("entries", {})
    if isinstance(entries, dict):
        return str(key) in entries
    return False


def _builtin_entities(state: WorldState, tag_or_zone: str) -> list[Entity]:
    if tag_or_zone in state.zones:
        return [state.entities[eid] for eid in state.zones[tag_or_zone].entity_ids if eid in state.entities]
    return [e for e in state.entities.values() if tag_or_zone in e.tags or e.archetype == tag_or_zone]


def _builtin_has_tag(state: WorldState, ctx: EvalContext, target: Any, tag: str) -> bool:
    ent = _entity_from_ref(state, target)
    if ent is not None:
        return tag in ent.tags
    if isinstance(target, str):
        node = ctx.topology.get_node(target)
        if node is not None:
            return tag in node.tags
        if target in state.seats:
            return tag in state.seats[target].tags
    if isinstance(target, dict) and "tags" in target:
        return tag in target["tags"]
    return False


def _builtin_stat(state: WorldState, target: Any, key: str, default: Any) -> Any:
    ent = _entity_from_ref(state, target)
    if ent is None:
        return default
    return ent.stats.get(key, default)


def _resolve_var(name: str, ctx: EvalContext) -> Any:
    if name == "event" and ctx.event is not None:
        return ctx.event
    if name == "self" and ctx.self_entity is not None:
        return ctx.self_entity
    if name == "globals":
        return ctx.state.globals
    if name == "seat":
        s = ctx.state.seats.get(ctx.state.active_seat)
        return {"id": s.id, "kind": s.kind, "resources": s.resources, "tags": sorted(s.tags)} if s else None
    if name == "turn":
        return ctx.state.turn
    if name == "phase":
        return ctx.state.phase
    if name == "active_seat":
        return ctx.state.active_seat
    if name in ctx.locals:
        return ctx.locals[name]
    seat = ctx.state.seats.get(ctx.state.active_seat)
    if seat and name in seat.resources:
        return seat.resources[name]
    if name in ctx.state.globals:
        return ctx.state.globals[name]
    if name in ctx.state.entities:
        return ctx.state.entities[name]
    return None


def eval_expr(node: Any, ctx: EvalContext) -> Any:
    """Evaluate a canonical JSON AST node (or literal) safely with zero code execution."""
    if isinstance(node, (int, float, bool, Decimal)) or node is None:
        return node
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return [eval_expr(x, ctx) for x in node]
    if isinstance(node, dict):
        if len(node) == 1 and "$decimal" in node:
            return to_decimal(node["$decimal"])
        if "var" in node and len(node) == 1:
            return _resolve_var(str(node["var"]), ctx)
        if "list" in node and len(node) == 1:
            return [eval_expr(x, ctx) for x in node["list"]]
        if "map" in node and len(node) == 1:
            return {k: eval_expr(v, ctx) for k, v in node["map"].items()}
        if "get" in node and len(node) == 1:
            target_ast, key_ast = node["get"]
            target = eval_expr(target_ast, ctx)
            key = key_ast if isinstance(key_ast, str) else eval_expr(key_ast, ctx)
            return _safe_get(target, key, ctx.state)
        if "if" in node:
            cond = eval_expr(node["if"], ctx)
            return eval_expr(node["then"] if cond else node.get("else"), ctx)
        if "fn" in node:
            args = [eval_expr(a, ctx) for a in node.get("args", [])]
            return _call_builtin(str(node["fn"]), args, ctx)
        if "op" in node:
            op = str(node["op"])
            if op == "not":
                return not bool(eval_expr(node["arg"], ctx))
            if op == "neg":
                val = eval_expr(node["arg"], ctx)
                return -val
            if op == "abs":
                return abs(eval_expr(node["arg"], ctx))
            if op == "ceil":
                return int(math.ceil(float(eval_expr(node["arg"], ctx))))
            if op == "floor":
                return int(math.floor(float(eval_expr(node["arg"], ctx))))
            if op == "and":
                left = eval_expr(node["left"], ctx)
                return bool(left) and bool(eval_expr(node["right"], ctx))
            if op == "or":
                left = eval_expr(node["left"], ctx)
                return bool(left) or bool(eval_expr(node["right"], ctx))
            left = eval_expr(node["left"], ctx)
            right = eval_expr(node["right"], ctx)
            if op == "==":
                return left == right
            if op == "!=":
                return left != right
            if op == "<":
                return left < right
            if op == "<=":
                return left <= right
            if op == ">":
                return left > right
            if op == ">=":
                return left >= right
            if op == "in":
                return left in right if right is not None else False
            return _numeric_binop(op, left, right)
        # Plain JSON dict literal (already decoded)
        return {k: eval_expr(v, ctx) for k, v in node.items()}
    return node
