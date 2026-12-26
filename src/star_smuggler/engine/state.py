"""JSON-serializable game state, entities, prompts, and StepResult for Star Smuggler."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .config import DifficultyConfig
from .dice import RollRecord


@dataclass
class Character:
    id: str
    name: str
    role: str = "captain"  # "captain" | "pilot" | "gunner" | "engineer" | "medic" | "muscle"
    marksmanship: int = 5
    hand_to_hand: int = 6
    max_endurance: int = 10
    wounds: int = 0
    weapon: str | None = "sidearm"
    weapon_tech: int = 1
    has_suit: bool = True
    daily_wage: int = 0
    is_duke: bool = False

    @property
    def current_endurance(self) -> int:
        return self.max_endurance - self.wounds

    @property
    def is_disabled(self) -> bool:
        return self.current_endurance == 0

    @property
    def is_dead(self) -> bool:
        return self.current_endurance < 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "marksmanship": self.marksmanship,
            "hand_to_hand": self.hand_to_hand,
            "max_endurance": self.max_endurance,
            "wounds": self.wounds,
            "weapon": self.weapon,
            "weapon_tech": self.weapon_tech,
            "has_suit": self.has_suit,
            "daily_wage": self.daily_wage,
            "is_duke": self.is_duke,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Character:
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            role=str(data.get("role", "muscle")),
            marksmanship=int(data.get("marksmanship", 4)),
            hand_to_hand=int(data.get("hand_to_hand", 4)),
            max_endurance=int(data.get("max_endurance", 6)),
            wounds=int(data.get("wounds", 0)),
            weapon=data.get("weapon"),
            weapon_tech=int(data.get("weapon_tech", 1)),
            has_suit=bool(data.get("has_suit", False)),
            daily_wage=int(data.get("daily_wage", 0)),
            is_duke=bool(data.get("is_duke", False)),
        )


@dataclass
class Starship:
    name: str = "Antelope"
    hull_hits: int = 0
    max_hull: int = 6
    hypercharges: int = 4  # Max 6 (r212b)
    max_hypercharges: int = 6
    guns_installed: bool = True
    guns_tech: int = 1
    has_boat: bool = False
    has_skimmer: bool = False
    broken_systems: list[str] = field(default_factory=list)
    cargo: dict[str, int] = field(default_factory=dict)          # main hold (60 CU)
    secret_holds: dict[str, int] = field(default_factory=dict)   # 6 concealed 1-CU bays
    max_cargo_cu: int = 60
    max_secret_cu: int = 6

    @property
    def is_destroyed(self) -> bool:
        return self.hull_hits >= self.max_hull

    @property
    def drive_broken(self) -> bool:
        return "drives" in self.broken_systems

    def total_cargo_items(self, item_id: str) -> int:
        return int(self.cargo.get(item_id, 0)) + int(self.secret_holds.get(item_id, 0))

    def add_item(self, item_id: str, qty: int = 1, secret: bool = False) -> None:
        if qty <= 0:
            return
        if item_id == "hc":
            self.hypercharges = min(self.max_hypercharges, self.hypercharges + qty)
            return
        bucket = self.secret_holds if secret else self.cargo
        bucket[item_id] = int(bucket.get(item_id, 0)) + qty

    def remove_item(self, item_id: str, qty: int = 1) -> int:
        if qty <= 0:
            return 0
        if item_id == "hc":
            take = min(self.hypercharges, qty)
            self.hypercharges -= take
            return take
        removed = 0
        for bucket in (self.cargo, self.secret_holds):
            have = int(bucket.get(item_id, 0))
            if have > 0 and removed < qty:
                take = min(have, qty - removed)
                new_val = have - take
                if new_val <= 0:
                    bucket.pop(item_id, None)
                else:
                    bucket[item_id] = new_val
                removed += take
        return removed

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "hull_hits": self.hull_hits,
            "max_hull": self.max_hull,
            "hypercharges": self.hypercharges,
            "max_hypercharges": self.max_hypercharges,
            "guns_installed": self.guns_installed,
            "guns_tech": self.guns_tech,
            "has_boat": self.has_boat,
            "has_skimmer": self.has_skimmer,
            "broken_systems": list(self.broken_systems),
            "cargo": dict(self.cargo),
            "secret_holds": dict(self.secret_holds),
            "max_cargo_cu": self.max_cargo_cu,
            "max_secret_cu": self.max_secret_cu,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Starship:
        return cls(
            name=str(data.get("name", "Antelope")),
            hull_hits=int(data.get("hull_hits", 0)),
            max_hull=int(data.get("max_hull", 6)),
            hypercharges=int(data.get("hypercharges", 4)),
            max_hypercharges=int(data.get("max_hypercharges", 6)),
            guns_installed=bool(data.get("guns_installed", True)),
            guns_tech=int(data.get("guns_tech", 1)),
            has_boat=bool(data.get("has_boat", False)),
            has_skimmer=bool(data.get("has_skimmer", False)),
            broken_systems=[str(s) for s in data.get("broken_systems", [])],
            cargo={str(k): int(v) for k, v in data.get("cargo", {}).items()},
            secret_holds={str(k): int(v) for k, v in data.get("secret_holds", {}).items()},
            max_cargo_cu=int(data.get("max_cargo_cu", 60)),
            max_secret_cu=int(data.get("max_secret_cu", 6)),
        )


@dataclass
class EnemyUnit:
    name: str
    marksmanship: int
    hand_to_hand: int
    max_endurance: int
    wounds: int = 0
    weapon_tech: int = 1
    reward: int = 60

    @property
    def current_endurance(self) -> int:
        return self.max_endurance - self.wounds

    @property
    def is_out(self) -> bool:
        return self.current_endurance <= 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "marksmanship": self.marksmanship,
            "hand_to_hand": self.hand_to_hand,
            "max_endurance": self.max_endurance,
            "wounds": self.wounds,
            "weapon_tech": self.weapon_tech,
            "reward": self.reward,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EnemyUnit:
        return cls(
            name=str(data["name"]),
            marksmanship=int(data.get("marksmanship", 4)),
            hand_to_hand=int(data.get("hand_to_hand", 4)),
            max_endurance=int(data.get("max_endurance", 6)),
            wounds=int(data.get("wounds", 0)),
            weapon_tech=int(data.get("weapon_tech", 1)),
            reward=int(data.get("reward", 60)),
        )


@dataclass
class CombatState:
    source_event: str
    title: str
    enemies: list[EnemyUnit] = field(default_factory=list)
    round_num: int = 1
    is_space_combat: bool = False
    can_surrender: bool = True
    surrender_jail: bool = False
    reward_sees: int = 0

    @property
    def active_enemies(self) -> list[EnemyUnit]:
        return [e for e in self.enemies if not e.is_out]

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_event": self.source_event,
            "title": self.title,
            "enemies": [e.to_dict() for e in self.enemies],
            "round_num": self.round_num,
            "is_space_combat": self.is_space_combat,
            "can_surrender": self.can_surrender,
            "surrender_jail": self.surrender_jail,
            "reward_sees": self.reward_sees,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CombatState:
        return cls(
            source_event=str(data.get("source_event", "")),
            title=str(data.get("title", "Ambush")),
            enemies=[EnemyUnit.from_dict(e) for e in data.get("enemies", [])],
            round_num=int(data.get("round_num", 1)),
            is_space_combat=bool(data.get("is_space_combat", False)),
            can_surrender=bool(data.get("can_surrender", True)),
            surrender_jail=bool(data.get("surrender_jail", False)),
            reward_sees=int(data.get("reward_sees", 0)),
        )


@dataclass
class TradeOffer:
    source_event: str
    title: str
    item_id: str
    item_name: str
    buy_price: int
    sell_price: int
    max_buy_qty: int = 4
    illegal: bool = False
    price_multiplier: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_event": self.source_event,
            "title": self.title,
            "item_id": self.item_id,
            "item_name": self.item_name,
            "buy_price": self.buy_price,
            "sell_price": self.sell_price,
            "max_buy_qty": self.max_buy_qty,
            "illegal": self.illegal,
            "price_multiplier": self.price_multiplier,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TradeOffer:
        return cls(
            source_event=str(data.get("source_event", "")),
            title=str(data.get("title", "Trade Offer")),
            item_id=str(data.get("item_id", "ore")),
            item_name=str(data.get("item_name", "Cargo")),
            buy_price=int(data.get("buy_price", 100)),
            sell_price=int(data.get("sell_price", 100)),
            max_buy_qty=int(data.get("max_buy_qty", 4)),
            illegal=bool(data.get("illegal", False)),
            price_multiplier=float(data.get("price_multiplier", 1.0)),
        )


@dataclass
class CacheRecord:
    node_id: str
    sys_id: str
    terrain: str
    day_placed: int
    cash: int = 0
    items: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "sys_id": self.sys_id,
            "terrain": self.terrain,
            "day_placed": self.day_placed,
            "cash": self.cash,
            "items": dict(self.items),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CacheRecord:
        return cls(
            node_id=str(data["node_id"]),
            sys_id=str(data["sys_id"]),
            terrain=str(data.get("terrain", "Asteroids")),
            day_placed=int(data.get("day_placed", 1)),
            cash=int(data.get("cash", 0)),
            items={str(k): int(v) for k, v in data.get("items", {}).items()},
        )


@dataclass
class LogEntry:
    day: int
    hour: int
    category: str  # "travel" | "hyperjump" | "contact" | "event" | "combat" | "trade" | "bank" | "loan" | "rrr" | "jail" | "stasis" | "dice" | "victory" | "defeat"
    message: str
    ref_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "day": self.day,
            "hour": self.hour,
            "category": self.category,
            "message": self.message,
            "ref_id": self.ref_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LogEntry:
        return cls(
            day=int(data.get("day", 1)),
            hour=int(data.get("hour", 0)),
            category=str(data.get("category", "event")),
            message=str(data.get("message", "")),
            ref_id=data.get("ref_id"),
        )


@dataclass
class PromptOption:
    id: str
    label: str
    detail: str = ""
    enabled: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "detail": self.detail,
            "enabled": self.enabled,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PromptOption:
        return cls(
            id=str(data["id"]),
            label=str(data["label"]),
            detail=str(data.get("detail", "")),
            enabled=bool(data.get("enabled", True)),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass
class Prompt:
    kind: str  # "action" | "node_select" | "choice" | "combat" | "trade" | "end_game"
    title: str
    body: str
    options: list[PromptOption] = field(default_factory=list)
    rule_ref: str | None = None
    event_id: str | None = None
    context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "title": self.title,
            "body": self.body,
            "options": [o.to_dict() for o in self.options],
            "rule_ref": self.rule_ref,
            "event_id": self.event_id,
            "context": dict(self.context),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Prompt:
        return cls(
            kind=str(data["kind"]),
            title=str(data.get("title", "")),
            body=str(data.get("body", "")),
            options=[PromptOption.from_dict(o) for o in data.get("options", [])],
            rule_ref=data.get("rule_ref"),
            event_id=data.get("event_id"),
            context=dict(data.get("context", {})),
        )


@dataclass
class StepResult:
    state: GameState
    prompt: Prompt
    new_logs: list[LogEntry] = field(default_factory=list)
    rolls: list[RollRecord] = field(default_factory=list)
    day_advanced: bool = False


@dataclass
class GameState:
    seed: int
    config: DifficultyConfig
    connection_pattern: str = "1"
    day: int = 1
    hours_left: int = 10
    phase: str = "action"  # "action" | "event" | "combat" | "trade" | "jail" | "ended"
    cunning: int = 3
    current_system: str = "regari"
    current_node: str = "regari_p1R_spaceport"
    travel_mode: str = "starship"  # "foot" | "commercial" | "skimmer" | "boat" | "shuttle" | "starship"
    ship_location: str = "regari_p1R_spaceport"
    money_on_hand: int = 1_500
    bank_accounts: dict[str, int] = field(default_factory=dict)
    papers_type: str = "real"  # "real" | "forged" | "none"
    loan_principal: int = 120_000
    loan_interest_due: int = 300
    loan_in_default: bool = False
    loan_default_days_left: int = 0
    total_interest_paid: int = 0
    total_principal_paid: int = 0
    wanted_systems: list[str] = field(default_factory=list)
    consecutive_contact_days: dict[str, int] = field(default_factory=dict)
    last_contact_node: str | None = None
    in_jail: bool = False
    jail_days: int = 0
    times_jailed: int = 0
    times_in_stasis: int = 0
    total_fights_won: int = 0
    total_fights_lost: int = 0
    total_jumps: int = 0
    total_trades: int = 0
    enemies_encountered: dict[str, int] = field(default_factory=dict)
    events_seen: dict[str, int] = field(default_factory=dict)
    crew: list[Character] = field(default_factory=list)
    ship: Starship = field(default_factory=Starship)
    caches: list[CacheRecord] = field(default_factory=list)
    combat: CombatState | None = None
    active_trade: TradeOffer | None = None
    pending_prompt: Prompt | None = None
    used_ship_today: bool = False
    used_weapons_today: bool = False
    log: list[LogEntry] = field(default_factory=list)
    last_rolls: list[RollRecord] = field(default_factory=list)
    outcome: str | None = None  # None | "victory" | "defeat"
    outcome_reason: str = ""
    short_outcome: str = ""
    rng_state_json: str | None = None

    @property
    def week(self) -> int:
        return ((self.day - 1) // 10) + 1

    @property
    def day_of_week(self) -> int:
        return ((self.day - 1) % 10) + 1

    @property
    def duke(self) -> Character:
        for ch in self.crew:
            if ch.is_duke:
                return ch
        return self.crew[0]

    @property
    def total_bank(self) -> int:
        return sum(self.bank_accounts.values())

    @property
    def total_wealth(self) -> int:
        return self.money_on_hand + self.total_bank

    @property
    def current_bank_balance(self) -> int:
        return int(self.bank_accounts.get(self.current_system, 0))

    @property
    def is_wanted_here(self) -> bool:
        return self.current_system in self.wanted_systems

    def add_log(self, message: str, category: str = "event", ref_id: str | None = None) -> LogEntry:
        entry = LogEntry(
            day=self.day,
            hour=max(0, 10 - self.hours_left),
            category=category,
            message=message,
            ref_id=ref_id,
        )
        self.log.append(entry)
        return entry

    def record_event_seen(self, event_id: str) -> None:
        self.events_seen[event_id] = int(self.events_seen.get(event_id, 0)) + 1

    def record_enemy(self, name: str, count: int = 1) -> None:
        clean = name.strip() or "Unknown Foe"
        self.enemies_encountered[clean] = int(self.enemies_encountered.get(clean, 0)) + max(1, count)

    def to_dict(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "config": self.config.to_dict(),
            "connection_pattern": self.connection_pattern,
            "day": self.day,
            "hours_left": self.hours_left,
            "phase": self.phase,
            "cunning": self.cunning,
            "current_system": self.current_system,
            "current_node": self.current_node,
            "travel_mode": self.travel_mode,
            "ship_location": self.ship_location,
            "money_on_hand": self.money_on_hand,
            "bank_accounts": dict(self.bank_accounts),
            "papers_type": self.papers_type,
            "loan_principal": self.loan_principal,
            "loan_interest_due": self.loan_interest_due,
            "loan_in_default": self.loan_in_default,
            "loan_default_days_left": self.loan_default_days_left,
            "total_interest_paid": self.total_interest_paid,
            "total_principal_paid": self.total_principal_paid,
            "wanted_systems": list(self.wanted_systems),
            "consecutive_contact_days": dict(self.consecutive_contact_days),
            "last_contact_node": self.last_contact_node,
            "in_jail": self.in_jail,
            "jail_days": self.jail_days,
            "times_jailed": self.times_jailed,
            "times_in_stasis": self.times_in_stasis,
            "total_fights_won": self.total_fights_won,
            "total_fights_lost": self.total_fights_lost,
            "total_jumps": self.total_jumps,
            "total_trades": self.total_trades,
            "enemies_encountered": dict(self.enemies_encountered),
            "events_seen": dict(self.events_seen),
            "crew": [c.to_dict() for c in self.crew],
            "ship": self.ship.to_dict(),
            "caches": [c.to_dict() for c in self.caches],
            "combat": self.combat.to_dict() if self.combat else None,
            "active_trade": self.active_trade.to_dict() if self.active_trade else None,
            "pending_prompt": self.pending_prompt.to_dict() if self.pending_prompt else None,
            "used_ship_today": self.used_ship_today,
            "used_weapons_today": self.used_weapons_today,
            "log": [e.to_dict() for e in self.log],
            "last_rolls": [r.to_dict() for r in self.last_rolls],
            "outcome": self.outcome,
            "outcome_reason": self.outcome_reason,
            "short_outcome": self.short_outcome,
            "rng_state_json": self.rng_state_json,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GameState:
        return cls(
            seed=int(data["seed"]),
            config=DifficultyConfig.from_dict(data.get("config", {})),
            connection_pattern=str(data.get("connection_pattern", "1")),
            day=int(data.get("day", 1)),
            hours_left=int(data.get("hours_left", 10)),
            phase=str(data.get("phase", "action")),
            cunning=int(data.get("cunning", 3)),
            current_system=str(data.get("current_system", "regari")),
            current_node=str(data.get("current_node", "regari_p1R_spaceport")),
            travel_mode=str(data.get("travel_mode", "starship")),
            ship_location=str(data.get("ship_location", "regari_p1R_spaceport")),
            money_on_hand=int(data.get("money_on_hand", 0)),
            bank_accounts={str(k): int(v) for k, v in data.get("bank_accounts", {}).items()},
            papers_type=str(data.get("papers_type", "real")),
            loan_principal=int(data.get("loan_principal", 120_000)),
            loan_interest_due=int(data.get("loan_interest_due", 300)),
            loan_in_default=bool(data.get("loan_in_default", False)),
            loan_default_days_left=int(data.get("loan_default_days_left", 0)),
            total_interest_paid=int(data.get("total_interest_paid", 0)),
            total_principal_paid=int(data.get("total_principal_paid", 0)),
            wanted_systems=[str(x) for x in data.get("wanted_systems", [])],
            consecutive_contact_days={str(k): int(v) for k, v in data.get("consecutive_contact_days", {}).items()},
            last_contact_node=data.get("last_contact_node"),
            in_jail=bool(data.get("in_jail", False)),
            jail_days=int(data.get("jail_days", 0)),
            times_jailed=int(data.get("times_jailed", 0)),
            times_in_stasis=int(data.get("times_in_stasis", 0)),
            total_fights_won=int(data.get("total_fights_won", 0)),
            total_fights_lost=int(data.get("total_fights_lost", 0)),
            total_jumps=int(data.get("total_jumps", 0)),
            total_trades=int(data.get("total_trades", 0)),
            enemies_encountered={str(k): int(v) for k, v in data.get("enemies_encountered", {}).items()},
            events_seen={str(k): int(v) for k, v in data.get("events_seen", {}).items()},
            crew=[Character.from_dict(c) for c in data.get("crew", [])],
            ship=Starship.from_dict(data.get("ship", {})),
            caches=[CacheRecord.from_dict(c) for c in data.get("caches", [])],
            combat=CombatState.from_dict(data["combat"]) if data.get("combat") else None,
            active_trade=TradeOffer.from_dict(data["active_trade"]) if data.get("active_trade") else None,
            pending_prompt=Prompt.from_dict(data["pending_prompt"]) if data.get("pending_prompt") else None,
            used_ship_today=bool(data.get("used_ship_today", False)),
            used_weapons_today=bool(data.get("used_weapons_today", False)),
            log=[LogEntry.from_dict(e) for e in data.get("log", [])],
            last_rolls=[RollRecord.from_dict(r) for r in data.get("last_rolls", [])],
            outcome=data.get("outcome"),
            outcome_reason=str(data.get("outcome_reason", "")),
            short_outcome=str(data.get("short_outcome", "")),
            rng_state_json=data.get("rng_state_json"),
        )

    def clone(self) -> GameState:
        return GameState.from_dict(json.loads(json.dumps(self.to_dict())))

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    @classmethod
    def from_json(cls, raw: str) -> GameState:
        return cls.from_dict(json.loads(raw))
