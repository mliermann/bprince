"""JSON-serializable domain models for GameState, Party, Items, Prompts, and Events."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

from .dice import DiceRoller, RollRecord
from .errata import DifficultyConfig, ErrataConfig


@dataclass
class Item:
    id: str  # e.g. "e180", "trollskin", "rocs_beak", "griffon_claws", "dragons_eye", "staff_of_command", "e194"
    name: str
    load: int = 0
    uses: int | None = 1
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Item:
        return cls(
            id=data["id"],
            name=data["name"],
            load=int(data.get("load", 0)),
            uses=data.get("uses"),
            meta=dict(data.get("meta", {})),
        )


@dataclass
class Mount:
    id: str
    kind: str = "horse"  # "horse", "donkey", "pegasus"
    winged: bool = False
    starvation_days: int = 0
    failing: bool = False  # e095
    untrained: bool = False  # e077

    @property
    def base_capacity(self) -> int:
        cap = 30
        for _ in range(self.starvation_days):
            cap //= 2
        return cap

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Mount:
        return cls(**data)


@dataclass
class Character:
    id: str
    name: str
    combat_skill: int
    max_endurance: int
    wealth_code: int = 0
    normal_wounds: int = 0
    poison_wounds: int = 0
    daily_wage: float = 0.0  # 0.5 allowed for porters (r210)
    personal_gold: float = 0.0
    items: list[Item] = field(default_factory=list)
    mount_id: str | None = None
    starvation_days: int = 0
    is_prince: bool = False
    # Special roles/flags
    is_guide: bool = False
    guide_hexes: list[str] | None = None  # None = global guide
    is_true_love: bool = False
    is_magic_user: bool = False
    is_cleric: bool = False
    is_elf: bool = False
    is_dwarf: bool = False
    is_halfling: bool = False
    is_giant: bool = False
    is_porter: bool = False
    is_slave_porter: bool = False
    is_looter: bool = False  # Requires equal share of new gold (r331/r340)
    is_escapee: bool = False  # Leaves in any settlement (r335)
    is_fugitive: bool = False  # Deserts on constables or settlement (e048)
    is_wing_capable: bool = False  # Harpy/eagle
    self_feeding: bool = False  # Eagle ally
    is_eagle: bool = False
    is_falcon: bool = False
    group_id: str | None = None  # Amazon blood-sisters / bribe-to-hire groups
    poison_weapon_active: bool = False
    kills: int = 0

    @property
    def total_wounds(self) -> int:
        return self.normal_wounds + self.poison_wounds

    @property
    def effective_endurance(self) -> int:
        bonus = sum(1 for it in self.items if it.id == "e183")
        return max(1, self.max_endurance + min(1, bonus))

    @property
    def current_endurance(self) -> int:
        return max(0, self.effective_endurance - self.total_wounds)

    @property
    def is_dead(self) -> bool:
        return self.total_wounds >= self.effective_endurance

    @property
    def is_unconscious(self) -> bool:
        return not self.is_dead and self.total_wounds == self.effective_endurance - 1

    def is_seriously_wounded(self, ceil_rounding: bool = True) -> bool:
        threshold = math.ceil(self.effective_endurance / 2) if ceil_rounding else (self.effective_endurance // 2)
        return self.total_wounds >= threshold

    @property
    def effective_cs(self) -> int:
        if self.is_unconscious or self.is_dead:
            return 0
        cs = self.combat_skill - self.starvation_days
        if any(it.id == "e186" for it in self.items):
            cs += 1
        return max(0, cs)

    @property
    def carry_capacity(self) -> int:
        cap = 10
        for _ in range(self.starvation_days):
            cap //= 2
        return cap

    def has_item(self, item_id: str) -> bool:
        return any(it.id == item_id for it in self.items)

    def remove_item(self, item_id: str) -> Item | None:
        for i, it in enumerate(self.items):
            if it.id == item_id:
                return self.items.pop(i)
        return None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["items"] = [it.to_dict() for it in self.items]
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Character:
        d = dict(data)
        d["items"] = [Item.from_dict(it) for it in d.get("items", [])]
        return cls(**d)


@dataclass
class EnemyUnit:
    id: str
    name: str
    combat_skill: int
    max_endurance: int
    wealth_code: int = 0
    normal_wounds: int = 0
    poison_wounds: int = 0
    is_spectre: bool = False
    is_troll: bool = False
    is_wizard: bool = False
    is_boar: bool = False
    is_priest: bool = False
    is_spider: bool = False
    is_wolf: bool = False
    is_knight: bool = False
    is_halfling: bool = False
    is_prince_mirror: bool = False
    target_prince_only: bool = False
    mounted: bool = False
    first_strike_cs_override: int | None = None

    @property
    def total_wounds(self) -> int:
        return self.normal_wounds + self.poison_wounds

    @property
    def is_dead(self) -> bool:
        return self.total_wounds >= self.max_endurance

    @property
    def is_unconscious(self) -> bool:
        return not self.is_dead and self.total_wounds == self.max_endurance - 1

    def is_seriously_wounded(self, ceil_rounding: bool = True) -> bool:
        threshold = math.ceil(self.max_endurance / 2) if ceil_rounding else (self.max_endurance // 2)
        return self.total_wounds >= threshold

    @property
    def effective_cs(self) -> int:
        if self.is_unconscious or self.is_dead:
            return 0
        return self.combat_skill

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EnemyUnit:
        return cls(**data)


@dataclass
class CombatState:
    event_id: str
    enemies: list[EnemyUnit]
    round_num: int = 1
    party_strikes_first: bool = True
    surprise_side: str | None = None  # "party" | "enemy" | None
    bonus_round_done: bool = False
    can_escape: bool = True
    escape_requires_mount: bool = False
    special: str | None = None  # "e034_spectre", "e075_wolves", "e083_boar", "e012_protector", etc.
    matchups: dict[str, str] = field(default_factory=dict)  # char_id -> enemy_id
    use_shield_of_light: bool = True
    pending_loot: list[int] = field(default_factory=list)
    enemy_routed: bool = False
    web_penalty: bool = False

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["enemies"] = [e.to_dict() for e in self.enemies]
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CombatState:
        d = dict(data)
        d["enemies"] = [EnemyUnit.from_dict(e) for e in d.get("enemies", [])]
        return cls(**d)


@dataclass
class CacheRecord:
    hex_id: str
    gold: float = 0.0
    items: list[Item] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"hex_id": self.hex_id, "gold": self.gold, "items": [i.to_dict() for i in self.items]}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CacheRecord:
        return cls(hex_id=data["hex_id"], gold=float(data.get("gold", 0)), items=[Item.from_dict(i) for i in data.get("items", [])])


@dataclass
class HexMemory:
    discovered_ruins: bool = False
    discovered_town: bool = False
    discovered_hidden_town: bool = False
    discovered_halfling_town: bool = False
    discovered_secret_temple: bool = False
    discovered_elven_town: bool = False
    discovered_elven_fortress: bool = False
    discovered_dwarf_mines: bool = False
    discovered_wizard_tower: bool = False
    discovered_eagle_lair: bool = False
    unstable_ruins: bool = False  # e134
    temple_impure: bool = False   # r212 roll 2
    banned_hire: bool = False     # r212 roll 4
    banned_hex: bool = False      # r212 roll 10 / r209 roll 11 / e145 / e146
    news_bonus: bool = False      # r209 roll 5 (+1 to r209/r210)
    cheap_lodging: bool = False   # r209 roll 7 (half price)
    temple_secret_bonus: bool = False  # r209 roll 4
    offering_bonus_tomorrow: int = 0   # r212 roll 7 (+1) or 12-13 (+3)
    audience_banned: bool = False
    audience_purify_required: bool = False
    audience_purify_done: bool = False
    audience_clothes_required: bool = False
    audience_next_bonus: int = 0
    audience_cooldown_day: int = 0
    halfling_hostile: bool = False
    goblin_keep_active: bool = False
    visited_before: bool = False
    left_by_escape: bool = False
    alcove_used: bool = False
    raided_farm_day: int | None = None
    free_stay_forever: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HexMemory:
        return cls(**data)


@dataclass
class ContinuationFrame:
    handler_id: str
    step: str = "start"
    locals: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"handler_id": self.handler_id, "step": self.step, "locals": dict(self.locals)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContinuationFrame:
        return cls(handler_id=data["handler_id"], step=data.get("step", "start"), locals=dict(data.get("locals", {})))


@dataclass
class DeferredEvent:
    when: str  # "post_event" | "post_meal" | "next_day_start"
    event_id: str
    payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DeferredEvent:
        return cls(**data)


@dataclass
class PromptOption:
    id: str
    label: str
    enabled: bool = True
    tooltip: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Prompt:
    """Typed UI prompt emitted whenever the headless engine needs player input."""

    kind: str  # "action" | "choice" | "hex_select" | "combat" | "upkeep" | "end_game"
    title: str
    text: str
    ref_id: str | None = None
    options: list[PromptOption] = field(default_factory=list)
    allowed_hexes: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "title": self.title,
            "text": self.text,
            "ref_id": self.ref_id,
            "options": [o.to_dict() for o in self.options],
            "allowed_hexes": list(self.allowed_hexes),
            "meta": dict(self.meta),
        }


@dataclass
class LogEntry:
    day: int
    message: str
    ref_id: str | None = None
    category: str = "info"  # "info" | "dice" | "combat" | "event" | "upkeep" | "errata" | "victory" | "defeat"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LogEntry:
        return cls(**data)


@dataclass
class GameState:
    schema_version: int = 1
    day: int = 1  # 1..70 (Week 1 Day 1 .. Week 10 Day 7)
    max_days: int = 70
    phase: str = "action"  # "action" | "travel" | "event" | "combat" | "upkeep" | "ended"
    current_hex: str = "0101"
    prev_hex: str | None = None
    across_river_from: str | None = None  # r205d virtual bank marker
    on_raft: bool = False
    raft_available_hex: str | None = None

    wit_and_wiles: int = 4
    gold: float = 0.0
    food: int = 0
    party: list[Character] = field(default_factory=list)
    mounts: list[Mount] = field(default_factory=list)
    caches: dict[str, CacheRecord] = field(default_factory=dict)
    hex_memory: dict[str, HexMemory] = field(default_factory=dict)

    # Travel turn state
    remaining_moves: int = 0
    travel_mode: str | None = None  # "foot" | "mounted" | "airborne" | "raft"
    air_max_moves: int = 3
    moved_today: bool = False
    rested_today: bool = False
    can_hunt_today: bool = True
    free_food_tonight: bool = False
    free_lodging_tonight: bool = False
    hiding_today: bool = False
    bad_going_active: bool = False
    rains_continuing: bool = False
    flooded_hex: str | None = None
    impassable_return_hex: str | None = None
    high_pass_return_hex: str | None = None

    # Special multi-day / global flags
    chaos_days_left: int = 0         # e035
    enslaved: bool = False           # e024
    enslaved_days: int = 0
    imprisoned_mode: str | None = None  # "e061" | "e062" | "e063"
    dungeon_days: int = 0
    mark_of_cain: bool = False       # e018
    kidnapped_daughter: bool = False # e154
    plague_wounds_per_day: int = 0   # r227 roll 4
    god_pledge_deadline_day: int | None = None  # e044 roll 6
    gateway_entries: int = 0         # e046
    known_secrets: list[str] = field(default_factory=list)  # e143..e146
    chaga_doses: int = 0             # e143
    foulbane_doses: int = 0          # e146
    cavalry_escort_active: bool = False  # e151
    desert_exhausted: bool = False   # e120
    has_falcon_scout: bool = False   # e107
    true_love_separated: bool = False
    separated_love_name: str | None = None
    minstrel_prevent_desertion_tonight: bool = False
    minstrel_power_available: bool = False
    healed_wounded_warrior_progress: int = 0
    true_heir_in_party: bool = False # e144
    letter_of_rec_target: str | None = None  # e157
    treasure_clue_hex: str | None = None     # e025 / e147

    # Active combat & event continuation stack
    combat: CombatState | None = None
    continuation_stack: list[ContinuationFrame] = field(default_factory=list)
    deferred_queue: list[DeferredEvent] = field(default_factory=list)
    post_upkeep_pending: bool = False
    after_action_checked: bool = False
    pending_prompt: Prompt | None = None
    last_rolls: list[RollRecord] = field(default_factory=list)
    recent_events: list[LogEntry] = field(default_factory=list)
    log: list[LogEntry] = field(default_factory=list)

    # Outcome
    outcome: str | None = None  # "victory" | "defeat" | None
    outcome_reason: str | None = None

    # Config & RNG
    errata: ErrataConfig = field(default_factory=ErrataConfig)
    difficulty: DifficultyConfig = field(default_factory=DifficultyConfig)
    rng: DiceRoller = field(default_factory=DiceRoller)
    _next_uid: int = 1

    def next_uid(self, prefix: str = "u") -> str:
        uid = f"{prefix}_{self._next_uid}"
        self._next_uid += 1
        return uid

    @property
    def week(self) -> int:
        return (self.day - 1) // 7 + 1

    @property
    def day_of_week(self) -> int:
        return (self.day - 1) % 7 + 1

    @property
    def prince(self) -> Character:
        for ch in self.party:
            if ch.is_prince:
                return ch
        raise RuntimeError("Prince Cal Arath missing from party")

    def memory(self, hex_id: str | None = None) -> HexMemory:
        hid = hex_id or self.current_hex
        if hid not in self.hex_memory:
            self.hex_memory[hid] = HexMemory()
        return self.hex_memory[hid]

    def effective_wit(self, for_negotiation: bool = False) -> int:
        w = self.wit_and_wiles
        if any(c.is_true_love for c in self.party):
            w += 1
        if any(c.is_elf for c in self.party):
            w += 1
        if any(c.has_item("e194") for c in self.party):
            w += 1
        if for_negotiation and any(c.has_item("e189") for c in self.party):
            w += 1
        return w

    def has_magic_user(self) -> bool:
        return any(c.is_magic_user and not c.is_dead for c in self.party)

    def has_cleric(self) -> bool:
        return any(c.is_cleric and not c.is_dead for c in self.party)

    def has_any_item(self, item_id: str) -> bool:
        return any(c.has_item(item_id) for c in self.party)

    def add_log(self, message: str, ref_id: str | None = None, category: str = "info") -> None:
        self.log.append(LogEntry(day=self.day, message=message, ref_id=ref_id, category=category))
        if len(self.log) > 400:
            self.log = self.log[-400:]

    def add_roll(self, rec: RollRecord) -> RollRecord:
        self.last_rolls.append(rec)
        if len(self.last_rolls) > 12:
            self.last_rolls = self.last_rolls[-12:]
        dice_txt = "+".join(str(d) for d in rec.dice)
        mod_txt = f"{rec.modifier:+d}" if rec.modifier else ""
        note_txt = f" [{rec.note}]" if rec.note else ""
        self.add_log(f"Roll {rec.formula} ({dice_txt}){mod_txt} = {rec.total} — {rec.reason}{note_txt}", category="dice")
        return rec

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "day": self.day,
            "max_days": self.max_days,
            "phase": self.phase,
            "current_hex": self.current_hex,
            "prev_hex": self.prev_hex,
            "across_river_from": self.across_river_from,
            "on_raft": self.on_raft,
            "raft_available_hex": self.raft_available_hex,
            "wit_and_wiles": self.wit_and_wiles,
            "gold": self.gold,
            "food": self.food,
            "party": [c.to_dict() for c in self.party],
            "mounts": [m.to_dict() for m in self.mounts],
            "caches": {k: v.to_dict() for k, v in self.caches.items()},
            "hex_memory": {k: v.to_dict() for k, v in self.hex_memory.items()},
            "remaining_moves": self.remaining_moves,
            "travel_mode": self.travel_mode,
            "air_max_moves": self.air_max_moves,
            "moved_today": self.moved_today,
            "rested_today": self.rested_today,
            "can_hunt_today": self.can_hunt_today,
            "free_food_tonight": self.free_food_tonight,
            "free_lodging_tonight": self.free_lodging_tonight,
            "hiding_today": self.hiding_today,
            "bad_going_active": self.bad_going_active,
            "rains_continuing": self.rains_continuing,
            "flooded_hex": self.flooded_hex,
            "impassable_return_hex": self.impassable_return_hex,
            "high_pass_return_hex": self.high_pass_return_hex,
            "chaos_days_left": self.chaos_days_left,
            "enslaved": self.enslaved,
            "enslaved_days": self.enslaved_days,
            "imprisoned_mode": self.imprisoned_mode,
            "dungeon_days": self.dungeon_days,
            "mark_of_cain": self.mark_of_cain,
            "kidnapped_daughter": self.kidnapped_daughter,
            "plague_wounds_per_day": self.plague_wounds_per_day,
            "god_pledge_deadline_day": self.god_pledge_deadline_day,
            "gateway_entries": self.gateway_entries,
            "known_secrets": list(self.known_secrets),
            "chaga_doses": self.chaga_doses,
            "foulbane_doses": self.foulbane_doses,
            "cavalry_escort_active": self.cavalry_escort_active,
            "desert_exhausted": self.desert_exhausted,
            "has_falcon_scout": self.has_falcon_scout,
            "true_love_separated": self.true_love_separated,
            "separated_love_name": self.separated_love_name,
            "minstrel_prevent_desertion_tonight": self.minstrel_prevent_desertion_tonight,
            "minstrel_power_available": self.minstrel_power_available,
            "healed_wounded_warrior_progress": self.healed_wounded_warrior_progress,
            "true_heir_in_party": self.true_heir_in_party,
            "letter_of_rec_target": self.letter_of_rec_target,
            "treasure_clue_hex": self.treasure_clue_hex,
            "combat": self.combat.to_dict() if self.combat else None,
            "continuation_stack": [f.to_dict() for f in self.continuation_stack],
            "deferred_queue": [d.to_dict() for d in self.deferred_queue],
            "post_upkeep_pending": self.post_upkeep_pending,
            "after_action_checked": self.after_action_checked,
            "last_rolls": [r.to_dict() for r in self.last_rolls],
            "recent_events": [e.to_dict() for e in self.recent_events],
            "log": [e.to_dict() for e in self.log],
            "outcome": self.outcome,
            "outcome_reason": self.outcome_reason,
            "errata": self.errata.to_dict(),
            "difficulty": self.difficulty.to_dict(),
            "rng": self.rng.to_dict(),
            "_next_uid": self._next_uid,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GameState:
        return cls(
            schema_version=int(data.get("schema_version", 1)),
            day=int(data["day"]),
            max_days=int(data.get("max_days", 70)),
            phase=data["phase"],
            current_hex=data["current_hex"],
            prev_hex=data.get("prev_hex"),
            across_river_from=data.get("across_river_from"),
            on_raft=bool(data.get("on_raft", False)),
            raft_available_hex=data.get("raft_available_hex"),
            wit_and_wiles=int(data["wit_and_wiles"]),
            gold=float(data["gold"]),
            food=int(data["food"]),
            party=[Character.from_dict(c) for c in data.get("party", [])],
            mounts=[Mount.from_dict(m) for m in data.get("mounts", [])],
            caches={k: CacheRecord.from_dict(v) for k, v in data.get("caches", {}).items()},
            hex_memory={k: HexMemory.from_dict(v) for k, v in data.get("hex_memory", {}).items()},
            remaining_moves=int(data.get("remaining_moves", 0)),
            travel_mode=data.get("travel_mode"),
            air_max_moves=int(data.get("air_max_moves", 3)),
            moved_today=bool(data.get("moved_today", False)),
            rested_today=bool(data.get("rested_today", False)),
            can_hunt_today=bool(data.get("can_hunt_today", True)),
            free_food_tonight=bool(data.get("free_food_tonight", False)),
            free_lodging_tonight=bool(data.get("free_lodging_tonight", False)),
            hiding_today=bool(data.get("hiding_today", False)),
            bad_going_active=bool(data.get("bad_going_active", False)),
            rains_continuing=bool(data.get("rains_continuing", False)),
            flooded_hex=data.get("flooded_hex"),
            impassable_return_hex=data.get("impassable_return_hex"),
            high_pass_return_hex=data.get("high_pass_return_hex"),
            chaos_days_left=int(data.get("chaos_days_left", 0)),
            enslaved=bool(data.get("enslaved", False)),
            enslaved_days=int(data.get("enslaved_days", 0)),
            imprisoned_mode=data.get("imprisoned_mode"),
            dungeon_days=int(data.get("dungeon_days", 0)),
            mark_of_cain=bool(data.get("mark_of_cain", False)),
            kidnapped_daughter=bool(data.get("kidnapped_daughter", False)),
            plague_wounds_per_day=int(data.get("plague_wounds_per_day", 0)),
            god_pledge_deadline_day=data.get("god_pledge_deadline_day"),
            gateway_entries=int(data.get("gateway_entries", 0)),
            known_secrets=list(data.get("known_secrets", [])),
            chaga_doses=int(data.get("chaga_doses", 0)),
            foulbane_doses=int(data.get("foulbane_doses", 0)),
            cavalry_escort_active=bool(data.get("cavalry_escort_active", False)),
            desert_exhausted=bool(data.get("desert_exhausted", False)),
            has_falcon_scout=bool(data.get("has_falcon_scout", False)),
            true_love_separated=bool(data.get("true_love_separated", False)),
            separated_love_name=data.get("separated_love_name"),
            minstrel_prevent_desertion_tonight=bool(data.get("minstrel_prevent_desertion_tonight", False)),
            minstrel_power_available=bool(data.get("minstrel_power_available", False)),
            healed_wounded_warrior_progress=int(data.get("healed_wounded_warrior_progress", 0)),
            true_heir_in_party=bool(data.get("true_heir_in_party", False)),
            letter_of_rec_target=data.get("letter_of_rec_target"),
            treasure_clue_hex=data.get("treasure_clue_hex"),
            combat=CombatState.from_dict(data["combat"]) if data.get("combat") else None,
            continuation_stack=[ContinuationFrame.from_dict(f) for f in data.get("continuation_stack", [])],
            deferred_queue=[DeferredEvent.from_dict(d) for d in data.get("deferred_queue", [])],
            post_upkeep_pending=bool(data.get("post_upkeep_pending", False)),
            after_action_checked=bool(data.get("after_action_checked", False)),
            last_rolls=[RollRecord.from_dict(r) for r in data.get("last_rolls", [])],
            recent_events=[LogEntry.from_dict(e) for e in data.get("recent_events", [])],
            log=[LogEntry.from_dict(e) for e in data.get("log", [])],
            outcome=data.get("outcome"),
            outcome_reason=data.get("outcome_reason"),
            errata=ErrataConfig.from_dict(data.get("errata")),
            difficulty=DifficultyConfig.from_dict(data.get("difficulty")),
            rng=DiceRoller.from_dict(data.get("rng", {})),
            _next_uid=int(data.get("_next_uid", 1)),
        )
