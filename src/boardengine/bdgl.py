"""Compiler for the .bdgl text authoring DSL into canonical boardengine JSON IR."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .expr import parse_expr
from .types import BDGLSyntaxError


@dataclass
class _Line:
    num: int
    indent: int
    text: str


_HEADER_PROC = re.compile(r"^proc\s+([A-Za-z_][A-Za-z0-9_.]*)\s*\(([^)]*)\)\s*:$")
_HEADER_PHASE = re.compile(r"^phase\s+([A-Za-z_][A-Za-z0-9_.]*)\s*:$")
_HEADER_HOOK = re.compile(
    r"^hook\s+([A-Za-z_][A-Za-z0-9_.]*)"
    r"(?:\s+priority\s+(-?\d+))?"
    r"(?:\s+when\s+(.+?))?"
    r"(?:\s+(once))?\s*:$"
)
_STRING_LIT = r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\''


def _unquote(tok: str) -> str:
    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ('"', "'"):
        return bytes(tok[1:-1], "utf-8").decode("unicode_escape")
    return tok


def _strip_comment(line: str) -> str:
    in_quote: str | None = None
    escaped = False
    for i, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_quote:
            escaped = True
            continue
        if ch in ('"', "'"):
            if in_quote is None:
                in_quote = ch
            elif in_quote == ch:
                in_quote = None
        elif ch == "#" and in_quote is None:
            return line[:i]
    return line


def _split_top_level_commas(text: str) -> list[str]:
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    in_quote: str | None = None
    escaped = False
    for ch in text:
        if escaped:
            cur.append(ch)
            escaped = False
            continue
        if ch == "\\" and in_quote:
            cur.append(ch)
            escaped = True
            continue
        if ch in ('"', "'"):
            if in_quote is None:
                in_quote = ch
            elif in_quote == ch:
                in_quote = None
            cur.append(ch)
            continue
        if in_quote is None:
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
            elif ch == "," and depth == 0:
                piece = "".join(cur).strip()
                if piece:
                    parts.append(piece)
                cur = []
                continue
        cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        parts.append(tail)
    return parts


class _BDGLCompiler:
    def __init__(self, text: str, source: str = "<bdgl>") -> None:
        self.source = source
        self.lines: list[_Line] = []
        for idx, raw in enumerate(text.splitlines(), start=1):
            stripped = _strip_comment(raw).rstrip()
            if not stripped.strip():
                continue
            indent = len(stripped) - len(stripped.lstrip(" "))
            if "\t" in stripped[:indent]:
                raise BDGLSyntaxError("Tabs are not allowed in indentation; use spaces", idx, source)
            self.lines.append(_Line(idx, indent, stripped.strip()))
        self.pos = 0

    def _compile_expr(self, expr_str: str, line_num: int) -> Any:
        try:
            return parse_expr(expr_str.strip())
        except Exception as exc:
            raise BDGLSyntaxError(str(exc), line_num, self.source) from exc

    def _peek(self) -> _Line | None:
        return self.lines[self.pos] if self.pos < len(self.lines) else None

    def _consume(self) -> _Line:
        ln = self.lines[self.pos]
        self.pos += 1
        return ln

    def compile(self) -> dict[str, Any]:
        procs: dict[str, dict[str, Any]] = {}
        phases: dict[str, dict[str, Any]] = {}
        hooks: list[dict[str, Any]] = []

        while (ln := self._peek()) is not None:
            if ln.indent != 0:
                raise BDGLSyntaxError("Top-level declarations must start at column 0", ln.num, self.source)
            self._consume()
            if m := _HEADER_PROC.match(ln.text):
                name = m.group(1)
                params = [p.strip() for p in m.group(2).split(",") if p.strip()]
                body = self._parse_block(min_indent=1, parent_line=ln.num)
                procs[name] = {"id": name, "params": params, "do": body}
            elif m := _HEADER_PHASE.match(ln.text):
                name = m.group(1)
                body = self._parse_block(min_indent=1, parent_line=ln.num)
                phases[name] = {"id": name, "do": body}
            elif m := _HEADER_HOOK.match(ln.text):
                event_name = m.group(1)
                priority = int(m.group(2)) if m.group(2) is not None else 0
                when_raw = m.group(3)
                once = bool(m.group(4))
                body = self._parse_block(min_indent=1, parent_line=ln.num)
                hooks.append(
                    {
                        "id": f"hook_{event_name}_{ln.num}",
                        "on": event_name,
                        "priority": priority,
                        "when": self._compile_expr(when_raw, ln.num) if when_raw else True,
                        "once_per_event": once,
                        "do": body,
                    }
                )
            else:
                raise BDGLSyntaxError(f"Unrecognized top-level declaration: {ln.text!r}", ln.num, self.source)

        return {"procs": procs, "phases": phases, "hooks": hooks}

    def _parse_block(self, min_indent: int, parent_line: int) -> list[dict[str, Any]]:
        nxt = self._peek()
        if nxt is None or nxt.indent < min_indent:
            raise BDGLSyntaxError("Expected indented block", parent_line, self.source)
        block_indent = nxt.indent
        ops: list[dict[str, Any]] = []
        while (ln := self._peek()) is not None:
            if ln.indent < block_indent:
                break
            if ln.indent > block_indent:
                raise BDGLSyntaxError(f"Unexpected indentation ({ln.indent} spaces; expected {block_indent})", ln.num, self.source)
            ops.append(self._parse_stmt(block_indent))
        return ops

    def _parse_stmt(self, indent: int) -> dict[str, Any]:
        ln = self._consume()
        t = ln.text

        # if / else
        if t.startswith("if ") and t.endswith(":"):
            cond = self._compile_expr(t[3:-1], ln.num)
            then_ops = self._parse_block(indent + 1, ln.num)
            else_ops: list[dict[str, Any]] = []
            nxt = self._peek()
            if nxt and nxt.indent == indent and nxt.text == "else:":
                else_ln = self._consume()
                else_ops = self._parse_block(indent + 1, else_ln.num)
            return {"if": {"cond": cond, "then": then_ops, "else": else_ops}}

        # match expr:
        if t.startswith("match ") and t.endswith(":"):
            expr_ast = self._compile_expr(t[6:-1], ln.num)
            nxt = self._peek()
            if nxt is None or nxt.indent <= indent:
                raise BDGLSyntaxError("Expected indented case block under match", ln.num, self.source)
            case_indent = nxt.indent
            cases: dict[str, list[dict[str, Any]]] = {}
            while (cln := self._peek()) is not None and cln.indent == case_indent:
                self._consume()
                if not cln.text.endswith(":"):
                    raise BDGLSyntaxError(f"Match case must end with ':': {cln.text!r}", cln.num, self.source)
                pat = _unquote(cln.text[:-1].strip())
                cases[pat] = self._parse_block(case_indent + 1, cln.num)
            return {"match": {"expr": expr_ast, "cases": cases}}

        # for var in expr:
        if m := re.match(r"^for\s+([A-Za-z_][A-Za-z0-9_]*)\s+in\s+(.+):$", t):
            body = self._parse_block(indent + 1, ln.num)
            return {"for_each": {"var": m.group(1), "in": self._compile_expr(m.group(2), ln.num), "do": body}}

        # while cond [max N]:
        if m := re.match(r"^while\s+(.+?)(?:\s+max\s+(\d+))?\s*:$", t):
            body = self._parse_block(indent + 1, ln.num)
            return {
                "while": {
                    "cond": self._compile_expr(m.group(1), ln.num),
                    "max_iters": int(m.group(2)) if m.group(2) else 256,
                    "do": body,
                }
            }

        # prompt_choice into var [ref "..."] title "..." text "...":
        if m := re.match(
            r"^prompt_choice\s+into\s+([A-Za-z_][A-Za-z0-9_]*)"
            r"(?:\s+ref\s+(" + _STRING_LIT + r"))?"
            r"\s+title\s+(" + _STRING_LIT + r")"
            r"\s+text\s+(" + _STRING_LIT + r")\s*:$",
            t,
        ):
            var_name = m.group(1)
            ref_id = _unquote(m.group(2)) if m.group(2) else None
            title_key = _unquote(m.group(3))
            text_key = _unquote(m.group(4))
            nxt = self._peek()
            if nxt is None or nxt.indent <= indent:
                raise BDGLSyntaxError("Expected indented 'option' lines under prompt_choice", ln.num, self.source)
            opt_indent = nxt.indent
            options: list[dict[str, Any]] = []
            while (oln := self._peek()) is not None and oln.indent == opt_indent:
                self._consume()
                om = re.match(
                    r"^option\s+(" + _STRING_LIT + r")\s+label\s+(" + _STRING_LIT + r")(?:\s+when\s+(.+))?$",
                    oln.text,
                )
                if not om:
                    raise BDGLSyntaxError(f"Invalid option syntax: {oln.text!r}", oln.num, self.source)
                opt_obj: dict[str, Any] = {
                    "id": _unquote(om.group(1)),
                    "label_key": _unquote(om.group(2)),
                }
                if om.group(3):
                    opt_obj["when"] = self._compile_expr(om.group(3), oln.num)
                options.append(opt_obj)
            return {
                "prompt_choice": {
                    "into": var_name,
                    "ref": ref_id,
                    "title_key": title_key,
                    "text_key": text_key,
                    "options": options,
                }
            }

        # prompt_select_node into var [ref "..."] title "..." text "..." nodes <expr>
        if m := re.match(
            r"^prompt_select_node\s+into\s+([A-Za-z_][A-Za-z0-9_]*)"
            r"(?:\s+ref\s+(" + _STRING_LIT + r"))?"
            r"\s+title\s+(" + _STRING_LIT + r")"
            r"\s+text\s+(" + _STRING_LIT + r")"
            r"\s+nodes\s+(.+)$",
            t,
        ):
            return {
                "prompt_select_node": {
                    "into": m.group(1),
                    "ref": _unquote(m.group(2)) if m.group(2) else None,
                    "title_key": _unquote(m.group(3)),
                    "text_key": _unquote(m.group(4)),
                    "allowed_nodes": self._compile_expr(m.group(5), ln.num),
                }
            }

        # prompt_select_entity into var [ref "..."] title "..." text "..." candidates <expr>
        if m := re.match(
            r"^prompt_select_entity\s+into\s+([A-Za-z_][A-Za-z0-9_]*)"
            r"(?:\s+ref\s+(" + _STRING_LIT + r"))?"
            r"\s+title\s+(" + _STRING_LIT + r")"
            r"\s+text\s+(" + _STRING_LIT + r")"
            r"\s+candidates\s+(.+)$",
            t,
        ):
            return {
                "prompt_select_entity": {
                    "into": m.group(1),
                    "ref": _unquote(m.group(2)) if m.group(2) else None,
                    "title_key": _unquote(m.group(3)),
                    "text_key": _unquote(m.group(4)),
                    "candidates": self._compile_expr(m.group(5), ln.num),
                }
            }

        # prompt_amount into var [ref "..."] title "..." text "..." min <expr> max <expr>
        if m := re.match(
            r"^prompt_amount\s+into\s+([A-Za-z_][A-Za-z0-9_]*)"
            r"(?:\s+ref\s+(" + _STRING_LIT + r"))?"
            r"\s+title\s+(" + _STRING_LIT + r")"
            r"\s+text\s+(" + _STRING_LIT + r")"
            r"\s+min\s+(.+?)\s+max\s+(.+)$",
            t,
        ):
            return {
                "prompt_amount": {
                    "into": m.group(1),
                    "ref": _unquote(m.group(2)) if m.group(2) else None,
                    "title_key": _unquote(m.group(3)),
                    "text_key": _unquote(m.group(4)),
                    "min": self._compile_expr(m.group(5), ln.num),
                    "max": self._compile_expr(m.group(6), ln.num),
                }
            }

        # let name = expr
        if m := re.match(r"^let\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)$", t):
            return {"let": {"name": m.group(1), "value": self._compile_expr(m.group(2), ln.num)}}

        # set target = expr
        if m := re.match(r"^set\s+([A-Za-z_][A-Za-z0-9_.]*)\s*=\s*(.+)$", t):
            return {"set": {"target": m.group(1), "value": self._compile_expr(m.group(2), ln.num)}}

        # add target += expr
        if m := re.match(r"^add\s+([A-Za-z_][A-Za-z0-9_.]*)\s*\+=\s*(.+)$", t):
            return {"add": {"target": m.group(1), "value": self._compile_expr(m.group(2), ln.num)}}

        # add_tag / remove_tag target, "tag"
        if m := re.match(r"^(add_tag|remove_tag)\s+(.+?)\s*,\s*(.+)$", t):
            return {m.group(1): {"target": self._compile_expr(m.group(2), ln.num), "tag": self._compile_expr(m.group(3), ln.num)}}

        # roll 2d6 [+ mod] into var [reason "..."]
        if m := re.match(
            r"^roll\s+(\d+[dD]\d+)\s*(?:\+\s*(.+?))?\s+into\s+([A-Za-z_][A-Za-z0-9_]*)(?:\s+reason\s+(" + _STRING_LIT + r"))?$",
            t,
        ):
            payload: dict[str, Any] = {
                "dice": m.group(1).lower(),
                "into": m.group(3),
            }
            if m.group(2):
                payload["mod"] = self._compile_expr(m.group(2), ln.num)
            if m.group(4):
                payload["reason"] = _unquote(m.group(4))
            return {"roll": payload}

        # draw count from src to dst [into var]
        if m := re.match(r"^draw\s+(.+?)\s+from\s+(.+?)\s+to\s+(.+?)(?:\s+into\s+([A-Za-z_][A-Za-z0-9_]*))?$", t):
            payload = {
                "count": self._compile_expr(m.group(1), ln.num),
                "from": self._compile_expr(m.group(2), ln.num),
                "to": self._compile_expr(m.group(3), ln.num),
            }
            if m.group(4):
                payload["into"] = m.group(4)
            return {"draw": payload}

        # shuffle zone
        if m := re.match(r"^shuffle\s+(.+)$", t):
            return {"shuffle": {"zone": self._compile_expr(m.group(1), ln.num)}}

        # spawn archetype into zone [at node] [as var] [with {...}]
        if m := re.match(
            r"^spawn\s+([A-Za-z_][A-Za-z0-9_]*)\s+into\s+(.+?)"
            r"(?:\s+at\s+(.+?))?"
            r"(?:\s+as\s+([A-Za-z_][A-Za-z0-9_]*))?"
            r"(?:\s+with\s+(\{.+\}))?$",
            t,
        ):
            payload = {
                "archetype": m.group(1),
                "zone": self._compile_expr(m.group(2), ln.num),
            }
            if m.group(3):
                payload["location"] = self._compile_expr(m.group(3), ln.num)
            if m.group(4):
                payload["into"] = m.group(4)
            if m.group(5):
                payload["overrides"] = self._compile_expr(m.group(5), ln.num)
            return {"spawn": payload}

        # destroy entity_expr
        if m := re.match(r"^destroy\s+(.+)$", t):
            return {"destroy": {"entity": self._compile_expr(m.group(1), ln.num)}}

        # move entity_expr to node_expr
        if m := re.match(r"^move\s+(.+?)\s+to\s+(.+)$", t):
            return {"move_entity": {"entity": self._compile_expr(m.group(1), ln.num), "to": self._compile_expr(m.group(2), ln.num)}}

        # transfer entity_expr to zone_expr
        if m := re.match(r"^transfer\s+(.+?)\s+to\s+(.+)$", t):
            return {"transfer_zone": {"entity": self._compile_expr(m.group(1), ln.num), "to": self._compile_expr(m.group(2), ln.num)}}

        # schedule when proc_name [with {...}]
        if m := re.match(r"^schedule\s+(" + _STRING_LIT + r"|[A-Za-z_][A-Za-z0-9_:]*)\s+([A-Za-z_][A-Za-z0-9_.]*)(?:\s+with\s+(.+))?$", t):
            payload = {"when": _unquote(m.group(1)), "proc": m.group(2)}
            if m.group(3):
                payload["args"] = self._compile_expr(m.group(3), ln.num)
            return {"schedule": payload}

        # fire hook_name [with expr]
        if m := re.match(r"^fire\s+(" + _STRING_LIT + r"|[A-Za-z_][A-Za-z0-9_.]*)(?:\s+with\s+(.+))?$", t):
            payload = {"hook": _unquote(m.group(1))}
            if m.group(2):
                payload["event"] = self._compile_expr(m.group(2), ln.num)
            return {"fire_hook": payload}

        # call proc(arg=val, ...) [into var]
        if m := re.match(r"^call\s+([A-Za-z_][A-Za-z0-9_.]*)\s*\(([^)]*)\)(?:\s+into\s+([A-Za-z_][A-Za-z0-9_]*))?$", t):
            args_map: dict[str, Any] = {}
            raw_args = m.group(2).strip()
            if raw_args:
                for piece in _split_top_level_commas(raw_args):
                    if "=" not in piece:
                        raise BDGLSyntaxError(f"call arguments must be key=value pairs: {piece!r}", ln.num, self.source)
                    k, v = piece.split("=", 1)
                    args_map[k.strip()] = self._compile_expr(v, ln.num)
            payload = {"proc": m.group(1), "args": args_map}
            if m.group(3):
                payload["into"] = m.group(3)
            return {"call": payload}

        # return [expr]
        if t == "return":
            return {"return": {}}
        if t.startswith("return "):
            return {"return": {"value": self._compile_expr(t[7:], ln.num)}}

        # log category [ref "id"] "locale.key" [{params}]
        if m := re.match(
            r"^log\s+([A-Za-z_][A-Za-z0-9_]*)"
            r"(?:\s+ref\s+(" + _STRING_LIT + r"))?"
            r"\s+(" + _STRING_LIT + r")"
            r"(?:\s+(.+))?$",
            t,
        ):
            payload = {"category": m.group(1), "key": _unquote(m.group(3))}
            if m.group(2):
                payload["ref"] = _unquote(m.group(2))
            if m.group(4):
                payload["params"] = self._compile_expr(m.group(4), ln.num)
            return {"log": payload}

        # cue "sfx:name"
        if m := re.match(r"^cue\s+(" + _STRING_LIT + r")$", t):
            return {"cue": _unquote(m.group(1))}

        # end_game victory|defeat|draw [winner expr] [reason "key"]
        if m := re.match(
            r"^end_game\s+(victory|defeat|draw)(?:\s+winner\s+(.+?))?(?:\s+reason\s+(" + _STRING_LIT + r"))?$",
            t,
        ):
            payload = {"outcome": m.group(1)}
            if m.group(2):
                payload["winner"] = self._compile_expr(m.group(2), ln.num)
            if m.group(3):
                payload["reason_key"] = _unquote(m.group(3))
            return {"end_game": payload}

        raise BDGLSyntaxError(f"Unrecognized statement: {t!r}", ln.num, self.source)


def compile_bdgl(text: str, source: str = "<bdgl>") -> dict[str, Any]:
    """Compile .bdgl text source into canonical JSON IR dict."""
    return _BDGLCompiler(text, source=source).compile()
