"""Game-agnostic, fully JSON-serializable WorldState domain models (ADR-011 Section 4)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .dice import DiceRoller, RollRecord
from .types import decode_value, encode_value


@dataclass
class Entity:
    id: str
    archetype: str
    owner_seat: str | None = None
    zone_id: str | None = None
    location_id: str | None = None
    stats: dict[str, Any] = field(default_factory=dict)
    tags: set[str] = field(default_factory=set)
    data: dict[str, Any] = field(default_factory=dict)
    children: list[str] = field(default_factory=list)
    hooks: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "archetype": self.archetype,
            "owner_seat": self.owner_seat,
            "zone_id": self.zone_id,
            "location_id": self.location_id,
            "stats": encode_value(self.stats),
            "tags": sorted(self.tags),
            "data": encode_value(self.data),
            "children": list(self.children),
            "hooks": encode_value(self.hooks),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Entity:
        return cls(
            id=str(raw["id"]),
            archetype=str(raw["archetype"]),
            owner_seat=raw.get("owner_seat"),
            zone_id=raw.get("zone_id"),
            location_id=raw.get("location_id"),
            stats=decode_value(raw.get("stats", {})),
            tags=set(raw.get("tags", [])),
            data=decode_value(raw.get("data", {})),
            children=list(raw.get("children", [])),
            hooks=decode_value(raw.get("hooks", [])),
        )


@dataclass
class Zone:
    id: str
    kind: str  # "deck" | "discard" | "hand" | "pool" | "bag" | "inventory" | "board" | "track" | "limbo"
    visibility: str = "public"  # "public" | "owner" | "hidden"
    owner_seat: str | None = None
    ordered: bool = False
    entity_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Zone:
        return cls(
            id=str(raw["id"]),
            kind=str(raw.get("kind", "pool")),
            visibility=str(raw.get("visibility", "public")),
            owner_seat=raw.get("owner_seat"),
            ordered=bool(raw.get("ordered", False)),
            entity_ids=list(raw.get("entity_ids", [])),
        )


@dataclass
class SeatState:
    id: str
    kind: str = "solo"  # "solo" | "human" | "bot"
    resources: dict[str, Any] = field(default_factory=dict)
    tags: set[str] = field(default_factory=set)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "resources": encode_value(self.resources),
            "tags": sorted(self.tags),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> SeatState:
        return cls(
            id=str(raw["id"]),
            kind=str(raw.get("kind", "solo")),
            resources=decode_value(raw.get("resources", {})),
            tags=set(raw.get("tags", [])),
        )


@dataclass
class Frame:
    """Serialized VM continuation frame enabling mid-event save/load and arbitrary nesting (DP-05)."""

    proc_id: str
    ip: int = 0
    locals: dict[str, Any] = field(default_factory=dict)
    awaiting_var: str | None = None
    resume_mode: str = "next"  # "next" | "value" | "return_value" | "block"
    block_ops: list[dict[str, Any]] | None = None  # optional inline block frame (if/match/loop/hook)
    loop_var: str | None = None
    loop_items: list[Any] | None = None
    loop_index: int = 0
    loop_cond: Any | None = None
    loop_max_iters: int = 256
    return_to_parent: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "proc_id": self.proc_id,
            "ip": self.ip,
            "locals": encode_value(self.locals),
            "awaiting_var": self.awaiting_var,
            "resume_mode": self.resume_mode,
            "block_ops": encode_value(self.block_ops) if self.block_ops is not None else None,
            "loop_var": self.loop_var,
            "loop_items": encode_value(self.loop_items) if self.loop_items is not None else None,
            "loop_index": self.loop_index,
            "loop_cond": encode_value(self.loop_cond) if self.loop_cond is not None else None,
            "loop_max_iters": self.loop_max_iters,
            "return_to_parent": self.return_to_parent,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Frame:
        return cls(
            proc_id=str(raw["proc_id"]),
            ip=int(raw.get("ip", 0)),
            locals=decode_value(raw.get("locals", {})),
            awaiting_var=raw.get("awaiting_var"),
            resume_mode=str(raw.get("resume_mode", "next")),
            block_ops=decode_value(raw["block_ops"]) if raw.get("block_ops") is not None else None,
            loop_var=raw.get("loop_var"),
            loop_items=decode_value(raw["loop_items"]) if raw.get("loop_items") is not None else None,
            loop_index=int(raw.get("loop_index", 0)),
            loop_cond=decode_value(raw.get("loop_cond")),
            loop_max_iters=int(raw.get("loop_max_iters", 256)),
            return_to_parent=bool(raw.get("return_to_parent", False)),
        )


@dataclass
class ScheduledTrigger:
    trigger_id: str
    when: str  # "immediate" | "post_action" | "post_phase" | "end_of_turn" | "turn:N"
    proc_id: str
    args: dict[str, Any] = field(default_factory=dict)
    priority: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "trigger_id": self.trigger_id,
            "when": self.when,
            "proc_id": self.proc_id,
            "args": encode_value(self.args),
            "priority": self.priority,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ScheduledTrigger:
        return cls(
            trigger_id=str(raw["trigger_id"]),
            when=str(raw["when"]),
            proc_id=str(raw["proc_id"]),
            args=decode_value(raw.get("args", {})),
            priority=int(raw.get("priority", 0)),
        )


@dataclass
class PromptOption:
    id: str
    label: str
    enabled: bool = True
    tooltip: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> PromptOption:
        return cls(
            id=str(raw["id"]),
            label=str(raw["label"]),
            enabled=bool(raw.get("enabled", True)),
            tooltip=raw.get("tooltip"),
        )


@dataclass
class Prompt:
    kind: str  # "choice" | "node_select" | "entity_select" | "amount" | "end_game"
    title: str
    text: str
    ref_id: str | None = None
    options: list[PromptOption] = field(default_factory=list)
    allowed_nodes: list[str] = field(default_factory=list)
    candidates: list[str] = field(default_factory=list)
    min_amount: int = 0
    max_amount: int = 0
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "title": self.title,
            "text": self.text,
            "ref_id": self.ref_id,
            "options": [o.to_dict() for o in self.options],
            "allowed_nodes": list(self.allowed_nodes),
            "candidates": list(self.candidates),
            "min_amount": self.min_amount,
            "max_amount": self.max_amount,
            "meta": encode_value(self.meta),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Prompt:
        return cls(
            kind=str(raw["kind"]),
            title=str(raw["title"]),
            text=str(raw.get("text", "")),
            ref_id=raw.get("ref_id"),
            options=[PromptOption.from_dict(o) for o in raw.get("options", [])],
            allowed_nodes=list(raw.get("allowed_nodes", [])),
            candidates=list(raw.get("candidates", [])),
            min_amount=int(raw.get("min_amount", 0)),
            max_amount=int(raw.get("max_amount", 0)),
            meta=decode_value(raw.get("meta", {})),
        )


@dataclass
class LogEvent:
    turn: int
    message: str
    ref_id: str | None = None
    category: str = "info"
    locale_key: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> LogEvent:
        return cls(
            turn=int(raw.get("turn", 0)),
            message=str(raw.get("message", "")),
            ref_id=raw.get("ref_id"),
            category=str(raw.get("category", "info")),
            locale_key=raw.get("locale_key"),
        )


@dataclass
class Outcome:
    status: str  # "victory" | "defeat" | "draw"
    winner: str | None = None
    reason: str = ""
    reason_key: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Outcome:
        return cls(
            status=str(raw["status"]),
            winner=raw.get("winner"),
            reason=str(raw.get("reason", "")),
            reason_key=raw.get("reason_key"),
        )


@dataclass
class WorldState:
    """Complete serializable state of any game running on boardengine."""

    game_id: str
    pack_version: str
    ruleset_hash: str
    active_overlays: list[str] = field(default_factory=list)
    turn: int = 1
    phase: str = "start"
    active_seat: str = "solo"
    globals: dict[str, Any] = field(default_factory=dict)
    entities: dict[str, Entity] = field(default_factory=dict)
    zones: dict[str, Zone] = field(default_factory=dict)
    seats: dict[str, SeatState] = field(default_factory=dict)
    call_stack: list[Frame] = field(default_factory=list)
    trigger_queue: list[ScheduledTrigger] = field(default_factory=list)
    rng: DiceRoller = field(default_factory=DiceRoller)
    pending_prompt: Prompt | None = None
    recent_events: list[LogEvent] = field(default_factory=list)
    history: list[LogEvent] = field(default_factory=list)
    last_rolls: list[RollRecord] = field(default_factory=list)
    pending_cues: list[str] = field(default_factory=list)
    outcome: Outcome | None = None
    _next_uid: int = 1
    _fired_once_keys: set[str] = field(default_factory=set)

    def next_uid(self, prefix: str = "e") -> str:
        uid = f"{prefix}_{self._next_uid}"
        self._next_uid += 1
        return uid

    def add_log(
        self,
        message: str,
        *,
        category: str = "info",
        ref_id: str | None = None,
        locale_key: str | None = None,
    ) -> LogEvent:
        ev = LogEvent(turn=self.turn, message=message, ref_id=ref_id, category=category, locale_key=locale_key)
        self.history.append(ev)
        if len(self.history) > 500:
            self.history = self.history[-500:]
        return ev

    def add_roll(self, rec: RollRecord) -> RollRecord:
        self.last_rolls.append(rec)
        if len(self.last_rolls) > 15:
            self.last_rolls = self.last_rolls[-15:]
        dice_txt = "+".join(str(d) for d in rec.dice)
        mod_txt = f"{rec.modifier:+d}" if rec.modifier else ""
        self.add_log(f"Roll {rec.formula} ({dice_txt}){mod_txt} = {rec.total} — {rec.reason}", category="dice")
        return rec

    def to_dict(self) -> dict[str, Any]:
        return {
            "game_id": self.game_id,
            "pack_version": self.pack_version,
            "ruleset_hash": self.ruleset_hash,
            "active_overlays": list(self.active_overlays),
            "turn": self.turn,
            "phase": self.phase,
            "active_seat": self.active_seat,
            "globals": encode_value(self.globals),
            "entities": {k: v.to_dict() for k, v in self.entities.items()},
            "zones": {k: v.to_dict() for k, v in self.zones.items()},
            "seats": {k: v.to_dict() for k, v in self.seats.items()},
            "call_stack": [f.to_dict() for f in self.call_stack],
            "trigger_queue": [t.to_dict() for t in self.trigger_queue],
            "rng": self.rng.to_dict(),
            "pending_prompt": self.pending_prompt.to_dict() if self.pending_prompt else None,
            "recent_events": [e.to_dict() for e in self.recent_events],
            "history": [e.to_dict() for e in self.history],
            "last_rolls": [r.to_dict() for r in self.last_rolls],
            "outcome": self.outcome.to_dict() if self.outcome else None,
            "_next_uid": self._next_uid,
            "_fired_once_keys": sorted(self._fired_once_keys),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> WorldState:
        return cls(
            game_id=str(raw["game_id"]),
            pack_version=str(raw["pack_version"]),
            ruleset_hash=str(raw["ruleset_hash"]),
            active_overlays=list(raw.get("active_overlays", [])),
            turn=int(raw.get("turn", 1)),
            phase=str(raw.get("phase", "start")),
            active_seat=str(raw.get("active_seat", "solo")),
            globals=decode_value(raw.get("globals", {})),
            entities={k: Entity.from_dict(v) for k, v in raw.get("entities", {}).items()},
            zones={k: Zone.from_dict(v) for k, v in raw.get("zones", {}).items()},
            seats={k: SeatState.from_dict(v) for k, v in raw.get("seats", {}).items()},
            call_stack=[Frame.from_dict(f) for f in raw.get("call_stack", [])],
            trigger_queue=[ScheduledTrigger.from_dict(t) for t in raw.get("trigger_queue", [])],
            rng=DiceRoller.from_dict(raw.get("rng", {})),
            pending_prompt=Prompt.from_dict(raw["pending_prompt"]) if raw.get("pending_prompt") else None,
            recent_events=[LogEvent.from_dict(e) for e in raw.get("recent_events", [])],
            history=[LogEvent.from_dict(e) for e in raw.get("history", [])],
            last_rolls=[RollRecord.from_dict(r) for r in raw.get("last_rolls", [])],
            outcome=Outcome.from_dict(raw["outcome"]) if raw.get("outcome") else None,
            _next_uid=int(raw.get("_next_uid", 1)),
            _fired_once_keys=set(raw.get("_fired_once_keys", [])),
        )


@dataclass
class ViewSnapshot:
    """Seat-filtered projection of WorldState enforcing Zone.visibility rules (DP-06)."""

    game_id: str
    turn: int
    phase: str
    active_seat: str
    viewer_seat: str
    globals: dict[str, Any]
    visible_zones: dict[str, dict[str, Any]]
    visible_entities: dict[str, dict[str, Any]]
    seats: dict[str, dict[str, Any]]
    prompt: Prompt | None
    recent_events: list[LogEvent]
    last_rolls: list[RollRecord]
    outcome: Outcome | None

    @classmethod
    def from_world(cls, state: WorldState, viewer_seat: str | None = None) -> ViewSnapshot:
        viewer = viewer_seat or state.active_seat
        vis_zones: dict[str, dict[str, Any]] = {}
        hidden_entity_ids: set[str] = set()

        for zid, zone in state.zones.items():
            can_see = (
                zone.visibility == "public"
                or (zone.visibility == "owner" and zone.owner_seat == viewer)
            )
            if can_see:
                vis_zones[zid] = zone.to_dict()
            else:
                vis_zones[zid] = {
                    "id": zone.id,
                    "kind": zone.kind,
                    "visibility": zone.visibility,
                    "owner_seat": zone.owner_seat,
                    "ordered": zone.ordered,
                    "count": len(zone.entity_ids),
                    "entity_ids": [],
                }
                hidden_entity_ids.update(zone.entity_ids)

        vis_entities = {
            eid: ent.to_dict()
            for eid, ent in state.entities.items()
            if eid not in hidden_entity_ids
        }
        return cls(
            game_id=state.game_id,
            turn=state.turn,
            phase=state.phase,
            active_seat=state.active_seat,
            viewer_seat=viewer,
            globals=encode_value(state.globals),
            visible_zones=vis_zones,
            visible_entities=vis_entities,
            seats={sid: s.to_dict() for sid, s in state.seats.items()},
            prompt=state.pending_prompt,
            recent_events=list(state.recent_events),
            last_rolls=list(state.last_rolls),
            outcome=state.outcome,
        )


@dataclass
class StepResult:
    """Typed output returned by GenericEngine.apply() and GenericEngine.new_game()."""

    state: WorldState
    snapshot: ViewSnapshot
    prompt: Prompt | None
    new_logs: list[LogEvent]
    audio_cues: list[str]
    finished: bool
