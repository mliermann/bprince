"""Headless Rule VM interpreter with serialized call stack, priority Hook Bus, and gas guard."""

from __future__ import annotations

import copy
from typing import Any

from .expr import EvalContext, eval_expr
from .pack import CompiledPack
from .state import (
    Entity,
    Frame,
    Outcome,
    Prompt,
    PromptOption,
    ScheduledTrigger,
    WorldState,
    Zone,
)
from .tables import match_range_key
from .types import (
    GasLimitExceeded,
    HookDepthExceeded,
    StackDepthExceeded,
    ValidationError,
    decode_value,
    parse_dice_formula,
    safe_format_template,
    to_decimal,
)


def _safe_add(cur: Any, delta: Any) -> Any:
    from decimal import Decimal
    if isinstance(cur, Decimal) or isinstance(delta, Decimal):
        return to_decimal(cur) + to_decimal(delta)
    return cur + delta


class RuleVM:
    """Executes compiled JSON IR opcodes deterministically against WorldState."""

    def __init__(
        self,
        pack: CompiledPack,
        *,
        gas_budget: int = 10_000,
        max_stack_depth: int = 64,
        max_hook_depth: int = 8,
    ) -> None:
        self.pack = pack
        self.gas_budget = gas_budget
        self.max_stack_depth = max_stack_depth
        self.max_hook_depth = max_hook_depth

    def _ctx(
        self,
        state: WorldState,
        frame: Frame | None,
        *,
        event: dict[str, Any] | None = None,
        self_entity: Entity | None = None,
    ) -> EvalContext:
        return EvalContext(
            state=state,
            topology=self.pack.topology,
            tables=self.pack.tables,
            locales=self.pack.locales,
            locals=frame.locals if frame else {},
            event=event,
            self_entity=self_entity,
        )

    def _t(self, key: str | None, params: dict[str, Any] | None = None) -> str:
        if not key:
            return ""
        tpl = self.pack.locales.get(key, key)
        return safe_format_template(tpl, params)

    def _get_ops(self, frame: Frame) -> list[dict[str, Any]]:
        if frame.block_ops is not None:
            return frame.block_ops
        if frame.proc_id.startswith("phase:"):
            pname = frame.proc_id.split(":", 1)[1]
            return self.pack.phases[pname].get("do", [])
        return self.pack.procs[frame.proc_id].get("do", [])

    def _resolve_entity(self, state: WorldState, ref: Any) -> Entity | None:
        if isinstance(ref, Entity):
            return ref
        if isinstance(ref, str):
            return state.entities.get(ref)
        if isinstance(ref, dict) and isinstance(ref.get("id"), str):
            return state.entities.get(ref["id"])
        return None

    def _assign_nested(self, container: dict[str, Any], path: list[str], value: Any, *, add_mode: bool) -> None:
        cur: dict[str, Any] = container
        for seg in path[:-1]:
            nxt = cur.get(seg)
            if not isinstance(nxt, dict):
                nxt = {}
                cur[seg] = nxt
            cur = nxt
        leaf = path[-1]
        cur[leaf] = _safe_add(cur.get(leaf, 0), value) if add_mode else value

    def _assign_target(
        self,
        state: WorldState,
        frame: Frame,
        target: str,
        value: Any,
        *,
        add_mode: bool = False,
        event: dict[str, Any] | None = None,
        self_entity: EntityState | None = None,
    ) -> None:
        parts = target.split(".")
        root = parts[0]

        if root == "event" and event is not None and len(parts) >= 2:
            self._assign_nested(event, parts[1:], value, add_mode=add_mode)
            return

        if root == "turn" and len(parts) == 1:
            state.turn = int(_safe_add(state.turn, value) if add_mode else value)
            return

        if root == "phase" and len(parts) == 1:
            state.phase = str(value)
            return

        if root == "globals" and len(parts) >= 2:
            self._assign_nested(state.globals, parts[1:], value, add_mode=add_mode)
            return

        if root == "seat" and len(parts) >= 3 and parts[1] == "resources":
            seat = state.seats[state.active_seat]
            self._assign_nested(seat.resources, parts[2:], value, add_mode=add_mode)
            return

        # Entity mutation: <var_or_id>.stats.<k>, <var_or_id>.data.<k>, or <var_or_id>.<stat>
        ent_ref: Any = self_entity if root == "self" else frame.locals.get(root)
        if ent_ref is None and root in state.entities:
            ent_ref = state.entities[root]
        ent = self._resolve_entity(state, ent_ref)
        if ent is not None and len(parts) >= 2:
            if parts[1] == "stats" and len(parts) >= 3:
                self._assign_nested(ent.stats, parts[2:], value, add_mode=add_mode)
                return
            if parts[1] == "data" and len(parts) >= 3:
                self._assign_nested(ent.data, parts[2:], value, add_mode=add_mode)
                return
            if len(parts) == 2:
                k = parts[1]
                cur = ent.stats.get(k, 0)
                ent.stats[k] = _safe_add(cur, value) if add_mode else value
                return

        # Nested local dict fallback or scalar local variable
        if len(parts) >= 2 and isinstance(frame.locals.get(root), dict):
            self._assign_nested(frame.locals[root], parts[1:], value, add_mode=add_mode)
            return

        if len(parts) == 1:
            if add_mode:
                frame.locals[root] = _safe_add(frame.locals.get(root, 0), value)
            else:
                frame.locals[root] = value
            return

        raise ValidationError(f"Cannot assign to target {target!r}")

    def _set_dict_key(self, state: WorldState, frame: Frame, target: str, key: Any, value: Any, *, event: dict[str, Any] | None = None) -> None:
        ctx = self._ctx(state, frame, event=event)
        container = None
        if "." not in target and target in frame.locals and isinstance(frame.locals[target], dict):
            container = frame.locals[target]
        elif target == "globals":
            container = state.globals
        else:
            existing = eval_expr({"var": target.split(".")[0]} if "." not in target else self._path_to_ast(target), ctx)
            if isinstance(existing, dict):
                container = existing
            else:
                new_dict: dict[str, Any] = {}
                self._assign_target(state, frame, target, new_dict, event=event)
                container = new_dict
        container[str(key)] = value

    @staticmethod
    def _path_to_ast(target: str) -> Any:
        parts = target.split(".")
        node: Any = {"var": parts[0]}
        for seg in parts[1:]:
            node = {"get": [node, seg]}
        return node

    def _spawn_entity(self, state: WorldState, archetype_id: str, zone_id: str, location_id: str | None = None, overrides: dict[str, Any] | None = None) -> Entity:
        if archetype_id not in self.pack.archetypes:
            raise ValidationError(f"Unknown archetype: {archetype_id!r}")
        spec = self.pack.archetypes[archetype_id]
        eid = state.next_uid(archetype_id)
        stats = decode_value(copy.deepcopy(spec.get("stats", {})))
        data = decode_value(copy.deepcopy(spec.get("data", {})))
        tags = set(spec.get("tags", []))
        if overrides:
            overrides = decode_value(overrides)
            if "stats" in overrides and isinstance(overrides["stats"], dict):
                stats.update(overrides["stats"])
            if "data" in overrides and isinstance(overrides["data"], dict):
                data.update(overrides["data"])
            if "tags" in overrides:
                tags.update(overrides["tags"])
            for k, v in overrides.items():
                if k not in ("stats", "data", "tags"):
                    stats[k] = v

        ent = Entity(
            id=eid,
            archetype=archetype_id,
            owner_seat=state.active_seat,
            zone_id=zone_id,
            location_id=location_id,
            stats=stats,
            tags=tags,
            data=data,
            hooks=copy.deepcopy(spec.get("hooks", [])),
        )
        state.entities[eid] = ent
        if zone_id not in state.zones:
            state.zones[zone_id] = Zone(id=zone_id, kind="pool", visibility="public")
        state.zones[zone_id].entity_ids.append(eid)
        return ent

    def _transfer_zone(self, state: WorldState, ent: Entity, dst_zone_id: str) -> None:
        if ent.zone_id and ent.zone_id in state.zones:
            src_list = state.zones[ent.zone_id].entity_ids
            if ent.id in src_list:
                src_list.remove(ent.id)
        if dst_zone_id not in state.zones:
            state.zones[dst_zone_id] = Zone(id=dst_zone_id, kind="pool", visibility="public")
        state.zones[dst_zone_id].entity_ids.append(ent.id)
        ent.zone_id = dst_zone_id

    def _collect_hooks(self, state: WorldState, hook_name: str) -> list[tuple[int, dict[str, Any], Entity | None]]:
        matched: list[tuple[int, dict[str, Any], Entity | None]] = []
        for h in self.pack.hooks:
            if h.get("on") == hook_name:
                matched.append((int(h.get("priority", 0)), h, None))
        for ent in state.entities.values():
            for h in ent.hooks:
                if h.get("on") == hook_name:
                    matched.append((int(h.get("priority", 0)), h, ent))
        matched.sort(key=lambda pair: -pair[0])
        return matched

    def _fire_hook_sync(
        self,
        state: WorldState,
        hook_name: str,
        event: dict[str, Any],
        *,
        depth: int = 0,
    ) -> dict[str, Any]:
        """Run non-yielding priority-sorted hooks with depth & once_per_event loop guards (DP-11)."""
        if depth > self.max_hook_depth:
            raise HookDepthExceeded(f"Hook nesting exceeded max_hook_depth={self.max_hook_depth} on {hook_name!r}")
        gas = [0]
        event_token = event.get("_event_uid") or state.next_uid("evt")
        event["_event_uid"] = event_token

        for _prio, hook, owner_ent in self._collect_hooks(state, hook_name):
            once_key = f"{hook.get('id', hook_name)}:{owner_ent.id if owner_ent else 'global'}:{event_token}"
            if hook.get("once_per_event") and once_key in state._fired_once_keys:
                continue
            tmp_frame = Frame(proc_id=f"hook:{hook.get('id', hook_name)}", locals={})
            ctx = self._ctx(state, tmp_frame, event=event, self_entity=owner_ent)
            if not bool(eval_expr(hook.get("when", True), ctx)):
                continue
            if hook.get("once_per_event"):
                state._fired_once_keys.add(once_key)
            self._exec_sync_block(state, tmp_frame, hook.get("do", []), event=event, self_entity=owner_ent, gas=gas, hook_depth=depth + 1)
            if event.get("cancelled"):
                break
        return event

    def _exec_sync_block(
        self,
        state: WorldState,
        frame: Frame,
        ops: list[dict[str, Any]],
        *,
        event: dict[str, Any] | None,
        self_entity: Entity | None,
        gas: list[int],
        hook_depth: int,
    ) -> None:
        for stmt in ops:
            gas[0] += 1
            if gas[0] > self.gas_budget:
                raise GasLimitExceeded(f"VM gas limit ({self.gas_budget}) exceeded inside hook block")
            if state.outcome is not None:
                return
            op, body = next(iter(stmt.items()))
            ctx = self._ctx(state, frame, event=event, self_entity=self_entity)

            if op == "let":
                frame.locals[body["name"]] = eval_expr(body["value"], ctx)
            elif op == "set":
                self._assign_target(state, frame, body["target"], eval_expr(body["value"], ctx), event=event, self_entity=self_entity)
            elif op == "add":
                self._assign_target(state, frame, body["target"], eval_expr(body["value"], ctx), add_mode=True, event=event, self_entity=self_entity)
            elif op == "set_key":
                self._set_dict_key(
                    state,
                    frame,
                    str(body["target"]),
                    eval_expr(body["key"], ctx),
                    eval_expr(body["value"], ctx),
                    event=event,
                )
            elif op == "roll":
                count, sides, base_mod = parse_dice_formula(str(body["dice"]))
                extra_mod = int(eval_expr(body.get("mod", 0), ctx)) if "mod" in body else 0
                rec = state.rng.roll(count, sides, base_mod + extra_mod, reason=self._t(body.get("reason")))
                state.add_roll(rec)
                frame.locals[body["into"]] = rec.total
            elif op == "if":
                branch = body.get("then", []) if bool(eval_expr(body["cond"], ctx)) else body.get("else", [])
                self._exec_sync_block(state, frame, branch, event=event, self_entity=self_entity, gas=gas, hook_depth=hook_depth)
            elif op == "match":
                val = eval_expr(body["expr"], ctx)
                for pat, branch in body.get("cases", {}).items():
                    if match_range_key(pat, val):
                        self._exec_sync_block(state, frame, branch, event=event, self_entity=self_entity, gas=gas, hook_depth=hook_depth)
                        break
            elif op == "add_tag":
                ent = self._resolve_entity(state, eval_expr(body["target"], ctx))
                if ent is not None:
                    ent.tags.add(str(eval_expr(body["tag"], ctx)))
            elif op == "remove_tag":
                ent = self._resolve_entity(state, eval_expr(body["target"], ctx))
                if ent is not None:
                    ent.tags.discard(str(eval_expr(body["tag"], ctx)))
            elif op == "destroy":
                eid = eval_expr(body["entity"], ctx)
                ent = self._resolve_entity(state, eid)
                if ent is not None:
                    if ent.zone_id and ent.zone_id in state.zones and ent.id in state.zones[ent.zone_id].entity_ids:
                        state.zones[ent.zone_id].entity_ids.remove(ent.id)
                    state.entities.pop(ent.id, None)
            elif op == "fire_hook":
                sub_evt = eval_expr(body.get("event", {}), ctx)
                if not isinstance(sub_evt, dict):
                    sub_evt = {"value": sub_evt}
                self._fire_hook_sync(state, str(body["hook"]), sub_evt, depth=hook_depth)
            elif op == "log":
                params = eval_expr(body.get("params"), ctx) if "params" in body else None
                state.add_log(
                    self._t(body.get("key"), params if isinstance(params, dict) else None),
                    category=str(body.get("category", "info")),
                    ref_id=body.get("ref"),
                    locale_key=body.get("key"),
                )
            elif op == "cue":
                state.pending_cues.append(str(body))
            elif op == "end_game":
                winner = eval_expr(body["winner"], ctx) if "winner" in body else None
                state.outcome = Outcome(
                    status=str(body["outcome"]),
                    winner=str(winner) if winner is not None else None,
                    reason=self._t(body.get("reason_key")),
                    reason_key=body.get("reason_key"),
                )
                state.call_stack.clear()
                return
            else:
                raise ValidationError(f"Unsupported opcode {op!r} inside synchronous hook block")

    def _push_frame(self, state: WorldState, frame: Frame) -> None:
        if len(state.call_stack) >= self.max_stack_depth:
            raise StackDepthExceeded(f"Call stack exceeded max_stack_depth={self.max_stack_depth}")
        state.call_stack.append(frame)

    def _pop_and_return(self, state: WorldState, value: Any = None) -> None:
        finished = state.call_stack.pop()
        if state.call_stack and finished.return_to_parent:
            parent = state.call_stack[-1]
            if parent.awaiting_var:
                parent.locals[parent.awaiting_var] = value
                parent.awaiting_var = None

    def run_until_yield(self, state: WorldState) -> Prompt | None:
        """Advance VM execution until it yields a Prompt, finishes the game, or exhausts the stack."""
        gas = 0
        while state.call_stack and state.outcome is None:
            gas += 1
            if gas > self.gas_budget:
                raise GasLimitExceeded(f"VM exceeded gas budget of {self.gas_budget} instructions")

            frame = state.call_stack[-1]

            # Handle loop header checks on inline loop frames
            if frame.resume_mode == "for_loop" and frame.ip == 0:
                items = frame.loop_items or []
                if frame.loop_index >= len(items):
                    state.call_stack.pop()
                    continue
                if frame.loop_var:
                    frame.locals[frame.loop_var] = items[frame.loop_index]
                frame.loop_index += 1
            elif frame.resume_mode == "while_loop" and frame.ip == 0:
                ctx = self._ctx(state, frame)
                if frame.loop_index >= frame.loop_max_iters or not bool(eval_expr(frame.loop_cond, ctx)):
                    state.call_stack.pop()
                    continue
                frame.loop_index += 1

            ops = self._get_ops(frame)
            if frame.ip >= len(ops):
                if frame.resume_mode in ("for_loop", "while_loop"):
                    frame.ip = 0
                    continue
                self._pop_and_return(state, None)
                continue

            stmt = ops[frame.ip]
            frame.ip += 1
            op, body = next(iter(stmt.items()))
            ctx = self._ctx(state, frame)

            if op == "seq":
                child = Frame(proc_id=f"{frame.proc_id}#seq", block_ops=body, locals=frame.locals)
                self._push_frame(state, child)
            elif op == "let":
                frame.locals[body["name"]] = eval_expr(body["value"], ctx)
            elif op == "set":
                self._assign_target(state, frame, body["target"], eval_expr(body["value"], ctx))
            elif op == "add":
                self._assign_target(state, frame, body["target"], eval_expr(body["value"], ctx), add_mode=True)
            elif op == "set_key":
                self._set_dict_key(
                    state,
                    frame,
                    str(body["target"]),
                    eval_expr(body["key"], ctx),
                    eval_expr(body["value"], ctx),
                )
            elif op == "add_tag":
                ent = self._resolve_entity(state, eval_expr(body["target"], ctx))
                if ent is not None:
                    ent.tags.add(str(eval_expr(body["tag"], ctx)))
            elif op == "remove_tag":
                ent = self._resolve_entity(state, eval_expr(body["target"], ctx))
                if ent is not None:
                    ent.tags.discard(str(eval_expr(body["tag"], ctx)))
            elif op == "roll":
                count, sides, base_mod = parse_dice_formula(str(body["dice"]))
                extra_mod = int(eval_expr(body.get("mod", 0), ctx)) if "mod" in body else 0
                roll_evt = {"dice": body["dice"], "mod": base_mod + extra_mod}
                self._fire_hook_sync(state, "before_roll", roll_evt)
                rec = state.rng.roll(count, sides, int(roll_evt["mod"]), reason=self._t(body.get("reason")))
                state.add_roll(rec)
                after_evt = {"total": rec.total, "dice": list(rec.dice), "reason": rec.reason}
                self._fire_hook_sync(state, "after_roll", after_evt)
                frame.locals[body["into"]] = int(after_evt["total"])
            elif op == "draw":
                src_id = str(eval_expr(body["from"], ctx))
                dst_id = str(eval_expr(body["to"], ctx))
                count = int(eval_expr(body.get("count", 1), ctx))
                drawn: list[str] = []
                if src_id in state.zones:
                    src = state.zones[src_id]
                    if dst_id not in state.zones:
                        state.zones[dst_id] = Zone(id=dst_id, kind="hand", visibility="owner", owner_seat=state.active_seat)
                    for _ in range(max(0, count)):
                        if not src.entity_ids:
                            break
                        eid = src.entity_ids.pop(0)
                        state.zones[dst_id].entity_ids.append(eid)
                        if eid in state.entities:
                            state.entities[eid].zone_id = dst_id
                        drawn.append(eid)
                if body.get("into"):
                    frame.locals[body["into"]] = drawn if count != 1 else (drawn[0] if drawn else None)
            elif op == "shuffle":
                zid = str(eval_expr(body["zone"], ctx))
                if zid in state.zones:
                    state.zones[zid].entity_ids = state.rng.shuffle(state.zones[zid].entity_ids)
            elif op == "spawn":
                zone_id = str(eval_expr(body["zone"], ctx))
                loc = str(eval_expr(body["location"], ctx)) if body.get("location") is not None else None
                ov = eval_expr(body.get("overrides"), ctx) if body.get("overrides") is not None else None
                ent = self._spawn_entity(state, str(body["archetype"]), zone_id, loc, ov if isinstance(ov, dict) else None)
                if body.get("into"):
                    frame.locals[body["into"]] = ent.id
            elif op == "destroy":
                ent = self._resolve_entity(state, eval_expr(body["entity"], ctx))
                if ent is not None:
                    self._fire_hook_sync(state, "on_entity_destroyed", {"entity_id": ent.id})
                    if ent.zone_id and ent.zone_id in state.zones and ent.id in state.zones[ent.zone_id].entity_ids:
                        state.zones[ent.zone_id].entity_ids.remove(ent.id)
                    state.entities.pop(ent.id, None)
            elif op == "move_entity":
                ent = self._resolve_entity(state, eval_expr(body["entity"], ctx))
                dest = str(eval_expr(body["to"], ctx))
                if ent is not None:
                    mv_evt = {"entity_id": ent.id, "from": ent.location_id, "to": dest, "cancelled": False}
                    self._fire_hook_sync(state, "before_move", mv_evt)
                    if not mv_evt.get("cancelled"):
                        ent.location_id = str(mv_evt["to"])
                        self._fire_hook_sync(state, "after_move", mv_evt)
            elif op == "transfer_zone":
                ent = self._resolve_entity(state, eval_expr(body["entity"], ctx))
                dst = str(eval_expr(body["to"], ctx))
                if ent is not None:
                    self._transfer_zone(state, ent, dst)
            elif op == "schedule":
                args_val = eval_expr(body.get("args", {}), ctx)
                prio_val = int(eval_expr(body.get("priority", 0), ctx)) if "priority" in body else 0
                trig = ScheduledTrigger(
                    trigger_id=state.next_uid("trig"),
                    when=str(eval_expr(body["when"], ctx) if isinstance(body["when"], dict) else body["when"]),
                    proc_id=str(body["proc"]),
                    args=args_val if isinstance(args_val, dict) else {},
                    priority=prio_val,
                )
                state.trigger_queue.append(trig)
            elif op == "run_scheduled":
                when_val = str(eval_expr(body["when"], ctx))
                matching = [t for t in state.trigger_queue if t.when == when_val]
                if matching:
                    state.trigger_queue = [t for t in state.trigger_queue if t.when != when_val]
                    matching.sort(key=lambda t: -t.priority)
                    for trig in reversed(matching):
                        if trig.proc_id not in self.pack.procs:
                            raise ValidationError(f"Unknown scheduled procedure: {trig.proc_id!r}")
                        proc = self.pack.procs[trig.proc_id]
                        child_locals = {p: trig.args.get(p) for p in proc.get("params", [])}
                        child_locals.update(trig.args)
                        self._push_frame(
                            state,
                            Frame(proc_id=trig.proc_id, ip=0, locals=child_locals, return_to_parent=False),
                        )
            elif op == "fire_hook":
                evt = eval_expr(body.get("event", {}), ctx)
                if not isinstance(evt, dict):
                    evt = {"value": evt}
                self._fire_hook_sync(state, str(body["hook"]), evt)
            elif op == "if":
                branch = body.get("then", []) if bool(eval_expr(body["cond"], ctx)) else body.get("else", [])
                if branch:
                    self._push_frame(state, Frame(proc_id=f"{frame.proc_id}#if", block_ops=branch, locals=frame.locals))
            elif op == "match":
                val = eval_expr(body["expr"], ctx)
                for pat, branch in body.get("cases", {}).items():
                    if match_range_key(pat, val):
                        if branch:
                            self._push_frame(state, Frame(proc_id=f"{frame.proc_id}#match", block_ops=branch, locals=frame.locals))
                        break
            elif op == "for_each":
                items = list(eval_expr(body["in"], ctx) or [])
                loop_frame = Frame(
                    proc_id=f"{frame.proc_id}#for",
                    block_ops=body.get("do", []),
                    locals=frame.locals,
                    resume_mode="for_loop",
                    loop_var=str(body["var"]),
                    loop_items=items,
                    loop_index=0,
                )
                self._push_frame(state, loop_frame)
            elif op == "while":
                loop_frame = Frame(
                    proc_id=f"{frame.proc_id}#while",
                    block_ops=body.get("do", []),
                    locals=frame.locals,
                    resume_mode="while_loop",
                    loop_cond=body["cond"],
                    loop_max_iters=int(body.get("max_iters", 256)),
                    loop_index=0,
                )
                self._push_frame(state, loop_frame)
            elif op == "call":
                proc_id = str(body["proc"])
                if proc_id not in self.pack.procs:
                    raise ValidationError(f"Unknown procedure: {proc_id!r}")
                proc = self.pack.procs[proc_id]
                call_args = eval_expr(body.get("args", {}), ctx)
                if not isinstance(call_args, dict):
                    call_args = {}
                child_locals = {p: call_args.get(p) for p in proc.get("params", [])}
                child_locals.update(call_args)
                if body.get("into"):
                    frame.awaiting_var = str(body["into"])
                self._push_frame(
                    state,
                    Frame(
                        proc_id=proc_id,
                        ip=0,
                        locals=child_locals,
                        return_to_parent=bool(body.get("into")),
                    ),
                )
            elif op == "return":
                val = eval_expr(body["value"], ctx) if "value" in body else None
                # Unwind inline block frames to the owning proc/phase frame
                while state.call_stack and state.call_stack[-1].block_ops is not None:
                    state.call_stack.pop()
                if state.call_stack:
                    self._pop_and_return(state, val)
            elif op == "log":
                params = eval_expr(body.get("params"), ctx) if "params" in body else None
                state.add_log(
                    self._t(body.get("key"), params if isinstance(params, dict) else None),
                    category=str(body.get("category", "info")),
                    ref_id=body.get("ref"),
                    locale_key=body.get("key"),
                )
            elif op == "cue":
                state.pending_cues.append(str(body))
            elif op == "prompt_choice":
                p_params_raw = eval_expr(body.get("params"), ctx) if "params" in body else None
                p_params = p_params_raw if isinstance(p_params_raw, dict) else None
                p_meta_raw = eval_expr(body.get("meta"), ctx) if "meta" in body else None
                p_meta = p_meta_raw if isinstance(p_meta_raw, dict) else {}
                opts: list[PromptOption] = []
                if "options_expr" in body:
                    dyn = eval_expr(body["options_expr"], ctx) or []
                    for item in dyn:
                        if isinstance(item, dict):
                            opts.append(
                                PromptOption(
                                    id=str(item["id"]),
                                    label=str(item.get("label") or self._t(item.get("label_key"), p_params) or item["id"]),
                                    enabled=bool(item.get("enabled", True)),
                                    tooltip=item.get("tooltip"),
                                )
                            )
                        else:
                            sid = str(item)
                            opts.append(PromptOption(id=sid, label=sid, enabled=True))
                for o in body.get("options", []):
                    enabled = bool(eval_expr(o["when"], ctx)) if "when" in o else True
                    o_params = eval_expr(o.get("params"), ctx) if "params" in o else p_params
                    opts.append(
                        PromptOption(
                            id=str(o["id"]),
                            label=self._t(o.get("label_key"), o_params if isinstance(o_params, dict) else p_params),
                            enabled=enabled,
                            tooltip=self._t(o.get("tooltip_key"), p_params) if o.get("tooltip_key") else o.get("tooltip"),
                        )
                    )
                prompt = Prompt(
                    kind="choice",
                    title=self._t(body.get("title_key"), p_params),
                    text=self._t(body.get("text_key"), p_params),
                    ref_id=body.get("ref"),
                    options=opts,
                    meta=p_meta,
                )
                frame.awaiting_var = str(body["into"])
                state.pending_prompt = prompt
                return prompt
            elif op == "prompt_select_node":
                p_params_raw = eval_expr(body.get("params"), ctx) if "params" in body else None
                p_params = p_params_raw if isinstance(p_params_raw, dict) else None
                p_meta_raw = eval_expr(body.get("meta"), ctx) if "meta" in body else None
                p_meta = p_meta_raw if isinstance(p_meta_raw, dict) else {}
                nodes = [str(n) for n in (eval_expr(body.get("allowed_nodes", []), ctx) or [])]
                node_opts: list[PromptOption] = []
                for nid in nodes:
                    nd = self.pack.topology.get_node(nid)
                    lbl = f"{nid} — {nd.name}" if (nd and nd.name and nd.name != nid) else (nd.name if (nd and nd.name) else nid)
                    tip = nd.terrain if (nd and nd.terrain) else None
                    node_opts.append(PromptOption(id=nid, label=lbl, tooltip=tip))
                prompt = Prompt(
                    kind="node_select",
                    title=self._t(body.get("title_key"), p_params),
                    text=self._t(body.get("text_key"), p_params),
                    ref_id=body.get("ref"),
                    options=node_opts,
                    allowed_nodes=nodes,
                    meta=p_meta,
                )
                frame.awaiting_var = str(body["into"])
                state.pending_prompt = prompt
                return prompt
            elif op == "prompt_select_entity":
                p_params_raw = eval_expr(body.get("params"), ctx) if "params" in body else None
                p_params = p_params_raw if isinstance(p_params_raw, dict) else None
                p_meta_raw = eval_expr(body.get("meta"), ctx) if "meta" in body else None
                p_meta = p_meta_raw if isinstance(p_meta_raw, dict) else {}
                cands_raw = eval_expr(body.get("candidates", []), ctx) or []
                cands = [c.id if isinstance(c, Entity) else str(c) for c in cands_raw]
                ent_opts: list[PromptOption] = []
                for cid in cands:
                    ent = self._resolve_entity(state, cid)
                    if ent is not None:
                        lbl = str(ent.data.get("name") or ent.data.get("label") or ent.archetype)
                        tip = str(ent.data["subtitle"]) if ent.data.get("subtitle") else None
                    else:
                        lbl, tip = cid, None
                    ent_opts.append(PromptOption(id=cid, label=lbl, tooltip=tip))
                prompt = Prompt(
                    kind="entity_select",
                    title=self._t(body.get("title_key"), p_params),
                    text=self._t(body.get("text_key"), p_params),
                    ref_id=body.get("ref"),
                    options=ent_opts,
                    candidates=cands,
                    meta=p_meta,
                )
                frame.awaiting_var = str(body["into"])
                state.pending_prompt = prompt
                return prompt
            elif op == "prompt_amount":
                p_params_raw = eval_expr(body.get("params"), ctx) if "params" in body else None
                p_params = p_params_raw if isinstance(p_params_raw, dict) else None
                p_meta_raw = eval_expr(body.get("meta"), ctx) if "meta" in body else None
                p_meta = p_meta_raw if isinstance(p_meta_raw, dict) else {}
                lo = int(to_decimal(eval_expr(body.get("min", 0), ctx)))
                hi = int(to_decimal(eval_expr(body.get("max", 0), ctx)))
                prompt = Prompt(
                    kind="amount",
                    title=self._t(body.get("title_key"), p_params),
                    text=self._t(body.get("text_key"), p_params),
                    ref_id=body.get("ref"),
                    min_amount=lo,
                    max_amount=hi,
                    meta=p_meta,
                )
                frame.awaiting_var = str(body["into"])
                state.pending_prompt = prompt
                return prompt
            elif op == "end_game":
                winner = eval_expr(body["winner"], ctx) if "winner" in body else None
                outcome = Outcome(
                    status=str(body["outcome"]),
                    winner=str(winner) if winner is not None else None,
                    reason=self._t(body.get("reason_key")),
                    reason_key=body.get("reason_key"),
                )
                state.outcome = outcome
                state.pending_prompt = Prompt(
                    kind="end_game",
                    title=outcome.status.upper(),
                    text=outcome.reason,
                    options=[PromptOption(id="done", label="Done")],
                )
                state.call_stack.clear()
                return state.pending_prompt
            else:
                raise ValidationError(f"Unsupported VM opcode: {op!r}")

        # Stack drained without yielding or ending game
        if state.outcome is not None:
            return state.pending_prompt
        state.pending_prompt = None
        return None
