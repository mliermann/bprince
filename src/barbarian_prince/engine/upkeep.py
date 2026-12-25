"""Evening upkeep: food & hunting (r215), starvation (r216), lodging (r217), mounts (e096), potions, and love (r228)."""

from __future__ import annotations

from .data_loader import GameData
from .state import Character, GameState, Prompt, PromptOption
from .travel import has_guide_for_hex


def food_requirement(state: GameState, data: GameData) -> tuple[int, int]:
    """Return (party_food_units, mount_food_units) for tonight's meal (r215a)."""
    hex_info = data.hex_map.get(state.current_hex)
    desert_mult = 2 if (hex_info.terrain == "desert" and not hex_info.has_oasis) else 1

    party_need = 0
    for c in state.party:
        if c.is_dead or c.self_feeding:
            continue
        party_need += 2 if c.is_giant else 1
    if state.has_falcon_scout:
        party_need += 1

    can_forage = bool(data.travel_tables["r207"][hex_info.terrain]["fodder"]) and not hex_info.is_settlement
    mount_need = 0 if can_forage else len(state.mounts) * 2
    return party_need * desert_mult, mount_need * desert_mult


def lodging_cost(state: GameState, data: GameData) -> tuple[float, float]:
    """Return (room_cost, stable_cost) in gold per r217."""
    hex_info = data.hex_map.get(state.current_hex)
    mem = state.memory(state.current_hex)
    if not hex_info.is_settlement and not mem.discovered_town and not mem.discovered_hidden_town and not mem.discovered_halfling_town and not mem.discovered_secret_temple and not mem.discovered_elven_town and not mem.discovered_elven_fortress and not mem.discovered_dwarf_mines and not mem.discovered_wizard_tower:
        return 0.0, 0.0
    if state.free_lodging_tonight or mem.free_stay_forever:
        return 0.0, 0.0

    solo_rooms = 0
    shared_chars = 0
    for c in state.party:
        if c.is_dead:
            continue
        if c.is_prince or c.is_cleric or c.is_magic_user:
            solo_rooms += 1
        else:
            shared_chars += 1
    rooms = solo_rooms + (shared_chars + 1) // 2
    stables = len(state.mounts)
    mult = 0.5 if mem.cheap_lodging else 1.0
    return rooms * mult, stables * mult


def can_hunt_here(state: GameState, data: GameData) -> bool:
    hex_info = data.hex_map.get(state.current_hex)
    if hex_info.is_settlement or state.hiding_today or not state.can_hunt_today:
        return False
    return bool(data.travel_tables["r207"][hex_info.terrain]["hunt"])


def resolve_hunting(state: GameState, data: GameData, hunter_id: str | None = None) -> tuple[int, str | None]:
    """Execute r215b hunting. Returns (food_gained, optional_farmland_event_id)."""
    if not can_hunt_here(state, data):
        return 0, None
    living = [c for c in state.party if not c.is_dead and not c.is_unconscious]
    if not living:
        return 0, None
    hunter = next((c for c in living if c.id == hunter_id), max(living, key=lambda c: c.effective_cs + c.current_endurance // 2))
    score = hunter.effective_cs + (hunter.current_endurance // 2)
    mod = 0
    if has_guide_for_hex(state, state.current_hex) in (hunter.id, "falcon"):
        mod += 1
    if state.rested_today:
        extras = [c for c in living if c.id != hunter.id]
        mod += len(extras) + sum(1 for c in extras if c.is_guide)
    rec = state.add_roll(state.rng.d2d6(reason=f"r215b {hunter.name} hunts"))
    gained = max(0, score + mod - rec.total)
    if rec.total == 12:
        inj = state.add_roll(state.rng.d6(reason="r215b hunting accident"))
        hunter.normal_wounds += inj.total
        state.add_log(f"{hunter.name} is injured while hunting for {inj.total} wound(s)!", ref_id="r215b", category="upkeep")
        if hunter.is_dead or hunter.is_unconscious:
            if len(living) == 1:
                gained = 0
    state.food += gained
    state.add_log(f"{hunter.name} hunted {gained} food unit(s).", ref_id="r215b", category="upkeep")

    # r215c farmland risk
    if data.hex_map.get(state.current_hex).terrain == "farmland":
        fr = state.add_roll(state.rng.d6(reason="r215c farmland hunting check"))
        if fr.total == 5:
            return gained, "e017"
        if fr.total == 6:
            return gained, "e050"
    return gained, None


def build_upkeep_prompt(state: GameState, data: GameData) -> Prompt:
    hex_info = data.hex_map.get(state.current_hex)
    p_need, m_need = food_requirement(state, data)
    r_cost, s_cost = lodging_cost(state, data)
    wages = sum(c.daily_wage for c in state.party if not c.is_dead)

    lines = [
        f"Evening at {hex_info.name or state.current_hex} ({hex_info.terrain.title()}):",
        f"• Food needed: {p_need} party + {m_need} mounts (Have: {state.food} units)",
        f"• Daily follower wages: {wages:g} gp | Gold: {state.gold:g} gp",
    ]
    if hex_info.is_settlement:
        lines.append(f"• Lodging & stables (r217): {r_cost:g} + {s_cost:g} gp")

    opts: list[PromptOption] = []
    if can_hunt_here(state, data):
        opts.append(PromptOption(id="hunt_and_eat", label="Hunt for Food, Then Eat (r215b)"))
    if hex_info.is_settlement:
        opts.append(PromptOption(id="buy_meal_and_lodge", label=f"Buy Meal ({p_need + len(state.mounts)}gp) & Lodge ({r_cost + s_cost:g}gp)"))
    opts.append(PromptOption(id="eat_stores", label="Eat Food Stores & End Day"))
    if state.has_any_item("e180") and any(c.normal_wounds > 0 for c in state.party):
        opts.append(PromptOption(id="use_healing_potion", label="Use Healing Potion (e180)"))
    if state.has_any_item("e181") and any(c.poison_wounds > 0 for c in state.party):
        opts.append(PromptOption(id="use_cure_poison", label="Use Cure Poison Vial (e181)"))
    return Prompt(
        kind="upkeep",
        title="Evening Meal & Upkeep (r215–r217)",
        text="\n".join(lines),
        ref_id="r215",
        options=opts,
    )


def apply_upkeep_choice(state: GameState, data: GameData, choice: str) -> str | None:
    """Apply evening upkeep choice; may return an immediate combat/event ID (e.g. e017/e050)."""
    if choice == "use_healing_potion":
        target = max(state.party, key=lambda c: c.normal_wounds)
        for holder in state.party:
            if holder.remove_item("e180"):
                target.normal_wounds = 0
                state.add_log(f"Used Healing Potion (e180) on {target.name}!", ref_id="e180", category="upkeep")
                break
        return None

    if choice == "use_cure_poison":
        target = max(state.party, key=lambda c: c.poison_wounds)
        for holder in state.party:
            if holder.remove_item("e181"):
                target.poison_wounds = 0
                state.add_log(f"Used Cure Poison Vial (e181) on {target.name}!", ref_id="e181", category="upkeep")
                break
        return None

    hex_info = data.hex_map.get(state.current_hex)
    mem = state.memory(state.current_hex)
    p_need, m_need = food_requirement(state, data)
    farm_event: str | None = None

    # 1. Hunting
    if choice == "hunt_and_eat":
        _, farm_event = resolve_hunting(state, data)
        if farm_event:
            state.add_log(f"Hunting drew attention ({farm_event})!", ref_id="r215c", category="event")

    # 2. Wages (r333/r210)
    for ch in list(state.party):
        if ch.is_dead or ch.daily_wage <= 0:
            continue
        if state.gold >= ch.daily_wage:
            state.gold -= ch.daily_wage
        elif not state.minstrel_prevent_desertion_tonight:
            state.party.remove(ch)
            state.add_log(f"{ch.name} leaves due to unpaid wages ({ch.daily_wage:g} gp).", ref_id="r333", category="upkeep")

    # 3. Food (r215)
    fed_party = False
    if state.free_food_tonight or mem.free_stay_forever:
        fed_party = True
        state.add_log("Enjoyed free evening meal!", ref_id="r215", category="upkeep")
    elif choice == "buy_meal_and_lodge" and hex_info.is_settlement:
        mult = 0.5 if mem.cheap_lodging else 1.0
        meal_cost = (p_need + len(state.mounts)) * mult
        if state.gold >= meal_cost:
            state.gold -= meal_cost
            fed_party = True
            state.add_log(f"Purchased meals & fodder for {meal_cost:g} gp.", ref_id="r215d", category="upkeep")
    if not fed_party:
        total_need = p_need + m_need
        if state.food >= total_need:
            state.food -= total_need
            fed_party = True
            state.add_log(f"Consumed {total_need} food unit(s).", ref_id="r215", category="upkeep")
        elif state.food >= p_need:
            state.food -= p_need
            fed_party = True
            state.add_log(f"Fed party ({p_need}); mounts go hungry!", ref_id="r216", category="upkeep")
            _starve_mounts(state)
        else:
            state.add_log("Not enough food! Starvation strikes (r216).", ref_id="r216", category="upkeep")
            _starve_party(state)
            _starve_mounts(state)

    if fed_party:
        for c in state.party:
            if c.starvation_days > 0:
                c.starvation_days -= 1
        for m in state.mounts:
            m.starvation_days = 0

    # Falcon feeding (e107)
    if state.has_falcon_scout:
        r = state.add_roll(state.rng.d6(reason="e107 falcon stays (<6)"))
        if r.total == 6:
            state.has_falcon_scout = False
            state.add_log("Your falcon scout flies off into the dusk.", ref_id="e107", category="event")

    # 4. Lodging & Stables (r217)
    r_cost, s_cost = lodging_cost(state, data)
    if r_cost > 0 or s_cost > 0:
        if state.gold >= r_cost + s_cost:
            state.gold -= (r_cost + s_cost)
            state.add_log(f"Paid lodging {r_cost:g} gp and stables {s_cost:g} gp.", ref_id="r217", category="upkeep")
        else:
            state.add_log("Cannot afford lodging & stables!", ref_id="r217", category="upkeep")
            _unpaid_lodging_penalties(state)

    # 5. Plague dust (r227 roll 4)
    if state.plague_wounds_per_day > 0:
        state.prince.normal_wounds += state.plague_wounds_per_day
        rec = state.add_roll(state.rng.d6(reason="r227 plague recovery (4+)"))
        if rec.total >= 4:
            state.plague_wounds_per_day = 0
            state.add_log("You recover from the plague dust sickness!", ref_id="r227", category="event")

    # 6. Failing mounts (e096)
    for m in list(state.mounts):
        if m.failing:
            mr = state.add_roll(state.rng.d6(reason="e096 failing mount check"))
            if mr.total == 1 or (mr.total == 2 and not state.moved_today):
                m.failing = False
                state.add_log(f"Your {m.kind} recovers!", ref_id="e096", category="upkeep")
            elif mr.total >= 4:
                state.mounts.remove(m)
                for c in state.party:
                    if c.mount_id == m.id:
                        c.mount_id = None
                state.add_log(f"Your {m.kind} dies from exhaustion.", ref_id="e096", category="upkeep")

    # 7. Separated True Love reunion (r228)
    if state.true_love_separated:
        lr = state.add_roll(state.rng.d2d6(reason="r228 True Love reunion (10-11)"))
        if lr.total in (10, 11):
            state.true_love_separated = False
            state.party.append(
                Character(id=state.next_uid("love"), name=state.separated_love_name or "True Love", combat_skill=2, max_endurance=4, is_true_love=True)
            )
            state.add_log("Your True Love has found and rejoined you!", ref_id="r228", category="event")
        elif lr.total == 12:
            state.true_love_separated = False
            state.add_log("Tragic news: your True Love died trying to reach you.", ref_id="r228", category="event")

    # 8. Escapees & Eagles leave in settlements
    if hex_info.is_settlement:
        state.party = [c for c in state.party if not c.is_escapee and not c.is_fugitive and not c.is_eagle]

    # Reset daily transient flags
    state.free_food_tonight = False
    state.free_lodging_tonight = False
    state.minstrel_prevent_desertion_tonight = False
    return farm_event


def _starve_party(state: GameState) -> None:
    wit = state.effective_wit()
    for ch in list(state.party):
        if ch.is_dead:
            continue
        ch.starvation_days += 1
        if ch.is_prince or ch.is_true_love or ch.is_slave_porter or state.minstrel_prevent_desertion_tonight:
            continue
        r = state.add_roll(state.rng.d2d6(modifier=-wit, reason=f"r216a {ch.name} starvation desertion (4+)"))
        if r.total >= 4:
            state.party.remove(ch)
            state.add_log(f"{ch.name} deserts due to starvation!", ref_id="r216a", category="upkeep")


def _starve_mounts(state: GameState) -> None:
    for m in list(state.mounts):
        m.starvation_days += 1
        if m.base_capacity <= 0:
            state.mounts.remove(m)
            for c in state.party:
                if c.mount_id == m.id:
                    c.mount_id = None
            state.add_log(f"A starving {m.kind} dies.", ref_id="r216", category="upkeep")


def _unpaid_lodging_penalties(state: GameState) -> None:
    wit = state.effective_wit()
    if not state.minstrel_prevent_desertion_tonight:
        for ch in list(state.party):
            if ch.is_prince or ch.is_true_love or ch.is_dead:
                continue
            r = state.add_roll(state.rng.d2d6(modifier=-wit, reason=f"r217 {ch.name} lodging desertion (4+)"))
            if r.total >= 4:
                state.party.remove(ch)
                state.add_log(f"{ch.name} deserts over unpaid lodging!", ref_id="r217", category="upkeep")
    for m in list(state.mounts):
        r = state.add_roll(state.rng.d6(reason=f"r217 unstabled {m.kind} theft (4+)"))
        if r.total >= 4:
            state.mounts.remove(m)
            for c in state.party:
                if c.mount_id == m.id:
                    c.mount_id = None
            state.add_log(f"Thieves steal your unstabled {m.kind}!", ref_id="r217", category="upkeep")
