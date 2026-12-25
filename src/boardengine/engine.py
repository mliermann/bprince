"""Public headless GenericEngine and GenericSession persistence facade (ADR-011)."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

from .dice import DiceRoller
from .pack import CompiledPack, load_pack
from .state import (
    Frame,
    LogEvent,
    SeatState,
    StepResult,
    ViewSnapshot,
    WorldState,
    Zone,
)
from .types import RulesetMismatchError, ValidationError
from .vm import RuleVM


def _slice_new_logs(history: list[LogEvent], marker: LogEvent | None) -> list[LogEvent]:
    if marker is None:
        return list(history)
    for i in range(len(history) - 1, -1, -1):
        if history[i] is marker:
            return history[i + 1 :]
    return list(history)


class GenericEngine:
    """Game-agnostic headless rules engine running any validated CompiledPack."""

    def __init__(self, pack: CompiledPack, *, gas_budget: int = 10_000) -> None:
        self.pack = pack
        eff_budget = max(gas_budget, int(pack.manifest.get("gas_budget", gas_budget)))
        self.vm = RuleVM(pack, gas_budget=eff_budget)

    @classmethod
    def from_pack(cls, path: str | Path, *, overlays: list[str] | None = None, gas_budget: int = 10_000) -> GenericEngine:
        return cls(load_pack(path, overlays=overlays), gas_budget=gas_budget)

    def new_game(
        self,
        *,
        seed: int = 1,
        seats: list[str] | None = None,
        viewer_seat: str | None = None,
    ) -> StepResult:
        seat_ids = seats or self._default_seats()
        state = WorldState(
            game_id=self.pack.game_id,
            pack_version=self.pack.version,
            ruleset_hash=self.pack.ruleset_hash,
            active_overlays=list(self.pack.active_overlays),
            turn=1,
            phase=str(self.pack.manifest["entry_phase"]),
            active_seat=seat_ids[0],
            globals=copy.deepcopy(self.pack.globals_init),
            rng=DiceRoller(seed=seed),
        )
        for sid in seat_ids:
            state.seats[sid] = SeatState(id=sid, kind="solo" if len(seat_ids) == 1 else "human")
        for zspec in self.pack.zones:
            zid = str(zspec["id"])
            if "*" in zid:
                for sid in seat_ids:
                    expanded = zid.replace("*", sid)
                    state.zones[expanded] = Zone(
                        id=expanded,
                        kind=str(zspec.get("kind", "hand")),
                        visibility=str(zspec.get("visibility", "owner")),
                        owner_seat=sid,
                        ordered=bool(zspec.get("ordered", False)),
                    )
            else:
                state.zones[zid] = Zone(
                    id=zid,
                    kind=str(zspec.get("kind", "pool")),
                    visibility=str(zspec.get("visibility", "public")),
                    owner_seat=zspec.get("owner_seat"),
                    ordered=bool(zspec.get("ordered", False)),
                )

        # Ensure standard limbo zone always exists (DP-12)
        state.zones.setdefault("limbo", Zone(id="limbo", kind="limbo", visibility="hidden"))

        entry_phase = str(self.pack.manifest["entry_phase"])
        state.call_stack.append(Frame(proc_id=f"phase:{entry_phase}", ip=0, locals={}))
        prompt = self.vm.run_until_yield(state)
        state.recent_events = [e for e in state.history if e.category != "dice"][-8:]
        cues = list(state.pending_cues)
        state.pending_cues.clear()
        return StepResult(
            state=state,
            snapshot=ViewSnapshot.from_world(state, viewer_seat=viewer_seat),
            prompt=prompt,
            new_logs=list(state.history),
            audio_cues=cues,
            finished=state.outcome is not None,
        )

    def _default_seats(self) -> list[str]:
        seat_cfg = self.pack.manifest.get("seats", {})
        if isinstance(seat_cfg, dict):
            min_s = int(seat_cfg.get("min", 1))
            if min_s <= 1:
                return ["solo"]
            return [f"p{i}" for i in range(1, min_s + 1)]
        return ["solo"]

    def apply(
        self,
        state: WorldState,
        command: dict[str, Any],
        *,
        viewer_seat: str | None = None,
    ) -> StepResult:
        if state.outcome is not None:
            return StepResult(
                state=state,
                snapshot=ViewSnapshot.from_world(state, viewer_seat=viewer_seat),
                prompt=state.pending_prompt,
                new_logs=[],
                audio_cues=[],
                finished=True,
            )

        prompt = state.pending_prompt
        if prompt is None or not state.call_stack:
            raise ValidationError("Engine is not currently awaiting player input")

        value = self._validate_and_extract(prompt, command)
        marker = state.history[-1] if state.history else None

        top = state.call_stack[-1]
        if top.awaiting_var:
            top.locals[top.awaiting_var] = value
            top.awaiting_var = None
        state.pending_prompt = None

        next_prompt = self.vm.run_until_yield(state)
        new_logs = _slice_new_logs(state.history, marker)
        state.recent_events = [e for e in new_logs if e.category != "dice"][-8:] or state.recent_events
        cues = list(state.pending_cues)
        state.pending_cues.clear()

        return StepResult(
            state=state,
            snapshot=ViewSnapshot.from_world(state, viewer_seat=viewer_seat),
            prompt=next_prompt,
            new_logs=new_logs,
            audio_cues=cues,
            finished=state.outcome is not None,
        )

    def _validate_and_extract(self, prompt: Any, command: dict[str, Any]) -> Any:
        ctype = command.get("type")
        if prompt.kind == "choice":
            cid = str(command.get("choice_id", command.get("value", "")))
            if ctype not in ("choice", "event_choice", "action", None):
                raise ValidationError(f"Expected choice command for prompt kind 'choice', got {ctype!r}")
            valid = {o.id: o.enabled for o in prompt.options}
            if cid not in valid:
                raise ValidationError(f"Unknown choice {cid!r}; valid options: {sorted(valid)}")
            if not valid[cid]:
                raise ValidationError(f"Choice {cid!r} is currently disabled")
            return cid
        if prompt.kind == "node_select":
            nid = str(command.get("node_id", command.get("hex_id", command.get("value", ""))))
            if nid not in prompt.allowed_nodes:
                raise ValidationError(f"Node {nid!r} not in allowed_nodes: {prompt.allowed_nodes}")
            return nid
        if prompt.kind == "entity_select":
            eid = str(command.get("entity_id", command.get("value", "")))
            if eid not in prompt.candidates:
                raise ValidationError(f"Entity {eid!r} not in candidates: {prompt.candidates}")
            return eid
        if prompt.kind == "amount":
            amt = int(command.get("amount", command.get("value", 0)))
            if amt < prompt.min_amount or amt > prompt.max_amount:
                raise ValidationError(f"Amount {amt} out of range [{prompt.min_amount}, {prompt.max_amount}]")
            return amt
        raise ValidationError(f"Unsupported prompt kind: {prompt.kind!r}")


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


class GenericSession:
    """Host session manager providing atomic saves, ruleset_hash checks (DP-10), replay JSONL, and Undo (DP-07)."""

    def __init__(self, engine: GenericEngine, save_dir: Path, *, max_undo: int = 20) -> None:
        self.engine = engine
        self.save_dir = save_dir
        self.save_dir.mkdir(parents=True, exist_ok=True)
        self.max_undo = max_undo
        self.state: WorldState | None = None
        self._undo_stack: list[dict[str, Any]] = []
        self.warnings: list[str] = []

    def new_game(self, seed: int = 1, seats: list[str] | None = None) -> StepResult:
        res = self.engine.new_game(seed=seed, seats=seats)
        self.state = res.state
        self._undo_stack.clear()
        self.warnings.clear()
        replay = self.save_dir / f"{self.engine.pack.game_id}_replay.jsonl"
        replay.write_text(
            json.dumps({"seed": seed, "game_id": self.engine.pack.game_id, "ruleset_hash": self.engine.pack.ruleset_hash}) + "\n",
            encoding="utf-8",
        )
        return res

    def apply(self, command: dict[str, Any]) -> StepResult:
        if self.state is None:
            raise RuntimeError("No active session state")
        allow_undo = bool(self.engine.pack.manifest.get("allow_undo_default", True))
        if allow_undo:
            self._undo_stack.append(self.state.to_dict())
            if len(self._undo_stack) > self.max_undo:
                self._undo_stack = self._undo_stack[-self.max_undo :]
        res = self.engine.apply(self.state, command)
        replay = self.save_dir / f"{self.engine.pack.game_id}_replay.jsonl"
        with replay.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"turn": self.state.turn, "command": command}) + "\n")
        return res

    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        self.state = WorldState.from_dict(self._undo_stack.pop())
        return True

    def save_slot(self, slot: str = "slot_1") -> Path:
        if self.state is None:
            raise RuntimeError("No active session state")
        path = self.save_dir / f"{self.engine.pack.game_id}_{slot}.json"
        _atomic_write_json(path, self.state.to_dict())
        return path

    def load_slot(self, slot: str = "slot_1", *, strict_hash: bool = False) -> WorldState:
        path = self.save_dir / f"{self.engine.pack.game_id}_{slot}.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        loaded = WorldState.from_dict(raw)
        if loaded.ruleset_hash != self.engine.pack.ruleset_hash:
            msg = (
                f"Save ruleset_hash ({loaded.ruleset_hash[:12]}) differs from loaded pack "
                f"({self.engine.pack.ruleset_hash[:12]})"
            )
            if strict_hash:
                raise RulesetMismatchError(msg)
            self.warnings.append(msg)
        self.state = loaded
        self._undo_stack.clear()
        return loaded
