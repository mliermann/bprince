"""Personal and starship combat resolution (r230, r237) for Star Smuggler."""

from __future__ import annotations

from .data_loader import GameData
from .dice import DiceRoller
from .state import CombatState, EnemyUnit, GameState


def start_combat(
    state: GameState,
    source_event: str,
    title: str,
    enemies: list[EnemyUnit],
    is_space: bool = False,
    can_surrender: bool = True,
    surrender_jail: bool = False,
    reward_sees: int = 0,
) -> None:
    state.combat = CombatState(
        source_event=source_event,
        title=title,
        enemies=enemies,
        round_num=1,
        is_space_combat=is_space,
        can_surrender=can_surrender,
        surrender_jail=surrender_jail,
        reward_sees=reward_sees,
    )
    state.phase = "combat"
    for e in enemies:
        state.record_enemy(e.name, 1)


def apply_starship_crit(state: GameState, data: GameData, dice: DiceRoller) -> str:
    """r237 Critical Hit Table on Antelope-class starship."""
    rec = dice.d6("Starship critical hit", rule_ref="r237")
    crit = data.tables["r237_starship_crits"].get(str(rec.total), {"system": "screens", "text": "Screens offline."})
    sys_key = str(crit["system"])
    if sys_key == "hull_breach":
        state.ship.hull_hits += 1
        state.duke.wounds += 1
        if state.ship.cargo:
            first_key = next(iter(state.ship.cargo))
            state.ship.remove_item(first_key, 1)
            return f"CRITICAL HIT (roll 6): Hull breach! Duke takes 1 wound, 1x {first_key} destroyed."
        return "CRITICAL HIT (roll 6): Hull breach! Duke takes 1 wound."
    if sys_key not in state.ship.broken_systems:
        state.ship.broken_systems.append(sys_key)
    return f"CRITICAL HIT (roll {rec.total}): {crit['text']}"


def resolve_combat_round(
    state: GameState,
    data: GameData,
    dice: DiceRoller,
    action: str,
) -> tuple[bool, list[str]]:
    """Resolve one round of combat. Returns (combat_ended, log_messages)."""
    cb = state.combat
    if cb is None:
        return True, []
    msgs: list[str] = []
    duke = state.duke

    if action == "escape":
        rec = dice.d6("Escape attempt", rule_ref="r230")
        target = 4 if state.cunning >= 4 else 5
        if rec.total <= target:
            msgs.append(f"Escaped from {cb.title} (roll {rec.total} <= {target}).")
            state.combat = None
            state.phase = "action"
            return True, msgs
        msgs.append(f"Failed to break away (roll {rec.total} > {target})! Enemies fire back.")

    elif action == "surrender" and cb.can_surrender:
        msgs.append(f"Surrendered during {cb.title}.")
        state.combat = None
        state.total_fights_lost += 1
        if cb.surrender_jail:
            state.in_jail = True
            state.jail_days = 0
            state.times_jailed += 1
            seized = state.money_on_hand
            state.money_on_hand = 0
            if state.current_system not in state.wanted_systems:
                state.wanted_systems.append(state.current_system)
            state.phase = "jail"
            msgs.append(f"Arrested and jailed! {seized:,} S confiscated; you are now WANTED here.")
        else:
            loss = min(state.money_on_hand, max(100, int(state.money_on_hand * 0.4)))
            state.money_on_hand -= loss
            state.phase = "action"
            msgs.append(f"Bought your life for {loss:,} S.")
        return True, msgs

    elif action in ("shoot", "brawl"):
        state.used_weapons_today = True
        if cb.is_space_combat:
            state.used_ship_today = True
        # Player side attacks (Duke + active crew)
        attackers = [c for c in state.crew if not c.is_dead and not c.is_disabled]
        for ch in attackers:
            targets = cb.active_enemies
            if not targets:
                break
            tgt = targets[0]
            if action == "brawl":
                skill = ch.hand_to_hand
                rec = dice.d6(f"{ch.name} brawl vs {tgt.name} (skill {skill})", rule_ref="r230g")
                hit_val = rec.total
                if hit_val <= skill:
                    dmg = 2 if ch.is_duke and hit_val <= 2 else 1
                    tgt.wounds += dmg
                    msgs.append(f"{ch.name} lands a brawl blow on {tgt.name} for {dmg} dmg (roll {hit_val} <= {skill}).")
                else:
                    msgs.append(f"{ch.name} misses {tgt.name} in close combat (roll {hit_val} > {skill}).")
            else:
                skill = ch.marksmanship + (state.ship.guns_tech if cb.is_space_combat else ch.weapon_tech)
                rec = dice.d6(f"{ch.name} fires at {tgt.name} (target {min(5, skill - 1)}+)", rule_ref="r230d")
                need = max(2, min(5, 7 - min(5, skill)))
                if rec.total >= need:
                    dmg = 2 + (1 if ch.weapon == "heavy_weapon" else 0)
                    tgt.wounds += dmg
                    msgs.append(f"{ch.name} hits {tgt.name} for {dmg} dmg (roll {rec.total} >= {need}).")
                else:
                    msgs.append(f"{ch.name} misses {tgt.name} (roll {rec.total} < {need}).")
            if tgt.is_out:
                msgs.append(f"{tgt.name} is incapacitated!")

    # Check if all enemies defeated
    if not cb.active_enemies:
        loot = cb.reward_sees + sum(e.reward for e in cb.enemies)
        state.money_on_hand += loot
        state.total_fights_won += 1
        msgs.append(f"VICTORY in {cb.title}! Salvaged {loot:,} S.")
        state.combat = None
        state.phase = "action"
        return True, msgs

    # Enemy return fire
    for enemy in cb.active_enemies:
        rec = dice.d6(f"{enemy.name} attacks Duke", rule_ref="r230")
        hit_thresh = 4 if action == "brawl" else 5
        if rec.total >= hit_thresh:
            if cb.is_space_combat:
                state.ship.hull_hits += 1
                msgs.append(f"{enemy.name} hits the Antelope! (Hull {state.ship.hull_hits}/{state.ship.max_hull}, roll {rec.total}).")
                if rec.total == 6:
                    msgs.append(apply_starship_crit(state, data, dice))
            else:
                dmg = 2 if rec.total == 6 else 1
                duke.wounds += dmg
                msgs.append(f"{enemy.name} wounds Duke for {dmg} (END {duke.current_endurance}/{duke.max_endurance}, roll {rec.total}).")
        else:
            msgs.append(f"{enemy.name} misses (roll {rec.total}).")

    cb.round_num += 1
    if state.ship.is_destroyed:
        state.combat = None
        state.total_fights_lost += 1
        msgs.append("The Antelope breaks apart under fire!")
        return True, msgs
    if duke.is_dead:
        state.combat = None
        state.total_fights_lost += 1
        msgs.append("Duke Springer has fallen in combat!")
        return True, msgs
    if duke.is_disabled:
        state.combat = None
        state.total_fights_lost += 1
        if cb.surrender_jail:
            state.in_jail = True
            state.times_jailed += 1
            state.phase = "jail"
            msgs.append("Duke collapses and is dragged off to prison!")
        else:
            state.phase = "action"
            msgs.append("Duke is disabled (0 END)! Seek urgent medical care.")
        return True, msgs
    return False, msgs
