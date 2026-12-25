"""Economy, transport loads (r206), treasure rolling (r225/r226), caches (r214), and gifting."""

from __future__ import annotations

import math

from .data_loader import GameData
from .state import CacheRecord, Character, GameState, Item

ITEM_LOADS: dict[str, int] = {
    "e190": 1,           # Nerve Gas Bomb
    "dragons_eye": 1,    # e098
    "rocs_beak": 1,      # e099
}

SPECIAL_ITEM_NAMES: dict[str, str] = {
    "e180": "Healing Potion",
    "e181": "Cure Poison Vial",
    "e182": "Gift of Charm",
    "e183": "Endurance Sash",
    "e184": "Resistance Talisman",
    "e185": "Poison Drug",
    "e186": "Magic Sword",
    "e187": "Anti-poison Amulet",
    "e188": "Pegasus Mount",
    "e189": "Charisma Talisman",
    "e190": "Nerve Gas Bomb",
    "e191": "Resistance Ring",
    "e192": "Resurrection Necklace",
    "e193": "Shield of Light",
    "e194": "Royal Helm of the Northlands",
    "trollskin": "Trollskin",
    "dragons_eye": "Dragon's Eye",
    "rocs_beak": "Roc's Beak",
    "griffon_claws": "Griffon's Claws",
    "staff_of_command": "Staff of Command",
    "e141": "Hydra's Teeth",
    "e157": "Letter of Recommendation",
}


def make_item(item_id: str, uses: int | None = 1, meta: dict | None = None) -> Item:
    return Item(
        id=item_id,
        name=SPECIAL_ITEM_NAMES.get(item_id, item_id),
        load=ITEM_LOADS.get(item_id, 0),
        uses=uses,
        meta=dict(meta or {}),
    )


def party_load_summary(state: GameState) -> tuple[int, int]:
    """Return (current_loads, max_capacity) per r206."""
    food_loads = max(0, state.food)
    gold_loads = math.ceil(state.gold / 100.0) if state.gold > 0 else 0
    item_loads = sum(it.load for c in state.party for it in c.items)
    # Carried unconscious/collapsed people count as 20 loads
    carried_people_loads = sum(20 for c in state.party if not c.is_dead and c.is_unconscious and len(state.party) > 1)
    used = food_loads + gold_loads + item_loads + carried_people_loads

    char_cap = sum(c.carry_capacity for c in state.party if not c.is_dead and not c.is_unconscious)
    if state.desert_exhausted:
        char_cap //= 2

    mount_cap = 0
    for m in state.mounts:
        cap = m.base_capacity
        if state.desert_exhausted:
            cap //= 2
        rider_used = 20 if any(c.mount_id == m.id and not c.is_dead for c in state.party) else 0
        mount_cap += max(0, cap - rider_used)

    return used, char_cap + mount_cap


def can_add_mount(state: GameState, kind: str = "horse", winged: bool = False, untrained: bool = False) -> None:
    from .state import Mount

    m = Mount(id=state.next_uid("mnt"), kind=kind, winged=winged, untrained=untrained)
    state.mounts.append(m)
    # Auto-assign to first unmounted living non-giant character
    for c in state.party:
        if not c.is_dead and not c.is_giant and not c.is_wing_capable and c.mount_id is None:
            c.mount_id = m.id
            break


def all_party_mounted(state: GameState) -> bool:
    living = [c for c in state.party if not c.is_dead and not c.is_giant]
    return all(c.mount_id is not None or c.is_wing_capable for c in living) and not any(
        c.is_giant and not c.is_dead for c in state.party
    )


def all_party_winged(state: GameState) -> bool:
    mount_map = {m.id: m for m in state.mounts}
    living = [c for c in state.party if not c.is_dead]
    if any(c.is_giant for c in living):
        return False
    for c in living:
        if c.is_wing_capable:
            continue
        if c.mount_id is None:
            return False
        m = mount_map.get(c.mount_id)
        if m is None or not m.winged or m.starvation_days > 0:
            return False
    return True


def _nearest_wealth_code(table: dict, wealth_code: int) -> str:
    codes = sorted(int(k) for k in table["wealth_codes"].keys())
    best = min(codes, key=lambda c: abs(c - wealth_code))
    return str(best)


def roll_possession_line(state: GameState, data: GameData, line: str, no_pegasus_reroll: bool = False) -> str:
    """Roll 1d6 on r226 possession line A, B, or C."""
    entries = data.treasure_table["possession_lines"][line]
    for _ in range(10):
        rec = state.add_roll(state.rng.d6(reason=f"r226 possession line {line}"))
        item_id = entries[rec.total - 1]
        if no_pegasus_reroll and item_id == "e188":
            continue
        grant_item(state, item_id)
        return item_id
    return entries[0]


def grant_item(state: GameState, item_id: str, recipient: Character | None = None) -> None:
    if item_id == "e188":
        can_add_mount(state, kind="pegasus", winged=True)
        state.add_log("Gained Pegasus winged mount (e188)!", ref_id="e188", category="event")
        return
    target = recipient or state.prince
    it = make_item(item_id, uses=None if item_id in ("e183", "e186", "e194") else 1)
    target.items.append(it)
    state.add_log(f"{target.name} acquired {it.name} ({item_id}).", ref_id=item_id, category="event")


def roll_treasure(state: GameState, data: GameData, wealth_code: int, reason: str = "treasure") -> tuple[int, list[str]]:
    """Roll 1d6 on r226 Treasure Table; returns (gold_gained, item_ids_gained)."""
    if wealth_code <= 0:
        return 0, []
    key = _nearest_wealth_code(data.treasure_table, wealth_code)
    rec = state.add_roll(state.rng.d6(reason=f"r226 wealth {wealth_code} ({reason})"))
    raw_entry = data.treasure_table["wealth_codes"][key][rec.total - 1]

    items: list[str] = []
    if "+" in raw_entry:
        gold_str, line = raw_entry.split("+", 1)
        gold_val = int(gold_str)
        items.append(roll_possession_line(state, data, line.strip()))
    else:
        gold_val = int(raw_entry)

    if gold_val > 0:
        state.gold += gold_val
        state.add_log(f"Acquired {gold_val} gold ({reason}).", ref_id="r226", category="event")
        _check_looter_shares(state, gold_val)
    return gold_val, items


def _check_looter_shares(state: GameState, new_gold: float) -> None:
    """Looters (r331/r340) demand an equal share of new gold; simplify by warning/deducting flag if unpaid."""
    looters = [c for c in state.party if not c.is_dead and c.is_looter]
    if not looters or new_gold <= 0:
        return
    # Pay equal shares automatically from the haul so looters stay loyal unless player splits manually
    share = new_gold / (len(looters) + 1)
    total_paid = share * len(looters)
    if state.gold >= total_paid:
        state.gold -= total_paid
        for looter in looters:
            looter.personal_gold += share
        state.add_log(f"Shared {total_paid:.1f} gp equally with {len(looters)} looter(s) (r331/r340).", ref_id="r340", category="event")


def place_cache(state: GameState, gold: float = 0.0, item_ids: list[str] | None = None) -> None:
    """Place gold and/or non-food possessions into a hidden cache in the current hex (r214)."""
    gold = min(gold, state.gold)
    state.gold -= gold
    rec = state.caches.get(state.current_hex) or CacheRecord(hex_id=state.current_hex)
    rec.gold += gold
    if item_ids:
        for iid in item_ids:
            it = state.prince.remove_item(iid)
            if it:
                rec.items.append(it)
    state.caches[state.current_hex] = rec
    state.add_log(f"Cached {gold:.0f} gp and {len(item_ids or [])} item(s) at {state.current_hex}.", ref_id="r214", category="event")


def recover_cache(state: GameState) -> None:
    """Execute r214 cache recovery roll after clearing terrain event."""
    rec = state.caches.get(state.current_hex)
    if not rec:
        state.add_log("No cache is recorded in this hex.", ref_id="r214")
        return
    roll = state.add_roll(state.rng.d6(reason="r214 search for cache"))
    if roll.total <= 4:
        state.gold += rec.gold
        state.prince.items.extend(rec.items)
        state.add_log(
            f"Recovered cache at {state.current_hex}: {rec.gold:.0f} gp, {len(rec.items)} item(s)!",
            ref_id="r214",
            category="event",
        )
        del state.caches[state.current_hex]
    elif roll.total == 5:
        state.add_log("Landmarks vanished; could not find cache today (may try again).", ref_id="r214", category="event")
    else:
        del state.caches[state.current_hex]
        state.add_log("Cache found, but it has been looted! Nothing remains.", ref_id="r214", category="event")
