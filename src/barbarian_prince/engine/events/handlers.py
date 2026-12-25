"""Complete event & resolution dispatcher covering e001-e166, e180-e195, and r300-r343."""

from __future__ import annotations

from ..combat import start_combat
from ..data_loader import GameData
from ..economy import can_add_mount, grant_item, roll_possession_line, roll_treasure
from ..state import (
    Character,
    ContinuationFrame,
    DeferredEvent,
    EnemyUnit,
    GameState,
    Prompt,
    PromptOption,
)
from ..travel import random_escape_hex
from ..victory import check_prince_death, trigger_defeat, trigger_victory


def _spawn_enemies(state: GameState, name: str, cs: int, end: int, wealth: int, count: int, **flags) -> list[EnemyUnit]:
    return [
        EnemyUnit(
            id=state.next_uid("en"),
            name=f"{name}" if count == 1 else f"{name} #{i+1}",
            combat_skill=cs,
            max_endurance=end,
            wealth_code=wealth,
            **flags,
        )
        for i in range(max(1, count))
    ]


def _make_prompt(state: GameState, data: GameData, event_id: str, options: list[PromptOption], extra_text: str = "") -> Prompt:
    base = data.event_text(event_id)
    text = f"{base}\n\n{extra_text}".strip() if extra_text else base
    return Prompt(
        kind="choice",
        title=f"{event_id} — {data.event_title(event_id)}",
        text=text,
        ref_id=event_id,
        options=options,
    )


def _push(state: GameState, handler_id: str, step: str = "start", **locals_data) -> None:
    state.continuation_stack.append(ContinuationFrame(handler_id=handler_id, step=step, locals=locals_data))
    state.phase = "event"


def _pop(state: GameState) -> None:
    if state.continuation_stack:
        state.continuation_stack.pop()
    if state.combat is None and state.outcome is None and not state.continuation_stack:
        state.pending_prompt = None


def _resolve_r_rule(state: GameState, data: GameData, event_id: str, raw_rule: str, enemies: list[EnemyUnit], unit_info: dict) -> None:
    """Resolve recurring resolution rules r300-r342, bribes, recruitment, escape, hide, and combat."""
    amount = 0
    rule_id = raw_rule
    if ":" in raw_rule:
        rule_id, amt_str = raw_rule.split(":", 1)
        amount = int(amt_str)

    rule_id, note = state.errata.resolve_ref(rule_id)
    if note:
        state.add_log(f"[{note}]", ref_id=event_id, category="errata")

    wit = state.effective_wit(for_negotiation=True)

    # Direct event chain (e.g. e024, e022, e072)
    if rule_id.startswith("e"):
        trigger_event(state, data, rule_id)
        return

    # Combat rules r300-r310, r330
    if rule_id in ("r300", "r301", "r302", "r303", "r304", "r305", "r306", "r307", "r308", "r309", "r310", "r330"):
        state.remaining_moves = 0
        start_combat(state, data, event_id, enemies, rule_id=rule_id)
        return

    # Pass / end encounter
    if rule_id == "r325":
        state.add_log("Encounter ends peacefully; they let you pass.", ref_id="r325", category="event")
        return

    if rule_id in ("r326", "r327", "r328", "r329"):
        r = state.add_roll(state.rng.d6(reason=f"{rule_id} talk past check"))
        passed = (wit >= r.total) if rule_id in ("r326", "r327") else (wit > r.total)
        if passed:
            state.add_log("You talk your way past!", ref_id=rule_id, category="event")
            return
        start_combat(state, data, event_id, enemies, rule_id="r330")
        return

    # Escape rules r311-r315
    if rule_id == "r311":
        random_escape_hex(state, data, can_fly=False)
        return
    if rule_id in ("r312", "r313"):
        can_fly = rule_id == "r313"
        random_escape_hex(state, data, can_fly=can_fly)
        return
    if rule_id in ("r314", "r315"):
        r = state.add_roll(state.rng.d6(reason=f"{rule_id} escape check"))
        passed = (wit >= r.total) if rule_id == "r314" else (wit > r.total)
        if passed:
            random_escape_hex(state, data, can_fly=False)
        else:
            state.add_log("Failed to slip away! Forced into battle.", ref_id=rule_id, category="event")
            start_combat(state, data, event_id, enemies, rule_id="r330")
        return

    # Hide rules r316-r320
    if rule_id in ("r316", "r317", "r318", "r319", "r320"):
        ok = True
        if rule_id in ("r317", "r318"):
            r = state.add_roll(state.rng.d6(reason=f"{rule_id} hide check"))
            ok = (wit >= r.total) if rule_id == "r317" else (wit > r.total)
        elif rule_id in ("r319", "r320"):
            r = state.add_roll(state.rng.d6(reason=f"{rule_id} cover check"))
            ok = (len(state.party) <= r.total) if rule_id == "r319" else (len(state.party) < r.total)
        if ok:
            state.hiding_today = True
            state.remaining_moves = 0
            state.add_log("Your party hides safely until tomorrow (r218b).", ref_id="r218b", category="event")
        else:
            start_combat(state, data, event_id, enemies, rule_id="r330")
        return

    # Bribe to pass r321-r324
    if rule_id in ("r321", "r322", "r323", "r324"):
        if state.gold >= amount:
            state.gold -= amount
            state.add_log(f"Paid {amount} gp bribe to pass ({rule_id}).", ref_id=rule_id, category="event")
            return
        state.add_log(f"Cannot afford {amount} gp bribe — they attack!", ref_id=rule_id, category="event")
        start_combat(state, data, event_id, enemies, rule_id="r307" if rule_id == "r324" else "r330")
        return

    # Recruitment / Conversation rules r331-r342
    if rule_id in ("r331", "r332", "r333", "r334", "r335", "r336", "r337", "r338", "r339", "r340"):
        _resolve_recruit(state, data, event_id, rule_id, amount, enemies, unit_info)
        return

    if rule_id == "r341":
        state.remaining_moves = 0
        rec = state.add_roll(state.rng.d2d6(reason="r341 extended conversation"))
        entry = data.action_tables["r341_conversation"][str(rec.total)]
        if entry.get("code") == "assassin":
            state.add_log("A hired assassin lunges at you!", ref_id="r341", category="combat")
            start_combat(
                state,
                data,
                "r341",
                _spawn_enemies(state, "Assassin", 6, 5, 12, 1, target_prince_only=True),
                rule_id="r310",
            )
            return
        _resolve_r_rule(state, data, event_id, entry["rule"] + (f":{entry['amount']}" if "amount" in entry else ""), enemies, unit_info)
        return

    if rule_id == "r342":
        rec = state.add_roll(state.rng.d2d6(reason="r342 general inquiry"))
        entry = data.action_tables["r342_inquiry"][str(rec.total)]
        if entry.get("code") == "talk_further_choice":
            _resolve_r_rule(state, data, event_id, "r341", enemies, unit_info)
            return
        _resolve_r_rule(state, data, event_id, entry["rule"], enemies, unit_info)
        return


def _resolve_recruit(
    state: GameState,
    data: GameData,
    event_id: str,
    rule_id: str,
    amount: int,
    enemies: list[EnemyUnit],
    unit_info: dict,
) -> None:
    wit = state.effective_wit(for_negotiation=True)
    name = str(unit_info.get("name", data.event_title(event_id)))
    cs = int(unit_info.get("cs", enemies[0].combat_skill if enemies else 4))
    end = int(unit_info.get("end", enemies[0].max_endurance if enemies else 4))
    count = max(1, len(enemies))
    wage = 0.0
    looter = False
    escapee = False
    join = False

    if rule_id == "r334":
        join = True
    elif rule_id == "r335":
        join, escapee = True, True
    elif rule_id == "r331":
        if state.gold >= amount:
            state.gold -= amount
            join, looter = True, True
        else:
            state.add_log(f"Declined {amount} gp demand ({rule_id}); they leave.", ref_id=rule_id)
    elif rule_id == "r332":
        if state.gold >= amount:
            state.gold -= amount
            join, wage = True, 2.0
    elif rule_id == "r333":
        if state.gold >= 2:
            state.gold -= 2
            join, wage = True, 2.0
            count = 1
    elif rule_id == "r336":
        r = state.add_roll(state.rng.d6(reason="r336 plead comrades"))
        join = wit >= r.total
    elif rule_id == "r337":
        r = state.add_roll(state.rng.d6(reason="r337 plead comrades"))
        if wit > r.total:
            join = True
        else:
            sub = state.add_roll(state.rng.d6(reason="r337 reaction"))
            if sub.total == 2:
                start_combat(state, data, event_id, enemies, rule_id="r330")
                return
            if sub.total == 3:
                _resolve_r_rule(state, data, event_id, "r340", enemies, unit_info)
                return
    elif rule_id in ("r338", "r339"):
        r = state.add_roll(state.rng.d6(reason=f"{rule_id} convince hirelings"))
        if (wit >= r.total) if rule_id == "r338" else (wit > r.total):
            w = 1.0 if (rule_id == "r338" and wit > r.total) else 2.0
            if state.gold >= w:
                state.gold -= w
                join, wage, count = True, w, 1
    elif rule_id == "r340":
        r = state.add_roll(state.rng.d6(reason="r340 looter check"))
        if wit >= r.total:
            join, looter = True, True
        else:
            sub = state.add_roll(state.rng.d6(reason="r340 failed looter reaction"))
            if sub.total <= 2:
                for e in enemies:
                    e.target_prince_only = True
                start_combat(state, data, event_id, enemies, rule_id="r307")
                return
            if sub.total <= 4:
                start_combat(state, data, event_id, enemies, rule_id="r330")
                return

    if join:
        gid = state.next_uid("grp") if unit_info.get("group_bond") else None
        for i in range(count):
            ch = Character(
                id=state.next_uid("chr"),
                name=name if count == 1 else f"{name} #{i+1}",
                combat_skill=cs,
                max_endurance=end,
                daily_wage=wage,
                is_looter=looter,
                is_escapee=escapee,
                is_cleric=bool(unit_info.get("cleric", False)),
                is_elf=(event_id == "e007" or event_id == "e071"),
                is_dwarf=(event_id == "e006" or event_id == "e058"),
                is_giant=(event_id == "e118"),
                is_wing_capable=(event_id in ("e101", "e116", "e117")),
                group_id=gid,
            )
            state.party.append(ch)
            if unit_info.get("mounted"):
                can_add_mount(state, kind="horse")
        state.add_log(f"{count}x {name} joined your party ({rule_id})!", ref_id=rule_id, category="event")
        if event_id == "e023":
            trigger_event(state, data, "e025")
    else:
        state.add_log(f"{name} parts ways and leaves.", ref_id=rule_id, category="event")


def _roll_enemy_group_for_event(state: GameState, event_id: str) -> tuple[list[EnemyUnit], dict]:
    if event_id == "e002":
        n = state.add_roll(state.rng.d6(reason="e002 Royal Guards count")).total
        return _spawn_enemies(state, "Royal Guardsman", 5, 4, 4, n, mounted=True), {"name": "Royal Guardsman", "cs": 5, "end": 4, "mounted": True}
    if event_id == "e003":
        return _spawn_enemies(state, "Swordsman", 6, 6, 7, 1, mounted=True), {"name": "Swordsman", "cs": 6, "end": 6, "mounted": True}
    if event_id == "e004":
        n = state.add_roll(state.rng.d6(reason="e004 mercenary troopers")).total
        leader = _spawn_enemies(state, "Mercenary Leader", 6, 6, 50, 1, mounted=True)
        troopers = _spawn_enemies(state, "Mercenary", 5, 4, 4, n, mounted=(n <= 2))
        return leader + troopers, {"name": "Mercenary", "cs": 5, "end": 4}
    if event_id == "e005":
        n = state.add_roll(state.rng.d6(modifier=1, reason="e005 Amazons count")).total
        return _spawn_enemies(state, "Amazon", 6, 5, 4, n), {"name": "Amazon", "cs": 6, "end": 5, "group_bond": True}
    if event_id == "e006":
        r = state.add_roll(state.rng.d6(reason="e006 Dwarf friends")).total
        if r <= 3:
            return _spawn_enemies(state, "Dwarf Warrior", 6, 7, 21, 1), {"name": "Dwarf Warrior", "cs": 6, "end": 7}
        if r == 4:
            return (
                _spawn_enemies(state, "Dwarf Warrior", 6, 7, 21, 1)
                + _spawn_enemies(state, "Dwarf", 5, 6, 12, 1),
                {"name": "Dwarf", "cs": 5, "end": 6},
            )
        n = state.add_roll(state.rng.d6(reason="e006 Dwarf band")).total
        return (
            _spawn_enemies(state, "Dwarf Warrior", 6, 7, 21, 1)
            + _spawn_enemies(state, "Dwarf", 5, 6, 12, n),
            {"name": "Dwarf", "cs": 5, "end": 6},
        )
    if event_id == "e007":
        return _spawn_enemies(state, "Elf", 5, 5, 15, 1), {"name": "Elf", "cs": 5, "end": 5}
    if event_id == "e018":
        return _spawn_enemies(state, "Priest", 3, 3, 25, 1, is_priest=True, mounted=True), {"name": "Priest", "cs": 3, "end": 3, "cleric": True, "mounted": True}
    if event_id == "e019":
        return _spawn_enemies(state, "Hermit Monk", 3, 6, 0, 1, is_priest=True), {"name": "Hermit Monk", "cs": 3, "end": 6, "cleric": True}
    if event_id == "e020":
        n = 2 if state.rng.d6(reason="e020 companion monk").total >= 5 else 1
        return _spawn_enemies(state, "Travelling Monk", 4, 5, 4, n), {"name": "Travelling Monk", "cs": 4, "end": 5, "cleric": True}
    if event_id == "e021":
        n = (state.add_roll(state.rng.d2d6(reason="e021 Warrior Monks count")).total + 1) // 2
        return _spawn_enemies(state, "Warrior Monk", 6, 6, 10, n), {"name": "Warrior Monk", "cs": 6, "end": 6, "cleric": True}
    if event_id == "e023":
        return (
            _spawn_enemies(state, "Wizard", 4, 4, 60, 1, is_wizard=True)
            + _spawn_enemies(state, "Wizard Henchman", 5, 4, 4, 1),
            {"name": "Wizard", "cs": 4, "end": 4},
        )
    if event_id == "e050":
        m = state.add_roll(state.rng.d6(reason="e050 constables mounted?")).total >= 5
        n = state.add_roll(state.rng.d6(modifier=(1 if m else 3), reason="e050 constables count")).total
        return _spawn_enemies(state, "Constable", 5, 4, 4, n, mounted=m), {"name": "Constable", "cs": 5, "end": 4, "mounted": m}
    if event_id == "e058":
        n = state.add_roll(state.rng.d6(modifier=1, reason="e058 Dwarves count")).total
        return _spawn_enemies(state, "Dwarf", 5, 6, 10, n), {"name": "Dwarf", "cs": 5, "end": 6}
    if event_id == "e071":
        n = state.add_roll(state.rng.d6(modifier=1, reason="e071 Elves count")).total
        return _spawn_enemies(state, "Elf", 5, 4, 7, n), {"name": "Elf", "cs": 5, "end": 4}
    if event_id == "e081":
        n = state.add_roll(state.rng.d6(reason="e081 Patrol count")).total
        leader = _spawn_enemies(state, "Patrol Leader", 6, 5, 10, 1, mounted=True)
        rest = _spawn_enemies(state, "Trooper", 6, 5, 4, max(0, n - 1), mounted=True) if n > 1 else []
        return leader + rest, {"name": "Patrol Trooper", "cs": 6, "end": 5, "mounted": True}
    if event_id == "e098":
        w = 110 if state.add_roll(state.rng.d6(reason="e098 Dragon lair (1-2)")).total <= 2 else 30
        return _spawn_enemies(state, "Dragon", 10, 11, w, 1), {"name": "Dragon", "cs": 10, "end": 11}
    if event_id == "e099":
        return _spawn_enemies(state, "Roc", 9, 8, 10, 1), {"name": "Roc", "cs": 9, "end": 8}
    if event_id == "e100":
        return _spawn_enemies(state, "Griffon", 7, 6, 12, 1), {"name": "Griffon", "cs": 7, "end": 6}
    if event_id == "e101":
        return _spawn_enemies(state, "Harpy", 5, 4, 4, 1), {"name": "Harpy", "cs": 5, "end": 4}
    if event_id == "e112":
        n = state.add_roll(state.rng.d6(reason="e112 Eagle count")).total
        return _spawn_enemies(state, "Eagle", 4, 3, 1, n), {"name": "Eagle", "cs": 4, "end": 3}
    if event_id == "e118":
        return _spawn_enemies(state, "Giant", 9, 8, 10, 1), {"name": "Giant", "cs": 9, "end": 8}
    return _spawn_enemies(state, data_title_fallback(event_id), 5, 4, 4, 1), {"name": event_id, "cs": 5, "end": 4}


def data_title_fallback(event_id: str) -> str:
    return f"Foe ({event_id})"


def trigger_event(state: GameState, data: GameData, event_id: str, depth: int = 0) -> None:
    """Resolve or open an interactive prompt for event_id."""
    if depth > 12:
        state.add_log(f"Event recursion cap hit at {event_id}.", ref_id=event_id, category="errata")
        return

    event_id, note = state.errata.resolve_ref(event_id)
    if note:
        state.add_log(f"[{note}]", ref_id=event_id, category="errata")

    meta = data.event_meta(event_id)
    hex_info = data.hex_map.get(state.current_hex)
    state.add_log(f"Event {event_id}: {data.event_title(event_id)}", ref_id=event_id, category="event")

    # Matrix-driven encounters
    if "matrix" in meta:
        # e050 Constabulary check distance <= 3 from settlement
        if event_id == "e050":
            nearest = data.hex_map.nearest_settlement(state.current_hex, max_dist=3)
            if nearest is None:
                state.add_log("No settlement within 3 hexes; e050 ignored.", ref_id="e050")
                return
            if nearest[0].id in ("0101", "1501"):
                trigger_event(state, data, "e002", depth + 1)
                return
            # Fugitives desert on encountering constables (e048)
            state.party = [c for c in state.party if not c.is_fugitive]

        opts = [PromptOption(id=k, label=k.title()) for k in meta["matrix"].keys()]
        if state.has_any_item("e182") and any(k in meta["matrix"] for k in ("talk", "negotiate")):
            opts.append(PromptOption(id="use_charm", label="Give Gift of Charm (e182) & Negotiate"))
        _push(state, event_id, step="matrix_choice")
        state.pending_prompt = _make_prompt(state, data, event_id, opts)
        return

    # Reference dispatchers
    if event_id == "e022":
        r = state.add_roll(state.rng.d6(reason="e022 Monks reference"))
        nxt = "e019" if r.total <= 2 else ("e020" if r.total <= 4 else "e021")
        trigger_event(state, data, nxt, depth + 1)
        return
    if event_id == "e029":
        tbl = ["e028", "e032", "e036", "e037", "e038", "e044"]
        trigger_event(state, data, tbl[state.add_roll(state.rng.d6(reason="e029")).total - 1], depth + 1)
        return
    if event_id == "e162":
        r = state.add_roll(state.rng.d6(reason="e162 Learn Secrets"))
        sec = "e143" if r.total <= 2 else ("e144" if r.total <= 4 else ("e145" if r.total == 5 else "e146"))
        trigger_event(state, data, sec, depth + 1)
        return

    # Simple immediate combats
    if event_id == "e017":
        n = state.add_roll(state.rng.d2d6(reason="e017 peasant mob x2")).total * 2
        enemies = _spawn_enemies(state, "Mob Leader", 3, 2, 2, 1) + _spawn_enemies(state, "Peasant", 2, 2, 0, n - 1)
        start_combat(state, data, "e017", enemies, rule_id="r330")
        return
    if event_id == "e051":
        n = len(state.party) + 2
        enemies = _spawn_enemies(state, "Bandit Leader", 6, 6, 15, 1) + _spawn_enemies(state, "Bandit", 5, 4, 1, n - 1)
        start_combat(state, data, "e051", enemies, rule_id="r310")
        return
    if event_id == "e057":
        start_combat(state, data, "e057", _spawn_enemies(state, "Stone Troll", 8, 8, 15, 1, is_troll=True), rule_id="r305")
        return
    if event_id == "e074":
        n = state.add_roll(state.rng.d6(reason="e074 Giant Spiders")).total
        start_combat(state, data, "e074", _spawn_enemies(state, "Giant Spider", 4, 3, 0, n, is_spider=True), rule_id="r309", web_penalty=True)
        return
    if event_id == "e075":
        if hex_info.is_settlement:
            return
        # Deferred until AFTER evening meal per rules
        state.deferred_queue.append(DeferredEvent(when="post_meal", event_id="e075_now"))
        state.add_log("Howling wolves circle your camp — they will attack after dinner (e075)!", ref_id="e075", category="event")
        return
    if event_id == "e075_now":
        n = state.add_roll(state.rng.roll(3, 6, reason="e075 wolf pack")).total
        start_combat(state, data, "e075", _spawn_enemies(state, "Wolf", 3, 3, 0, n, is_wolf=True), rule_id="r309", can_escape=False, special="e075_wolves")
        return
    if event_id == "e076":
        if hex_info.is_settlement:
            return
        start_combat(state, data, "e076", _spawn_enemies(state, "Great Hunting Cat", 6, 3, 0, 1), rule_id="r310")
        return
    if event_id == "e083":
        start_combat(state, data, "e083", _spawn_enemies(state, "Wild Boar", 5, 4, 0, 1, is_boar=True, first_strike_cs_override=8), rule_id="r310")
        return
    if event_id == "e084":
        if hex_info.is_settlement or hex_info.terrain == "desert" or state.free_food_tonight:
            return
        start_combat(state, data, "e084", _spawn_enemies(state, "Black Bear", 5, 5, 0, 1), rule_id="r307")
        return
    if event_id == "e094":
        n = state.add_roll(state.rng.d6(reason="e094 Crocodiles")).total
        in_swamp = hex_info.terrain == "swamp"
        start_combat(state, data, "e094", _spawn_enemies(state, "Crocodile", 4, 6, 0, n), rule_id=("r310" if in_swamp else "r307"), can_escape=not in_swamp)
        return
    if event_id == "e108":
        n = state.add_roll(state.rng.d6(reason="e108 Hawkmen")).total
        start_combat(state, data, "e108", _spawn_enemies(state, "Hawkman", 7, 5, 7, n), rule_id="r310", can_escape=False)
        return
    if event_id == "e113":
        n = state.add_roll(state.rng.d6(reason="e113 Eagle Ambush")).total
        start_combat(state, data, "e113", _spawn_enemies(state, "Eagle", 4, 3, 1, n), rule_id="r310")
        return
    if event_id == "e123":
        start_combat(state, data, "e123", _spawn_enemies(state, "Bridge Knight", 8, 8, 30, 1, is_knight=True, target_prince_only=True), rule_id="r305")
        return
    if event_id == "e158":
        _push(state, "e158", step="choice")
        state.pending_prompt = _make_prompt(
            state, data, "e158",
            [PromptOption(id="bribe", label="Bribe Guards (20 gp)", enabled=state.gold >= 20), PromptOption(id="fight", label="Fight Guards")],
        )
        return
    if event_id == "e164":
        start_combat(state, data, "e164", _spawn_enemies(state, "Giant Lizard", 10, 12, 0, 1), rule_id="r304", can_escape=bool(state.mounts))
        return

    # Farms & approach choice
    if event_id == "e009":
        _push(state, "e009", step="choice")
        state.pending_prompt = _make_prompt(
            state, data, "e009",
            [
                PromptOption(id="friendly", label="Friendly Approach"),
                PromptOption(id="raid", label="Raid the Farm"),
                PromptOption(id="detour", label="Detour Around (Ends Day)"),
            ],
        )
        return

    # Locations discovered
    if event_id == "e064":
        state.memory().discovered_ruins = True
        state.add_log(f"Discovered hidden ruins at {state.current_hex}!", ref_id="e064", category="event")
        return
    if event_id == "e065":
        state.memory().discovered_hidden_town = True
        state.add_log(f"Discovered a hidden town at {state.current_hex}!", ref_id="e065", category="event")
        return
    if event_id == "e070":
        state.memory().discovered_halfling_town = True
        state.add_log(f"Discovered a Halfling town at {state.current_hex}!", ref_id="e070", category="event")
        return
    if event_id == "e059":
        if state.add_roll(state.rng.d6(reason="e059 Dwarf Mines guard check")).total > state.effective_wit():
            trigger_event(state, data, "e060", depth + 1)
        else:
            state.memory().discovered_dwarf_mines = True
            state.add_log("Admitted to the underground Dwarf Mines!", ref_id="e059", category="event")
        return
    if event_id == "e066":
        if state.add_roll(state.rng.d6(reason="e066 Secret Temple check")).total >= state.effective_wit():
            trigger_event(state, data, "e060", depth + 1)
        else:
            state.memory().discovered_secret_temple = True
            state.add_log("Granted access to the Secret Temple!", ref_id="e066", category="event")
        return
    if event_id == "e068":
        r = state.add_roll(state.rng.d6(reason="e068 Wizard's Abode"))
        if r.total <= 2:
            trigger_event(state, data, "e023", depth + 1)
        elif r.total == 3:
            trigger_event(state, data, "e024", depth + 1)
        elif r.total == 4:
            trigger_event(state, data, "e016", depth + 1)
        else:
            state.memory().discovered_wizard_tower = True
            state.add_log("Discovered a great Wizard's Tower!", ref_id="e068a", category="event")
        return
    if event_id in ("e165", "e166"):
        mod = (-1 if (any(c.is_elf for c in state.party) or state.has_magic_user()) else 0) + (1 if any(c.is_dwarf for c in state.party) else 0)
        r = state.add_roll(state.rng.d6(modifier=mod, reason=f"{event_id} elven gate check"))
        if r.total > state.effective_wit():
            trigger_event(state, data, "e060", depth + 1)
        else:
            if event_id == "e165":
                state.memory().discovered_elven_town = True
            else:
                state.memory().discovered_elven_fortress = True
        return

    # Ruins events (e131-e139)
    if event_id == "e131":
        state.add_log("The ruins are empty today.", ref_id="e131")
        return
    if event_id == "e132":
        if len(state.party) > 1 and state.add_roll(state.rng.d6(reason="e132 organized search")).total < len(state.party):
            from ..actions import _roll_ruins_search
            _roll_ruins_search(state, data)
        return
    if event_id == "e133":
        state.gold += 50
        for ch in list(state.party):
            if not ch.is_prince and state.add_roll(state.rng.d6(reason=f"e133 plague vs {ch.name}")).total >= 3:
                state.party.remove(ch)
                state.add_log(f"{ch.name} succumbs to the ruins mind-madness!", ref_id="e133", category="event")
        random_escape_hex(state, data)
        return
    if event_id == "e134":
        state.memory().unstable_ruins = True
        for ch in list(state.party):
            if state.add_roll(state.rng.d6(reason=f"e134 rubble vs {ch.name}")).total == 6:
                w = state.add_roll(state.rng.d2d6(reason="e134 rubble wounds")).total
                ch.normal_wounds += w
        state.party = [c for c in state.party if c.is_prince or not c.is_dead]
        check_prince_death(state, allow_resurrection=False)
        return
    if event_id == "e135":
        if state.has_magic_user() or state.has_cleric():
            tbl = ["e042", "e043", "e044", "e045", "e046", "e047"]
            trigger_event(state, data, tbl[state.add_roll(state.rng.d6(reason="e135 broken columns")).total - 1], depth + 1)
        return
    if event_id == "e136":
        r = state.add_roll(state.rng.d6(reason="e136 hidden treasures"))
        if r.total == 1:
            trigger_event(state, data, "e037", depth + 1)
        elif r.total == 2:
            trigger_event(state, data, "e038", depth + 1)
        elif r.total == 3:
            trigger_event(state, data, "e039", depth + 1)
        elif r.total == 4:
            trigger_event(state, data, "e044", depth + 1)
        elif r.total == 5:
            state.gold += 500
            state.add_log("Jackpot! Found 500 GOLD in the ruins (e136)!", ref_id="e136", category="event")
        return
    if event_id == "e137":
        tbl = ["e032", "e051", "e052", "e055", "e057", "e082"]
        trigger_event(state, data, tbl[state.add_roll(state.rng.d6(reason="e137 inhabitants")).total - 1], depth + 1)
        return
    if event_id == "e138":
        tbl = ["e032", "e033", "e034", "e056", "e082", "e098"]
        trigger_event(state, data, tbl[state.add_roll(state.rng.d6(reason="e138 unclean")).total - 1], depth + 1)
        return
    if event_id == "e139":
        r = state.add_roll(state.rng.d6(reason="e139 minor treasures"))
        if r.total == 1:
            roll_treasure(state, data, 25, "e139")
        elif r.total == 2:
            roll_treasure(state, data, 60, "e139")
        elif r.total == 3:
            trigger_event(state, data, "e038", depth + 1)
        elif r.total == 4:
            trigger_event(state, data, "e039", depth + 1)
        elif r.total == 5:
            trigger_event(state, data, "e040", depth + 1)
        else:
            trigger_event(state, data, "e140", depth + 1)
        return

    # Tombs & Treasures (e027..e047)
    if event_id == "e027":
        roll_treasure(state, data, 110, "e027 Ancient Treasure")
        return
    if event_id == "e028":
        _push(state, "e028", step="choice")
        state.pending_prompt = _make_prompt(state, data, "e028", [PromptOption(id="enter", label="Investigate Cave Tombs"), PromptOption(id="avoid", label="Avoid & Move On")])
        return
    if event_id == "e030":
        state.gold += 1
        return
    if event_id == "e031":
        if state.add_roll(state.rng.d6(reason="e031 trap check")).total >= state.effective_wit():
            _trigger_trap(state, data)
        roll_treasure(state, data, 50, "e031 Looted Tomb")
        if state.add_roll(state.rng.d6(reason="e031 charm dust check (5-6 dust)")).total <= 4:
            grant_item(state, "e182")
        return
    if event_id == "e032":
        n = state.add_roll(state.rng.d6(modifier=1, reason="e032 Ghosts")).total
        start_combat(state, data, "e032", _spawn_enemies(state, "Ghost", 4, 2, 0, n), rule_id="r310")
        return
    if event_id == "e033":
        n = max(2, state.add_roll(state.rng.d6(reason="e033 Wraiths")).total)
        start_combat(state, data, "e033", _spawn_enemies(state, "Warrior Wraith", 6, 9, 50, n), rule_id="r307")
        return
    if event_id == "e034":
        _push(state, "e034", step="choice")
        state.pending_prompt = _make_prompt(state, data, "e034", [PromptOption(id="fight", label="Continue & Fight Spectre"), PromptOption(id="retreat", label="Retreat")])
        return
    if event_id == "e035":
        state.chaos_days_left = max(0, state.add_roll(state.rng.d6(modifier=-1, reason="e035 Spell of Chaos days")).total)
        state.party = [state.prince]
        state.remaining_moves = 0
        state.add_log(f"Spell of Chaos! Mindless wandering for {state.chaos_days_left} day(s).", ref_id="e035", category="event")
        return
    if event_id == "e036":
        start_combat(state, data, "e036", _spawn_enemies(state, "Stone Golem", 6, 8, 60, 1, target_prince_only=True), rule_id="r307")
        return
    if event_id == "e037":
        tbl = ["e180", "e181", "e182", "e184", "e186", "e189"]
        grant_item(state, tbl[state.add_roll(state.rng.d6(reason="e037 Broken Chest")).total - 1])
        return
    if event_id == "e038":
        tbl = ["e180", "e181", "e182", "e185", "e187", "e190"]
        grant_item(state, tbl[state.add_roll(state.rng.d6(reason="e038 Cache under Stone")).total - 1])
        return
    if event_id == "e039":
        if state.add_roll(state.rng.d6(reason="e039 trapped? (3+)")).total >= 3:
            _trigger_trap(state, data)
        if state.add_roll(state.rng.d6(reason="e039 chest empty? (6)")).total <= 5:
            roll_treasure(state, data, 60, "e039 Chest")
        return
    if event_id == "e040":
        if state.add_roll(state.rng.d6(reason="e040 trap check")).total > state.effective_wit():
            _trigger_trap(state, data)
        codes = [5, 25, 50, 60, 70, 100]
        roll_treasure(state, data, codes[state.add_roll(state.rng.d6(reason="e040 wealth")).total - 1], "e040 Chest")
        return
    if event_id == "e041":
        r = state.add_roll(state.rng.d6(reason="e041 Vision Gem"))
        if r.total <= 5:
            trigger_event(state, data, ["e143", "e144", "e145", "e146", "e147"][r.total - 1], depth + 1)
        return
    if event_id == "e043":
        item = ["e186", "e189", "e191", "e192", "e193", "e194"][state.add_roll(state.rng.d6(reason="e043 altar item")).total - 1]
        spell = state.add_roll(state.rng.d6(reason="e043 altar spell")).total
        if spell <= 2:
            state.prince.normal_wounds += 1
        elif spell <= 4:
            state.prince.normal_wounds += state.add_roll(state.rng.d6(reason="e043 magic fire")).total
            grant_item(state, item)
        elif spell == 5:
            state.prince.poison_wounds += state.add_roll(state.rng.d6(reason="e043 poison air")).total
            grant_item(state, item)
        else:
            grant_item(state, item)
        check_prince_death(state, allow_resurrection=False)
        return
    if event_id == "e044":
        if not state.has_cleric():
            return
        r = state.add_roll(state.rng.d6(reason="e044 High Altar invocation"))
        if r.total == 1:
            cleric = next((c for c in state.party if c.is_cleric), None)
            if cleric:
                state.party.remove(cleric)
                state.add_log(f"{cleric.name} is engulfed in godly fires!", ref_id="e044", category="event")
        elif r.total == 2:
            for c in state.party:
                c.normal_wounds += state.add_roll(state.rng.d6(reason="e044 lightning")).total
        elif r.total == 3:
            state.prince.normal_wounds += 1
        elif r.total == 5:
            trigger_event(state, data, "e147", depth + 1)
        elif r.total == 6:
            state.god_pledge_deadline_day = state.day + 30
            state.prince.max_endurance = max(1, state.prince.max_endurance - 1)
            state.gold = 0.0
            state.add_log("Gods pledge victory! Reach north of Tragoth within 30 days (-1 END, 0 gp).", ref_id="e044", category="event")
        return
    if event_id == "e046":
        if state.gateway_entries == 0 and len(state.party) <= 1:
            return
        _push(state, "e046", step="choice")
        state.pending_prompt = _make_prompt(state, data, "e046", [PromptOption(id="enter", label="Enter Gateway (Abandon Party)"), PromptOption(id="leave", label="Leave Gateway Alone")])
        return
    if event_id == "e047":
        p = state.prince
        start_combat(state, data, "e047", _spawn_enemies(state, "Mirror-Self", p.combat_skill, p.effective_endurance, 0, 1, is_prince_mirror=True), rule_id="r307")
        return

    # Secrets (e143-e146)
    if event_id in ("e143", "e144", "e145", "e146"):
        if event_id not in state.known_secrets:
            state.known_secrets.append(event_id)
        return

    # Audiences & Lords (e148-e161)
    if event_id == "e148":
        mult = 10 if hex_info.is_castle else 5
        cost = state.add_roll(state.rng.d6(reason="e148 seneschal bribe")).total * mult
        _push(state, "e148", step="choice", cost=cost)
        state.pending_prompt = _make_prompt(state, data, "e148", [PromptOption(id="pay", label=f"Pay Bribe ({cost} gp) for +10 Roll", enabled=state.gold >= cost), PromptOption(id="refuse", label="Refuse (Banned Forever)")], f"Bribe demanded: {cost} gold.")
        return
    if event_id == "e149":
        state.memory().audience_clothes_required = True
        return
    if event_id == "e150":
        roll_treasure(state, data, 50, "e150 Pay Your Respects")
        state.memory().audience_cooldown_day = state.day + 2
        return
    if event_id == "e151":
        state.free_food_tonight = True
        state.free_lodging_tonight = True
        gift = state.add_roll(state.rng.d6(reason="e151 Find Favour gold x100")).total * 100
        state.gold += gift
        state.cavalry_escort_active = True
        state.add_log(f"Found Favour! Gifted {gift} gp + free stay + cavalry escort!", ref_id="e151", category="event")
        return
    if event_id == "e152":
        trigger_victory(state, "The Lord pledges his army as your Noble Ally to retake the Northlands!", ref_id="e152")
        return
    if event_id == "e153":
        _push(state, "e153", step="choice")
        state.pending_prompt = _make_prompt(state, data, "e153", [PromptOption(id="pay", label="Bribe Master (10 gp)", enabled=state.gold >= 10), PromptOption(id="refuse", label="Refuse (Banned)")])
        return
    if event_id == "e154":
        r = state.add_roll(state.rng.d6(reason="e154 Lord's Daughter"))
        if r.total <= 2:
            state.memory().audience_banned = True
            trigger_event(state, data, "e060", depth + 1)
        elif r.total == 5:
            state.memory().audience_next_bonus += 1
        elif r.total == 6:
            state.kidnapped_daughter = True
            state.party.append(Character(id=state.next_uid("love"), name="Lord's Daughter", combat_skill=2, max_endurance=4, is_true_love=True))
            roll_treasure(state, data, 100, "e154 daughter jewels (1/2)")
            roll_treasure(state, data, 100, "e154 daughter jewels (2/2)")
            for _ in range(len(state.party)):
                can_add_mount(state, kind="horse")
        return
    if event_id == "e155":
        r = state.add_roll(state.rng.d6(reason="e155 High Priest"))
        if r.total == 1:
            trigger_event(state, data, "e060", depth + 1)
        elif r.total == 2:
            state.memory().audience_cooldown_day = state.day + 7
        elif r.total == 4:
            state.memory().offering_bonus_tomorrow += 2
        elif r.total == 5:
            roll_treasure(state, data, 110, "e155 High Priest")
            state.memory().audience_banned = True
        elif r.total == 6:
            state.gold += 200
            roll_treasure(state, data, 110, "e155 High Priest")
            state.memory().audience_banned = True
        return
    if event_id == "e156":
        r = state.add_roll(state.rng.d6(reason="e156 Town Mayor"))
        if r.total == 1:
            trigger_event(state, data, "e060", depth + 1)
        elif r.total == 3:
            state.free_food_tonight = True
            state.free_lodging_tonight = True
        elif r.total == 4:
            grant_item(state, "e157")
            state.memory().audience_cooldown_day = state.day + 7
        elif r.total == 5:
            grant_item(state, "e157")
            state.gold += 50
        elif r.total == 6 and state.has_cleric():
            grant_item(state, "e157")
            roll_treasure(state, data, 100, "e156 Mayor")
            state.party.append(Character(id=state.next_uid("ast"), name="Mayor's Assistant", combat_skill=4, max_endurance=4))
        return
    if event_id == "e159":
        state.memory().audience_purify_required = True
        return
    if event_id == "e160":
        r = state.add_roll(state.rng.d6(reason="e160 Lady Aeravir"))
        if r.total == 1:
            state.memory().audience_banned = True
        elif r.total == 3:
            roll_treasure(state, data, 60, "e160 Lady Aeravir")
            state.memory().audience_banned = True
        elif r.total == 4:
            state.memory().free_stay_forever = True
            roll_treasure(state, data, 110, "e160 Lady Aeravir")
            state.memory().audience_banned = True
        elif r.total == 5:
            state.day += state.add_roll(state.rng.d6(reason="e160 days lost")).total
        elif r.total == 6:
            state.gold += state.add_roll(state.rng.d6(reason="e160 gold x150")).total * 150
            for i in range(3):
                state.party.append(Character(id=state.next_uid("knt"), name=f"Aeravir Knight #{i+1}", combat_skill=7, max_endurance=6))
                can_add_mount(state, kind="horse")
            for c in state.party:
                c.normal_wounds = 0
                c.poison_wounds = 0
        return
    if event_id == "e161":
        mod = 1 if state.has_any_item("trollskin") else 0
        r = state.add_roll(state.rng.d6(modifier=mod, reason="e161 Count Drogat"))
        if r.total <= 1:
            trigger_event(state, data, "e061", depth + 1)
        elif r.total == 4:
            state.gold += 100
            roll_treasure(state, data, 110, "e161 Count Drogat")
        elif r.total == 5:
            if state.prince.kills >= 5:
                state.gold += 500
                roll_treasure(state, data, 110, "e161 Count Drogat")
                can_add_mount(state, kind="pegasus", winged=True)
                can_add_mount(state, kind="pegasus", winged=True)
        elif r.total >= 6:
            trigger_victory(state, "Count Drogat rallies his army and transports you to retake the Northlands!", ref_id="e161")
        return

    # Arrests & Prisons (e060-e063)
    if event_id == "e060":
        r = state.add_roll(state.rng.d6(reason="e060 arrest gravity"))
        if r.total <= 1:
            trigger_event(state, data, "e061", depth + 1)
        elif r.total == 2:
            trigger_event(state, data, "e062", depth + 1)
        elif r.total <= 4:
            trigger_event(state, data, "e063", depth + 1)
        else:
            fine = 10 + 2 * len(state.party) + len(state.mounts)
            if state.gold >= fine:
                state.gold -= fine
                state.add_log(f"Paid minor offence fine of {fine} gp.", ref_id="e060a", category="event")
            else:
                trigger_event(state, data, "e063", depth + 1)
        return
    if event_id in ("e061", "e062", "e063"):
        state.imprisoned_mode = event_id
        state.gold = 0.0
        state.mounts.clear()
        state.prince.items.clear()
        for c in state.party:
            c.mount_id = None
        if event_id == "e062":
            state.party = [c for c in state.party if c.is_prince]
        state.remaining_moves = 0
        state.add_log(f"Imprisoned ({event_id})! Wealth, possessions & mounts confiscated.", ref_id=event_id, category="event")
        return

    # Hazards & Environmental Events
    if event_id == "e077":
        if not hex_info.is_settlement and hex_info.terrain != "swamp":
            can_add_mount(state, kind="horse", untrained=True)
            state.add_log("Captured wild horse(s) (e077)!", ref_id="e077", category="event")
        return
    if event_id == "e078":
        if state.travel_mode == "mounted" and not state.on_raft:
            lost = max(0, state.add_roll(state.rng.d6(modifier=-3, reason="e078 Bad Going horses lost")).total)
            for _ in range(min(lost, len(state.mounts))):
                m = state.mounts.pop()
                for c in state.party:
                    if c.mount_id == m.id:
                        c.mount_id = None
            if lost:
                state.add_log(f"Lost {lost} horse(s) to bad going!", ref_id="e078", category="event")
        return
    if event_id == "e079":
        state.remaining_moves = 0
        state.rains_continuing = True
        for c in state.party:
            if state.add_roll(state.rng.d6(reason=f"e079 cold vs {c.name}")).total >= 5:
                c.normal_wounds += 1
        check_prince_death(state, allow_resurrection=False)
        return
    if event_id == "e080":
        if state.has_magic_user() or any(c.is_elf or c.is_halfling for c in state.party):
            r = state.add_roll(state.rng.d6(reason="e080 Pixie boon"))
            if r.total == 2:
                trigger_event(state, data, "e025", depth + 1)
            elif r.total == 3:
                trigger_event(state, data, "e038", depth + 1)
            elif r.total in (4, 5):
                trigger_event(state, data, roll_e195(state, data), depth + 1)
            elif r.total == 6:
                grant_item(state, "e188")
        return
    if event_id == "e082":
        if state.has_any_item("e184"):
            state.add_log("Resistance Talisman (e184) repels the Spectre!", ref_id="e184", category="event")
            if state.add_roll(state.rng.d6(reason="e184 shatter check")).total == 6:
                for c in state.party:
                    if c.remove_item("e184"):
                        break
            return
        victims = [c for c in state.party if c.is_magic_user or c.is_cleric] or list(state.party)
        victim = victims[0]
        if victim.is_prince:
            trigger_defeat(state, "The Spectre vanishes you into the astral plane!", ref_id="e082")
        else:
            state.party.remove(victim)
            state.add_log(f"The Spectre vanishes {victim.name} to the astral plane!", ref_id="e082", category="event")
        return
    if event_id == "e085":
        if not state.mounts:
            if state.add_roll(state.rng.d2d6(reason="e085 narrow ledge slip (12)")).total == 12:
                w = state.add_roll(state.rng.d6(modifier=1, reason="e085 fall wounds")).total
                state.prince.normal_wounds += w
        check_prince_death(state, allow_resurrection=False)
        return
    if event_id == "e086":
        state.high_pass_return_hex = state.prev_hex
        return
    if event_id in ("e087", "e089"):
        state.impassable_return_hex = state.prev_hex
        state.remaining_moves = 0
        return
    if event_id == "e088":
        for c in list(state.party):
            r = state.add_roll(state.rng.d6(reason=f"e088 rock fall vs {c.name}"))
            if r.total == 5:
                c.normal_wounds += 1
            elif r.total == 6:
                c.normal_wounds += state.add_roll(state.rng.d6(modifier=1, reason="e088 heavy rock")).total
        state.party = [c for c in state.party if c.is_prince or not c.is_dead]
        check_prince_death(state, allow_resurrection=False)
        return
    if event_id == "e091":
        pw = state.add_roll(state.rng.d6(reason="e091 snake poison wounds")).total
        state.prince.poison_wounds += pw
        check_prince_death(state, allow_resurrection=False)
        return
    if event_id == "e092":
        state.flooded_hex = state.current_hex
        state.remaining_moves = 0
        return
    if event_id == "e093":
        state.can_hunt_today = False
        r = state.add_roll(state.rng.d6(reason="e093 poison plants extra"))
        if r.total <= 4:
            trigger_event(state, data, ["e034", "e032", "e033", "e074"][r.total - 1], depth + 1)
        return
    if event_id == "e095":
        for m in list(state.mounts):
            r = state.add_roll(state.rng.d6(reason="e095 mount at risk"))
            if r.total == 5:
                m.failing = True
            elif r.total == 6:
                state.mounts.remove(m)
                for c in state.party:
                    if c.mount_id == m.id:
                        c.mount_id = None
        return
    if event_id == "e097":
        if state.add_roll(state.rng.d6(reason="e097 Marsh Gas vs Prince (1 survives!)")).total != 1:
            trigger_defeat(state, "Overcome by deadly Marsh Gas and Rot (e097).", ref_id="e097")
            return
        for c in list(state.party):
            if not c.is_prince and state.add_roll(state.rng.d6(reason=f"e097 vs {c.name}")).total != 1:
                state.party.remove(c)
        return
    if event_id in ("e102", "e106"):
        state.remaining_moves = 0
        if event_id == "e106":
            random_escape_hex(state, data, can_fly=True)
        return
    if event_id == "e103":
        state.air_max_moves = 2
        state.remaining_moves = min(state.remaining_moves, 1)
        return
    if event_id == "e104":
        state.air_max_moves = 4
        state.remaining_moves += 1
        return
    if event_id == "e107":
        if state.food >= 1:
            state.food -= 1
            state.has_falcon_scout = True
            state.add_log("Falcon scout joins for 1 food unit!", ref_id="e107", category="event")
        return
    if event_id == "e109":
        for c in state.party:
            if state.add_roll(state.rng.d6(reason=f"e109 capture pegasus ({c.name})")).total >= 5:
                can_add_mount(state, kind="pegasus", winged=True)
                break
        return
    if event_id == "e117":
        state.gold += 50
        state.free_food_tonight = True
        n = state.add_roll(state.rng.d2d6(reason="e117 Eagle Allies")).total
        for i in range(n):
            state.party.append(Character(id=state.next_uid("egl"), name=f"Warrior Eagle #{i+1}", combat_skill=4, max_endurance=3, is_wing_capable=True, is_guide=True, self_feeding=True, is_eagle=True))
        return
    if event_id == "e120":
        state.desert_exhausted = True
        for c in state.party:
            c.normal_wounds += 1
        check_prince_death(state, allow_resurrection=False)
        return
    if event_id == "e122":
        state.raft_available_hex = state.current_hex
        state.add_log("Raftsmen available here! You may hire raft travel (r213) starting tomorrow.", ref_id="e122", category="event")
        return
    if event_id == "e124":
        r = state.add_roll(state.rng.d6(reason="e124 Raft crossing"))
        if r.total == 3:
            trigger_event(state, data, "e094", depth + 1)
        elif r.total >= 4:
            trigger_event(state, data, ["e125", "e126", "e127"][r.total - 4], depth + 1)
        return
    if event_id == "e125":
        state.gold = 0.0
        state.prince.items.clear()
        return
    if event_id == "e126":
        random_escape_hex(state, data, can_fly=True)
        for c in list(state.party):
            if not c.is_prince and state.add_roll(state.rng.d6(reason=f"e126 drown vs {c.name}")).total == 6:
                state.party.remove(c)
        return
    if event_id == "e127":
        state.food = 0
        return
    if event_id == "e128":
        r = state.add_roll(state.rng.d2d6(reason="e128 Merchant barter"))
        if r.total == 6 and state.gold >= 1:
            buy = min(4, int(state.gold))
            state.gold -= buy
            state.food += buy * 2
        elif r.total == 7:
            loss = min(10.0, state.gold)
            state.gold -= loss
        elif r.total == 8 and state.gold >= 5:
            state.gold -= 5
            grant_item(state, "e180")
        elif r.total == 9 and state.gold >= 6:
            state.gold -= 6
            can_add_mount(state, kind="horse")
        elif r.total == 11:
            trigger_event(state, data, "e147", depth + 1)
        elif r.total == 12:
            trigger_event(state, data, "e162", depth + 1)
        return
    if event_id == "e129":
        r = state.add_roll(state.rng.d2d6(reason="e129 Caravan barter"))
        if r.total == 2:
            trigger_event(state, data, "e162", depth + 1)
        elif r.total == 7:
            random_escape_hex(state, data)
        elif r.total == 8 and state.gold >= 6:
            state.gold -= 6
            grant_item(state, "e180")
        elif r.total == 9 and state.gold >= 7:
            state.gold -= 7
            can_add_mount(state, kind="horse")
        elif r.total == 11:
            trigger_event(state, data, "e147", depth + 1)
        return
    if event_id == "e140":
        if state.has_magic_user():
            r = state.add_roll(state.rng.d6(reason="e140 Magic Box"))
            if r.total == 1:
                grant_item(state, "e141")
            elif r.total == 2:
                roll_treasure(state, data, 100, "e142 Gems (1/2)")
                roll_treasure(state, data, 100, "e142 Gems (2/2)")
            elif r.total == 3:
                roll_treasure(state, data, 60, "e140")
            elif r.total == 4:
                roll_treasure(state, data, 110, "e140")
            elif r.total == 5:
                grant_item(state, roll_e195(state, data))
        return
    if event_id == "e024":
        if state.add_roll(state.rng.d6(reason="e024 Wizard slave check")).total >= state.effective_wit():
            state.party = [state.prince]
            if state.add_roll(state.rng.d6(reason="e024 Prince captured")).total > state.effective_wit():
                state.enslaved = True
                state.enslaved_days = 0
                state.gold = 0.0
                state.food = 0
                state.mounts.clear()
                state.prince.items.clear()
                state.remaining_moves = 0
                return
        random_escape_hex(state, data)
        return
    if event_id == "e049":
        if state.food >= 1:
            state.food -= 1
            state.minstrel_prevent_desertion_tonight = True
            state.add_log("Fed the Travelling Minstrel — no desertions tonight!", ref_id="e049", category="event")
        return
    if event_id == "e069":
        state.party.append(Character(id=state.next_uid("ww"), name="Wounded Warrior", combat_skill=7, max_endurance=6, normal_wounds=5))
        return
    if event_id == "e073":
        r = state.add_roll(state.rng.d6(reason="e073 Witch attitude"))
        wit = state.effective_wit()
        if r.total > wit:
            random_escape_hex(state, data)
            if state.add_roll(state.rng.d6(reason="e073 frog curse (6)")).total == 6 and not state.has_magic_user():
                trigger_defeat(state, "Turned into a frog by a hostile Witch (e073)!", ref_id="e073")
        elif r.total < wit:
            sub = state.add_roll(state.rng.d6(reason="e073 friendly Witch"))
            if sub.total <= 2:
                state.party.append(Character(id=state.next_uid("wtc"), name="Witch", combat_skill=1, max_endurance=3, is_magic_user=True))
            elif sub.total >= 5:
                grant_item(state, roll_e195(state, data))
        return
    if event_id == "e008":
        _push(state, "e008", step="choice")
        state.pending_prompt = _make_prompt(state, data, "e008", [PromptOption(id="talk", label="Talk (Ends Travel)"), PromptOption(id="attack", label="Attack Halfling"), PromptOption(id="pass", label="Pass By")])
        return
    if event_id == "e016":
        if state.add_roll(state.rng.d6(reason="e016 Magician gift")).total >= 4:
            roll_possession_line(state, data, "B")
        return
    if event_id == "e025" or event_id == "e147":
        d = state.add_roll(state.rng.d6(reason=f"{event_id} direction")).total
        dist = state.add_roll(state.rng.d6(reason=f"{event_id} distance")).total
        cur = state.current_hex
        for _ in range(dist):
            nh = data.hex_map.neighbor_in_direction(cur, d)
            if nh:
                cur = nh
        state.treasure_clue_hex = cur
        state.add_log(f"Learned clue pointing to treasure around hex {cur}!", ref_id=event_id, category="event")
        return
    if event_id in ("e180", "e181", "e182", "e183", "e184", "e185", "e186", "e187", "e188", "e189", "e190", "e191", "e192", "e193", "e194"):
        grant_item(state, event_id)
        return
    if event_id == "e195":
        grant_item(state, roll_e195(state, data))
        return

    # Fallback: event narrative logged cleanly
    state.add_log(f"Resolved {event_id}: {data.event_title(event_id)}.", ref_id=event_id, category="event")


def roll_e195(state: GameState, data: GameData) -> str:
    r = state.add_roll(state.rng.d2d6(reason="e195 random possession"))
    return str(data.action_tables["e195_possessions"][str(r.total)])


def _trigger_trap(state: GameState, data: GameData) -> None:
    r = state.add_roll(state.rng.d6(reason="r227 trap lock"))
    if r.total == 1:
        state.prince.poison_wounds += 1
    elif r.total == 2:
        state.prince.normal_wounds += state.add_roll(state.rng.d6(reason="r227 acid")).total
    elif r.total == 3:
        state.prince.poison_wounds += state.add_roll(state.rng.d6(reason="r227 poison gas")).total
    elif r.total == 4:
        state.plague_wounds_per_day = (state.add_roll(state.rng.d6(reason="r227 plague dust")).total + 1) // 2
        state.prince.normal_wounds += state.plague_wounds_per_day
    elif r.total == 5:
        state.prince.normal_wounds += state.add_roll(state.rng.d6(modifier=3, reason="r227 spikes")).total
    check_prince_death(state, allow_resurrection=False)


def handle_event_choice(state: GameState, data: GameData, choice_id: str) -> None:
    """Resume top continuation frame with player's chosen option."""
    if not state.continuation_stack:
        return
    frame = state.continuation_stack[-1]
    eid = frame.handler_id
    meta = data.event_meta(eid)

    if frame.step == "matrix_choice":
        _pop(state)
        use_charm = False
        if choice_id == "use_charm":
            for c in state.party:
                if c.remove_item("e182"):
                    use_charm = True
                    break
            choice_id = "talk" if "talk" in meta["matrix"] else "negotiate"
        table = meta["matrix"][choice_id]
        keys = sorted(int(k) for k in table.keys())
        enemies, unit_info = _roll_enemy_group_for_event(state, eid)

        # Modifiers per event
        mod = 0
        if eid == "e002" and choice_id == "evade" and state.mounts:
            mod += 1
        elif eid == "e004" and choice_id == "evade" and state.mounts:
            mod += 1
        elif eid == "e007" and data.hex_map.get(state.current_hex).terrain == "forest":
            mod += 2
        elif eid == "e050":
            mem = state.memory(state.current_hex)
            mod += 2 if (mem.visited_before and not mem.left_by_escape) else 1
        elif eid == "e071":
            mod += (-1 if any(c.is_elf for c in state.party) else 0) + (1 if any(c.is_dwarf for c in state.party) else 0)

        rolls_to_take = 3 if use_charm else 1
        best_r = None
        for _ in range(rolls_to_take):
            r = state.add_roll(state.rng.d6(modifier=mod, reason=f"{eid} {choice_id} roll"))
            if best_r is None or (choice_id in ("talk", "negotiate") and r.total > best_r.total):
                best_r = r
        clamped_key = str(max(keys[0], min(keys[-1], best_r.total)))
        raw_rule = table[clamped_key]
        if raw_rule == "reroll":
            raw_rule = table[str(keys[0])]
        _resolve_r_rule(state, data, eid, raw_rule, enemies, unit_info)
        return

    if eid == "e009":
        _pop(state)
        if choice_id == "detour":
            state.remaining_moves = 0
            return
        r = state.add_roll(state.rng.d2d6(reason="e009 Farm type")).total
        sub = {2: "e012", 3: "e012", 4: "e011", 5: "e014", 6: "e010", 7: "e011", 8: "e013", 9: "e015", 10: "e012", 11: "e012", 12: "e016"}[r]
        if choice_id == "raid":
            state.memory().raided_farm_day = state.day
            if sub == "e011":
                start_combat(state, data, "e011", _spawn_enemies(state, "Farmer Family", 4, 7, 1, 1), rule_id="r330")
            elif sub == "e012":
                start_combat(state, data, "e012", _spawn_enemies(state, "Farmer & Protector", 6, 7, 25, 1), rule_id="r304")
            elif sub == "e013":
                start_combat(state, data, "e013", _spawn_enemies(state, "Rich Family Retainers", 4, 4, 1, 4), rule_id="r306")
            elif sub == "e016":
                trigger_event(state, data, "e016")
            else:
                state.add_log("Starving farmers offer no resistance and no loot.", ref_id="e010")
        else:
            if sub == "e010" and state.food >= 5:
                state.food -= 5
                state.add_log("Shared 5 food with the starving farmer (e010).", ref_id="e010")
            elif sub == "e011":
                state.free_food_tonight = True
                state.free_lodging_tonight = True
                state.add_log("Peaceful farmer grants free food & lodging tonight!", ref_id="e011")
            elif sub == "e016":
                trigger_event(state, data, "e016")
            else:
                state.add_log(f"Friendly encounter at farm ({sub}).", ref_id=sub)
        return

    if eid == "e008":
        _pop(state)
        if choice_id == "attack":
            start_combat(state, data, "e008", _spawn_enemies(state, "Halfling", 3, 6, 4, 1, is_halfling=True), rule_id="r304")
        elif choice_id == "talk":
            state.remaining_moves = 0
            r = state.add_roll(state.rng.d6(reason="e008 Halfling talk"))
            if r.total == 3:
                _resolve_r_rule(state, data, "e008", "r342", [], {})
            elif r.total in (4, 5):
                _resolve_r_rule(state, data, "e008", "r341", [], {})
            elif r.total == 6:
                trigger_event(state, data, "e147" if state.rng.d6().total <= 3 else "e162")
        return

    if eid == "e028":
        _pop(state)
        if choice_id == "enter":
            tbl = ["e030", "e031", "e032", "e033", "e034", "e029"]
            trigger_event(state, data, tbl[state.add_roll(state.rng.d6(reason="e028 Cave Tombs")).total - 1])
        return

    if eid == "e034":
        _pop(state)
        if choice_id == "fight":
            start_combat(state, data, "e034", _spawn_enemies(state, "Spectre of Inner Tomb", 7, 3, 25, 1, is_spectre=True), rule_id="r307", special="e034_spectre")
        return

    if eid == "e046":
        _pop(state)
        if choice_id == "enter":
            state.gateway_entries += 1
            state.party = [state.prince]
            state.mounts.clear()
            state.prince.mount_id = None
            start_combat(state, data, "e046", _spawn_enemies(state, "Gateway Guardian", 7, 7, 0, state.gateway_entries), rule_id="r307", can_escape=False)
            back = state.add_roll(state.rng.d2d6(reason="e046 Gateway rewind days")).total
            state.day = max(1, state.day - back)
            state.add_log(f"Time rewinds {back} days!", ref_id="e046", category="event")
        return

    if eid == "e148":
        _pop(state)
        cost = int(frame.locals.get("cost", 10))
        if choice_id == "pay" and state.gold >= cost:
            state.gold -= cost
            from ..actions import perform_audience
            perform_audience(state, data, bonus=10)
        else:
            state.memory().audience_banned = True
        return

    if eid == "e153":
        _pop(state)
        if choice_id == "pay" and state.gold >= 10:
            state.gold -= 10
        else:
            state.memory().audience_banned = True
        return

    if eid == "e158":
        _pop(state)
        if choice_id == "bribe" and state.gold >= 20:
            state.gold -= 20
            from ..actions import perform_audience
            perform_audience(state, data)
        else:
            start_combat(state, data, "e158", _spawn_enemies(state, "Hostile Guard", 5, 6, 7, 2), rule_id="r307")
        return

    _pop(state)
