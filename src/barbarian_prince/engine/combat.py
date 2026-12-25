"""Combat engine implementing r220, r221, r300-r310, r330, and special combat hooks.

Honors IMPLEMENTATION.md decisions:
  - Decision #2: Combat table totals >20 inflict 6 wounds; <-1 miss.
  - Decision #3: Serious wound at ceil(endurance / 2) (END 9 -> 5 wounds).
"""

from __future__ import annotations

from .data_loader import GameData
from .economy import roll_treasure
from .state import Character, CombatState, EnemyUnit, GameState, Prompt, PromptOption
from .victory import check_prince_death


def lookup_combat_wounds(data: GameData, total: int, clamp_bounds: bool = True) -> int:
    table = data.combat_table["wounds_by_total"]
    bounds = data.combat_table["bounds_policy"]
    if clamp_bounds:
        if total > int(bounds["max_key"]):
            return int(bounds["above_max_wounds"])
        if total < int(bounds["min_key"]):
            return int(bounds["below_min_wounds"])
    return int(table.get(str(total), 0))


def resolve_initiative_rule(state: GameState, data: GameData, rule_id: str) -> tuple[bool, str | None]:
    """Resolve r300-r310 (or r330 roll) into (party_strikes_first, surprise_side)."""
    if rule_id == "r330":
        rec = state.add_roll(state.rng.d2d6(reason="r330 battle situation"))
        key = str(max(2, min(12, rec.total)))
        rule_id = data.action_tables["r330_battle_ref"][key]
        state.add_log(f"r330 resolved to {rule_id}.", ref_id="r330", category="combat")

    wit = state.effective_wit()
    if rule_id == "r300":
        return True, "party"
    if rule_id == "r301":
        r = state.add_roll(state.rng.d6(reason="r301 surprise check"))
        return True, ("party" if wit >= r.total else None)
    if rule_id == "r302":
        r = state.add_roll(state.rng.d6(reason="r302 surprise check"))
        return True, ("party" if wit > r.total else None)
    if rule_id == "r303":
        r = state.add_roll(state.rng.d6(reason="r303 surprise check (party size)"))
        return True, ("party" if len(state.party) < r.total else None)
    if rule_id == "r304":
        return True, None
    if rule_id == "r305":
        r = state.add_roll(state.rng.d6(reason="r305 attack initiative"))
        return (wit >= r.total), None
    if rule_id == "r306":
        r = state.add_roll(state.rng.d6(reason="r306 attacked initiative"))
        return (wit > r.total), None
    if rule_id == "r307":
        return False, None
    if rule_id == "r308":
        r = state.add_roll(state.rng.d6(reason="r308 sense danger"))
        return False, (None if wit >= r.total else "enemy")
    if rule_id == "r309":
        r = state.add_roll(state.rng.d6(reason="r309 sense danger"))
        return False, (None if wit > r.total else "enemy")
    if rule_id == "r310":
        return False, "enemy"
    return True, None


def start_combat(
    state: GameState,
    data: GameData,
    event_id: str,
    enemies: list[EnemyUnit],
    rule_id: str = "r304",
    can_escape: bool = True,
    escape_requires_mount: bool = False,
    special: str | None = None,
    web_penalty: bool = False,
) -> None:
    party_first, surprise = resolve_initiative_rule(state, data, rule_id)
    state.combat = CombatState(
        event_id=event_id,
        enemies=enemies,
        round_num=1,
        party_strikes_first=party_first,
        surprise_side=surprise,
        bonus_round_done=(surprise is None),
        can_escape=can_escape,
        escape_requires_mount=escape_requires_mount,
        special=special,
        web_penalty=web_penalty,
    )
    _auto_matchups(state)
    state.phase = "combat"
    state.add_log(
        f"Combat started ({event_id}) vs {len(enemies)} enemy(s)! "
        f"First: {'Party' if party_first else 'Enemies'}"
        + (f" [SURPRISE: {surprise}]" if surprise else ""),
        ref_id=event_id,
        category="combat",
    )


def _auto_matchups(state: GameState) -> None:
    assert state.combat is not None
    alive_enemies = [e for e in state.combat.enemies if not e.is_dead and not e.is_unconscious]
    if not alive_enemies:
        return
    matchups: dict[str, str] = {}
    alive_party = [c for c in state.party if not c.is_dead and not c.is_unconscious]
    for idx, ch in enumerate(alive_party):
        matchups[ch.id] = alive_enemies[idx % len(alive_enemies)].id
    state.combat.matchups = matchups


def build_combat_prompt(state: GameState, data: GameData) -> Prompt:
    assert state.combat is not None
    cb = state.combat
    alive_enemies = [e for e in cb.enemies if not e.is_dead and not e.is_unconscious]
    lines = [
        f"Round {cb.round_num} — First Strike: {'Party' if cb.party_strikes_first else 'Enemy'}"
        + (f" | SURPRISE: {cb.surprise_side}" if not cb.bonus_round_done and cb.surprise_side else ""),
        "Enemies: " + ", ".join(f"{e.name} (CS {e.effective_cs}, END {e.max_endurance - e.total_wounds}/{e.max_endurance})" for e in alive_enemies),
    ]
    opts = [PromptOption(id="fight_round", label="Fight Combat Round (r220)")]
    if cb.can_escape:
        opts.append(PromptOption(id="escape", label="Attempt Group Escape (4+ on 1d6)"))
    if not cb.bonus_round_done and cb.surprise_side == "party" and state.has_any_item("e190"):
        opts.append(PromptOption(id="nerve_gas", label="Hurl Nerve Gas Bomb (e190)"))
    if state.has_any_item("e141"):
        opts.append(PromptOption(id="hydras_teeth", label="Scatter Hydra's Teeth (e141)"))
    if cb.event_id == "e054" or cb.event_id == "e056":
        opts.append(PromptOption(id="surrender", label="Surrender (e061)"))
    return Prompt(
        kind="combat",
        title=f"Combat — {data.event_title(cb.event_id)}",
        text="\n".join(lines),
        ref_id=cb.event_id,
        options=opts,
        meta={"combat": cb.to_dict()},
    )


def _apply_damage_to_char(state: GameState, ch: Character, normal: int, poison: int = 0) -> None:
    if normal + poison <= 0:
        return
    # e191 Resistance Ring
    if ch.has_item("e191"):
        r = state.add_roll(state.rng.d2d6(reason=f"{ch.name} Resistance Ring (e191)"))
        if r.total <= 8:
            state.add_log(f"{ch.name}'s Resistance Ring wards off all wounds!", ref_id="e191", category="combat")
            return
        if r.total <= 11:
            if normal > 0:
                normal -= 1
            elif poison > 0:
                poison -= 1
            state.add_log(f"{ch.name}'s Resistance Ring deflects 1 wound!", ref_id="e191", category="combat")
        else:
            ch.remove_item("e191")
            normal += 1
            state.add_log(f"{ch.name}'s Resistance Ring melts (+1 wound)!", ref_id="e191", category="combat")

    # e187 Anti-poison Amulet
    if poison > 0 and ch.has_item("e187"):
        state.add_log(f"{ch.name}'s Anti-poison Amulet blocks {poison} poison wound(s).", ref_id="e187", category="combat")
        poison = 0
        wear = state.add_roll(state.rng.d2d6(reason="e187 Anti-poison Amulet wear"))
        if wear.total == 12:
            ch.remove_item("e187")
            state.add_log(f"{ch.name}'s Anti-poison Amulet is exhausted and discarded.", ref_id="e187", category="combat")

    ch.normal_wounds += normal
    ch.poison_wounds += poison
    state.add_log(
        f"{ch.name} suffers {normal} normal" + (f" + {poison} poison" if poison else "") +
        f" wound(s) ({ch.current_endurance}/{ch.effective_endurance} END).",
        ref_id="r221",
        category="combat",
    )
    if ch.is_unconscious and ch.is_prince:
        _handle_prince_unconscious(state)


def _handle_prince_unconscious(state: GameState) -> None:
    """r221b: followers check attitude on Prince unconsciousness (4+ carry, 3- desert)."""
    followers = [c for c in state.party if not c.is_prince and not c.is_dead]
    if not followers:
        return
    r = state.add_roll(state.rng.d6(reason="r221b follower attitude (unconscious Prince)"))
    if r.total <= 3:
        state.add_log("Followers desert you while unconscious, taking your wealth & possessions!", ref_id="r221b", category="combat")
        state.gold = 0.0
        state.prince.items.clear()
        state.party = [c for c in state.party if c.is_prince or c.is_true_love]
        if any(c.is_true_love for c in state.party):
            state.add_log("Your True Love stays loyally by your side!", ref_id="r228", category="event")


def _strike_party_at_enemy(state: GameState, data: GameData, ch: Character, en: EnemyUnit) -> int:
    assert state.combat is not None
    ceil_r = state.errata.serious_wound_ceil
    cs_att = ch.effective_cs - (1 if state.combat.web_penalty else 0)
    mod = cs_att - en.effective_cs
    if en.is_seriously_wounded(ceil_r):
        mod += 2
    if ch.total_wounds >= 1:
        mod -= 1
    if ch.is_seriously_wounded(ceil_r):
        mod -= 1
    rec = state.add_roll(state.rng.d2d6(modifier=mod, reason=f"{ch.name} strikes {en.name}"))
    wounds = lookup_combat_wounds(data, rec.total, clamp_bounds=state.errata.clamp_combat_table)
    if wounds <= 0:
        return 0

    magic_weapon = ch.has_item("e186") or ch.is_magic_user or ch.is_cleric
    if en.is_spectre and not magic_weapon and not ch.poison_weapon_active:
        state.add_log(f"{en.name} ignores normal wounds! (Need magic/poison weapon.)", ref_id="e034", category="combat")
        return 0

    normal = wounds
    poison = 0
    if ch.has_item("e186"):
        poison = wounds
        normal = 0
    elif ch.poison_weapon_active:
        poison = wounds
    en.normal_wounds += normal
    en.poison_wounds += poison
    state.add_log(
        f"{en.name} takes {wounds} wound(s) ({max(0, en.max_endurance - en.total_wounds)}/{en.max_endurance} END).",
        ref_id="r220c",
        category="combat",
    )
    if en.is_dead:
        ch.kills += 1
        state.add_log(f"{ch.name} slays {en.name}!", ref_id="r220", category="combat")
        if en.is_priest and ch.is_prince:
            mc = state.add_roll(state.rng.d6(reason="e018 Mark of Cain check"))
            if mc.total >= 5:
                state.mark_of_cain = True
                state.add_log("Slain Priest curses you with the Mark of Cain!", ref_id="e018", category="event")
        return 1
    return 0


def _strike_enemy_at_party(state: GameState, data: GameData, en: EnemyUnit, ch: Character) -> None:
    assert state.combat is not None
    # e023 Wizard fireball check
    if en.is_wizard:
        fb = state.add_roll(state.rng.d6(reason="e023 Wizard fireball check"))
        if fb.total >= 5:
            dmg = state.add_roll(state.rng.d6(reason="e023 Fireball damage to party"))
            for pc in list(state.party):
                if not pc.is_dead:
                    _apply_damage_to_char(state, pc, dmg.total)
            return

    ceil_r = state.errata.serious_wound_ceil
    att_cs = en.first_strike_cs_override if (en.first_strike_cs_override and state.combat.round_num == 1) else en.effective_cs
    # e193 Shield of Light reduces opponent CS by 1
    if state.combat.use_shield_of_light and state.has_any_item("e193"):
        att_cs = max(0, att_cs - 1)
    mod = att_cs - ch.effective_cs
    if ch.is_seriously_wounded(ceil_r):
        mod += 2
    if en.total_wounds >= 1:
        mod -= 1
    if en.is_seriously_wounded(ceil_r):
        mod -= 1
    rec = state.add_roll(state.rng.d2d6(modifier=mod, reason=f"{en.name} strikes {ch.name}"))
    wounds = lookup_combat_wounds(data, rec.total, clamp_bounds=state.errata.clamp_combat_table)
    if wounds <= 0:
        return
    if en.is_spider:
        _apply_damage_to_char(state, ch, 0, poison=wounds)
    else:
        _apply_damage_to_char(state, ch, wounds)


def _party_attack_phase(state: GameState, data: GameData) -> int:
    assert state.combat is not None
    cb = state.combat
    kills = 0
    _auto_matchups(state)
    enemy_by_id = {e.id: e for e in cb.enemies}
    for ch in state.party:
        if ch.is_dead or ch.is_unconscious:
            continue
        eid = cb.matchups.get(ch.id)
        target = enemy_by_id.get(eid) if eid else None
        if not target or target.is_dead or target.is_unconscious:
            alive = [e for e in cb.enemies if not e.is_dead and not e.is_unconscious]
            if not alive:
                break
            target = alive[0]
        kills += _strike_party_at_enemy(state, data, ch, target)
    return kills


def _enemy_attack_phase(state: GameState, data: GameData) -> None:
    assert state.combat is not None
    cb = state.combat
    alive_party = [c for c in state.party if not c.is_dead]
    if not alive_party:
        return
    for en in cb.enemies:
        if en.is_dead or en.is_unconscious:
            continue
        if en.target_prince_only:
            target = state.prince
        else:
            # Prefer whoever is matched against this enemy
            matched = [c for c in alive_party if not c.is_dead and cb.matchups.get(c.id) == en.id]
            target = matched[0] if matched else alive_party[0]
        _strike_enemy_at_party(state, data, en, target)
        if state.prince.is_dead:
            break


def _check_enemy_rout(state: GameState) -> bool:
    assert state.combat is not None
    alive = [e for e in state.combat.enemies if not e.is_dead and not e.is_unconscious]
    if not alive:
        return False
    if any(e.combat_skill >= 9 or e.max_endurance >= 9 for e in alive):
        return False
    r = state.add_roll(state.rng.d6(reason="r220f enemy rout check"))
    if r.total == 6:
        state.combat.enemy_routed = True
        state.add_log("Surviving enemies break and flee in terror (rout r220f)!", ref_id="r220f", category="combat")
        return True
    return False


def finish_combat(state: GameState, data: GameData) -> None:
    """Resolve post-combat loot (r225), special trophies, durability checks, and clean up."""
    assert state.combat is not None
    cb = state.combat

    # Remove dead followers (but never Prince, handled by victory.check_prince_death)
    state.party = [c for c in state.party if c.is_prince or not c.is_dead]

    # Shield of Light (e193) durability check
    if cb.use_shield_of_light and state.has_any_item("e193"):
        r = state.add_roll(state.rng.d6(reason="e193 Shield of Light wear"))
        if r.total == 6:
            for c in state.party:
                if c.remove_item("e193"):
                    state.add_log("The Shield of Light shatters after battle!", ref_id="e193", category="combat")
                    break

    # Poison weapon wear check (e185)
    for c in state.party:
        if c.poison_weapon_active:
            r = state.add_roll(state.rng.d6(reason=f"{c.name} poison weapon wear (e185)"))
            if r.total == 6:
                c.poison_weapon_active = False
                state.add_log(f"Poison wore off {c.name}'s weapon.", ref_id="e185", category="combat")

    # Remove temporary Hydra's Teeth warriors
    state.party = [c for c in state.party if not c.name.startswith("Undead Warrior")]

    won = not cb.enemy_routed and all(e.is_dead or e.is_unconscious for e in cb.enemies)
    if won and not state.prince.is_dead:
        from .economy import grant_item

        for en in cb.enemies:
            if en.wealth_code > 0:
                roll_treasure(state, data, en.wealth_code, reason=en.name)
        if cb.event_id == "e057":
            grant_item(state, "trollskin")
        elif cb.event_id == "e098":
            grant_item(state, "dragons_eye")
        elif cb.event_id == "e099":
            grant_item(state, "rocs_beak")
        elif cb.event_id == "e100":
            grant_item(state, "griffon_claws")
        elif cb.event_id == "e083":
            food = state.add_roll(state.rng.d2d6(reason="e083 boar meat"))
            state.food += food.total
            state.add_log(f"Harvested {food.total} food units from the Wild Boar.", ref_id="e083", category="event")
        elif cb.event_id == "e047":
            state.wit_and_wiles = min(6, state.wit_and_wiles + 1)
            state.gold *= 2
            state.add_log("Mirror-self defeated! +1 permanent W&W and doubled wealth!", ref_id="e047", category="event")
        elif cb.event_id == "e123":
            knight = next((e for e in cb.enemies if e.is_knight), None)
            if knight and knight.is_unconscious:
                state.party.append(
                    Character(id=state.next_uid("chr"), name="Bridge Knight", combat_skill=8, max_endurance=8)
                )
                state.add_log("The Bridge Knight yields and joins your party at no wage!", ref_id="e123", category="event")

    check_prince_death(state, allow_resurrection=False)
    state.combat = None
    if state.outcome is None:
        state.phase = "event" if state.continuation_stack else "action"


def step_combat(state: GameState, data: GameData, choice: str) -> str:
    """Process one player combat choice; returns 'continue', 'finished', or 'escaped'."""
    assert state.combat is not None
    cb = state.combat

    if choice == "surrender":
        state.add_log("Your party surrenders to overwhelming foes!", ref_id=cb.event_id, category="combat")
        state.combat = None
        from .events.handlers import trigger_event
        trigger_event(state, data, "e061")
        return "finished"

    if choice == "escape":
        r = state.add_roll(state.rng.d6(reason="r220e combat escape (4+)"))
        if r.total >= 4:
            state.add_log("Successful escape from combat!", ref_id="r220e", category="combat")
            state.combat = None
            return "escaped"
        state.add_log("Escape failed! Enemies strike freely!", ref_id="r220e", category="combat")
        _enemy_attack_phase(state, data)
        if state.prince.is_dead:
            finish_combat(state, data)
            return "finished"
        cb.round_num += 1
        return "continue"

    if choice == "nerve_gas":
        for c in state.party:
            if c.remove_item("e190"):
                break
        state.add_log("Hurled the Nerve Gas Bomb (e190)!", ref_id="e190", category="combat")
        for en in list(cb.enemies):
            if en.is_dead:
                continue
            r = state.add_roll(state.rng.d6(reason=f"e190 gas vs {en.name}"))
            if r.total <= 4:
                en.normal_wounds = en.max_endurance
            elif r.total == 5:
                cb.enemies.remove(en)
        cb.bonus_round_done = True
        if all(e.is_dead for e in cb.enemies):
            finish_combat(state, data)
            return "finished"
        return "continue"

    if choice == "hydras_teeth":
        for c in state.party:
            if c.remove_item("e141"):
                break
        n = state.add_roll(state.rng.d2d6(reason="e141 Hydra's Teeth warriors"))
        for i in range(n.total):
            state.party.append(
                Character(id=state.next_uid("ht"), name=f"Undead Warrior {i+1}", combat_skill=5, max_endurance=4)
            )
        state.add_log(f"{n.total} undead warriors rise to fight for you!", ref_id="e141", category="combat")
        return "continue"

    # Normal round / surprise bonus round
    if not cb.bonus_round_done and cb.surprise_side is not None:
        if cb.surprise_side == "party":
            kills = _party_attack_phase(state, data)
            if kills and _check_enemy_rout(state):
                finish_combat(state, data)
                return "finished"
        else:
            _enemy_attack_phase(state, data)
        cb.bonus_round_done = True
    else:
        if cb.party_strikes_first:
            kills = _party_attack_phase(state, data)
            if kills and not all(e.is_dead for e in cb.enemies) and _check_enemy_rout(state):
                finish_combat(state, data)
                return "finished"
            if any(not e.is_dead and not e.is_unconscious for e in cb.enemies):
                _enemy_attack_phase(state, data)
        else:
            _enemy_attack_phase(state, data)
            if not state.prince.is_dead:
                kills = _party_attack_phase(state, data)
                if kills and not all(e.is_dead for e in cb.enemies) and _check_enemy_rout(state):
                    finish_combat(state, data)
                    return "finished"

        # End-of-round special hooks
        for en in cb.enemies:
            if en.is_troll and not en.is_dead and en.normal_wounds > 0:
                en.normal_wounds = max(0, en.normal_wounds - 1)
                state.add_log(f"{en.name} regenerates 1 wound!", ref_id="e057", category="combat")
        if cb.special == "e075_wolves" and any(not e.is_dead for e in cb.enemies) and state.mounts:
            lost = state.mounts.pop(0)
            for c in state.party:
                if c.mount_id == lost.id:
                    c.mount_id = None
            state.add_log(f"Wolves tear down a {lost.kind} during the night!", ref_id="e075", category="combat")
        cb.round_num += 1

    # Check combat end
    if state.prince.is_dead or all(e.is_dead or e.is_unconscious for e in cb.enemies):
        finish_combat(state, data)
        return "finished"
    if cb.event_id == "e008":
        r = state.add_roll(state.rng.d6(reason="e008 Halfling flees (2+)"))
        if r.total >= 2:
            state.add_log("The Halfling escapes into the brush!", ref_id="e008", category="combat")
            state.combat = None
            return "finished"
    if cb.event_id == "e123" and state.prince.is_unconscious:
        state.combat = None
        return "finished"
    return "continue"
