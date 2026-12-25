"""Daily actions (r203): Rest (r222), Ruins (r208), News (r209), Hire (r210), Audience (r211), Offering (r212), Cache (r214)."""

from __future__ import annotations

from .data_loader import GameData
from .economy import can_add_mount, grant_item, recover_cache
from .events.handlers import trigger_event
from .state import Character, GameState, PromptOption
from .travel import available_travel_modes, roll_travel_event_for_line


def is_settlement_available(state: GameState, data: GameData) -> bool:
    info = data.hex_map.get(state.current_hex)
    mem = state.memory(state.current_hex)
    if mem.banned_hex or mem.temple_impure:
        return False
    return (
        info.is_settlement
        or mem.discovered_town
        or mem.discovered_hidden_town
        or mem.discovered_halfling_town
        or mem.discovered_secret_temple
        or mem.discovered_elven_town
        or mem.discovered_elven_fortress
        or mem.discovered_dwarf_mines
        or mem.discovered_wizard_tower
    )


def has_ruins(state: GameState, data: GameData) -> bool:
    return data.hex_map.get(state.current_hex).is_ruins or state.memory(state.current_hex).discovered_ruins


def has_temple(state: GameState, data: GameData) -> bool:
    info = data.hex_map.get(state.current_hex)
    mem = state.memory(state.current_hex)
    return (info.is_temple or mem.discovered_secret_temple) and not mem.temple_impure and not mem.banned_hex


def build_daily_action_options(state: GameState, data: GameData) -> list[PromptOption]:
    info = data.hex_map.get(state.current_hex)
    mem = state.memory(state.current_hex)
    opts: list[PromptOption] = []

    for mode, max_steps in available_travel_modes(state, data):
        label = {
            "foot": f"Travel on Foot ({max_steps} hex) [r204]",
            "mounted": f"Travel Mounted (1–{max_steps} hexes) [r204]",
            "airborne": f"Fly Airborne (1–{max_steps} hexes) [r204d]",
            "raft": "Raft on River [r213]",
        }[mode]
        opts.append(PromptOption(id=f"travel:{mode}", label=label))

    opts.append(PromptOption(id="rest", label="Rest & Heal (+1 END if safe) [r222]"))

    if state.current_hex in state.caches:
        opts.append(PromptOption(id="search_cache", label="Search Hidden Cache [r214]"))

    if has_ruins(state, data):
        opts.append(PromptOption(id="search_ruins", label="Search Ruins [r208]"))

    if is_settlement_available(state, data):
        if not mem.discovered_hidden_town:
            opts.append(PromptOption(id="news", label="Seek News & Information [r209]"))
        if info.is_town or info.is_castle or mem.discovered_hidden_town or mem.discovered_halfling_town or mem.discovered_elven_town or mem.discovered_elven_fortress or mem.discovered_dwarf_mines:
            opts.append(PromptOption(id="hire", label="Seek to Hire Followers [r210]", enabled=not mem.banned_hire))
        opts.append(PromptOption(id="audience", label="Seek Audience with Lord [r211]", enabled=not mem.audience_banned and state.day >= mem.audience_cooldown_day))
        if has_temple(state, data):
            opts.append(PromptOption(id="offering", label="Make Temple Offering (1 gp) [r212]", enabled=state.gold >= 1))
            opts.append(PromptOption(id="offering_rich", label="Rich Temple Offering (10 gp, +1) [r212]", enabled=state.gold >= 10))
        opts.append(PromptOption(id="buy_food", label="Buy 5 Food Stores (5 gp) [r215e]", enabled=state.gold >= 5))

    if mem.audience_clothes_required and is_settlement_available(state, data):
        opts.append(PromptOption(id="buy_clothes", label="Buy Fine Clothes (10 gp) [e149]", enabled=state.gold >= 10))
    if state.has_any_item("trollskin") and is_settlement_available(state, data):
        opts.append(PromptOption(id="sell_trollskin", label="Sell Trollskin (+50 gp) [e057]"))
    if state.has_any_item("rocs_beak") and is_settlement_available(state, data):
        opts.append(PromptOption(id="sell_rocs_beak", label="Sell Roc's Beak (+35 gp) [e099]"))
    if state.true_heir_in_party and state.current_hex == "1212":
        opts.append(PromptOption(id="depose_huldra", label="Reveal True Heir at Huldra Castle! [e144]"))

    return opts


def _roll_ruins_search(state: GameState, data: GameData) -> None:
    rec = state.add_roll(state.rng.d2d6(reason="r208 Search Ruins"))
    eid = str(data.action_tables["r208_ruins"][str(rec.total)])
    trigger_event(state, data, eid)


def perform_rest(state: GameState, data: GameData) -> None:
    state.rested_today = True
    hex_info = data.hex_map.get(state.current_hex)
    if not hex_info.is_settlement:
        ev = roll_travel_event_for_line(state, data, hex_info.terrain)
        if ev is not None:
            state.add_log("Rest interrupted by an encounter!", ref_id="r222", category="event")
            trigger_event(state, data, ev)
            return
    healed = 0
    for c in state.party:
        if not c.is_dead and c.normal_wounds > 0:
            c.normal_wounds -= 1
            healed += 1
    for m in state.mounts:
        m.untrained = False
    state.add_log(f"Peaceful day of rest ({healed} character(s) healed 1 wound).", ref_id="r222", category="info")


def perform_news(state: GameState, data: GameData, spend_5: bool = False) -> None:
    mem = state.memory(state.current_hex)
    mod = (1 if mem.news_bonus else 0) + (1 if state.effective_wit() >= 5 else 0) + (-1 if mem.halfling_hostile else 0)
    if spend_5 and state.gold >= 5:
        state.gold -= 5
        mod += 1
    rec = state.add_roll(state.rng.d2d6(modifier=mod, reason="r209 Seek News"))
    total = max(2, min(12, rec.total))
    entry = data.action_tables["r209_news"][str(total)]
    code = entry["code"]
    state.add_log(entry["text"], ref_id="r209", category="event")
    if code == "thieves_den":
        state.gold += 50
    elif code == "secret_rites":
        mem.temple_secret_bonus = True
    elif code == "feel_at_home":
        mem.news_bonus = True
    elif code == "cheaper_lodging":
        mem.cheap_lodging = True
    elif code == "cutpurse":
        state.gold = int(state.gold // 2)
    elif code == "thieves_guild":
        state.gold += 200
        state.add_log("Guild heist nets 200 gp! Paid 20 gp cut to stay welcome.", ref_id="r209", category="event")
        state.gold -= 20
    elif code == "informant" and state.gold >= 10:
        state.gold -= 10
        r = state.add_roll(state.rng.d6(reason="r209 informant secret")).total
        target = entry["table"][str(r)]
        if target != "bogus":
            trigger_event(state, data, target)
    elif "event" in entry:
        trigger_event(state, data, entry["event"])

    if mem.discovered_halfling_town and not mem.halfling_hostile:
        state.free_food_tonight = True
        state.add_log("Halflings wine and dine you for free tonight (e070)!", ref_id="e070", category="event")


def perform_hire(state: GameState, data: GameData) -> None:
    mem = state.memory(state.current_hex)
    mod = (1 if mem.news_bonus else 0) + (-1 if mem.halfling_hostile else 0)
    rec = state.add_roll(state.rng.d2d6(modifier=mod, reason="r210 Seek to Hire"))
    total = max(2, min(12, rec.total))
    entry = data.action_tables["r210_hire"][str(total)]
    code = entry["code"]
    state.add_log(entry["text"], ref_id="r210", category="event")
    if code == "freeman":
        state.party.append(Character(id=state.next_uid("chr"), name="Freeman", combat_skill=3, max_endurance=4))
    elif code == "lancer" and state.gold >= 3:
        state.gold -= 3
        state.party.append(Character(id=state.next_uid("chr"), name="Lancer", combat_skill=5, max_endurance=5, daily_wage=3.0))
        can_add_mount(state, kind="horse")
    elif code == "mercenaries" and state.gold >= 2:
        state.gold -= 2
        state.party.append(Character(id=state.next_uid("chr"), name="Mercenary", combat_skill=4, max_endurance=4, daily_wage=2.0))
    elif code in ("horse_dealer", "honest_horse_dealer"):
        price = int(entry["price"])
        if state.gold >= price:
            state.gold -= price
            can_add_mount(state, kind="horse")
            state.add_log(f"Bought a horse for {price} gp.", ref_id="r210", category="event")
    elif code == "guide" and state.gold >= 2:
        state.gold -= 2
        state.party.append(Character(id=state.next_uid("chr"), name="Local Guide", combat_skill=2, max_endurance=3, daily_wage=2.0, is_guide=True))
    elif code == "henchmen" and state.gold >= 1:
        state.gold -= 1
        state.party.append(Character(id=state.next_uid("chr"), name="Henchman", combat_skill=3, max_endurance=3, daily_wage=1.0))
    elif code == "slave_market":
        trigger_event(state, data, "e163")
    elif code == "fallback_news":
        perform_news(state, data)
    elif code == "runaway":
        state.party.append(Character(id=state.next_uid("chr"), name="Runaway", combat_skill=1, max_endurance=3))
    elif code == "porters_and_guide" and state.gold >= 0.5:
        state.gold -= 0.5
        state.party.append(Character(id=state.next_uid("chr"), name="Porter", combat_skill=1, max_endurance=2, daily_wage=0.5, is_porter=True))


def perform_audience(state: GameState, data: GameData, bonus: int = 0) -> None:
    info = data.hex_map.get(state.current_hex)
    mem = state.memory(state.current_hex)
    if state.current_hex == "1212" or mem.discovered_dwarf_mines:
        tkey = "huldra"
    elif state.current_hex == "0323":
        tkey = "drogat"
    elif state.current_hex == "1923":
        tkey = "aeravir"
    elif info.is_temple or mem.discovered_secret_temple or mem.discovered_wizard_tower:
        tkey = "temple"
    else:
        tkey = "town"

    mod = bonus + mem.audience_next_bonus + (-1 if mem.halfling_hostile else 0)
    mem.audience_next_bonus = 0
    if mem.audience_purify_done:
        mod += 2
        mem.audience_purify_done = False
        mem.audience_purify_required = False
    if tkey == "temple":
        if state.has_cleric():
            mod += 1
        if state.has_magic_user():
            mod -= 2
        if state.chaga_doses > 0:
            state.chaga_doses -= 1
            mod += 1
    if tkey == "drogat" and state.has_any_item("e192"):
        mod += 1
    if tkey == "aeravir" and "e145" in state.known_secrets:
        mod += 1
    if tkey == "drogat" and "e146" in state.known_secrets:
        mod += 1
    if state.has_any_item("e157"):
        state.prince.remove_item("e157")
        mod += 2

    table = data.action_tables["r211_audience"][tkey]
    rec = state.add_roll(state.rng.d2d6(modifier=mod, reason=f"r211 audience ({tkey})"))
    # Lookup exact or '+' bucket
    entry = None
    for k, v in table.items():
        if k.endswith("+") and rec.total >= int(k[:-1]):
            entry = v
            break
        if k == str(rec.total):
            entry = v
            break
    if entry is None:
        entry = table[sorted(table.keys(), key=lambda x: int(x.rstrip("+")))[0 if rec.total < 5 else -1]]

    if entry.get("code") == "permanent_refusal":
        mem.audience_banned = True
        state.add_log("Audience permanently refused!", ref_id="r211", category="event")
        return
    if entry.get("code") == "refused":
        state.add_log("Audience refused today; you may try again.", ref_id="r211", category="event")
        return
    if entry.get("code") == "dragons_eye_gate":
        ev = entry["event_with"] if state.has_any_item("dragons_eye") else entry["event_without"]
        trigger_event(state, data, ev)
        return
    if entry.get("code") == "rocs_beak_gate":
        ev = entry["event_with"] if state.has_any_item("rocs_beak") else entry["event_without"]
        trigger_event(state, data, ev)
        return
    if entry.get("code") == "griffon_claw_gate":
        if state.has_any_item("griffon_claws"):
            trigger_event(state, data, entry["event_with"])
        else:
            state.add_log("Audience refused without Griffon's Claws.", ref_id="r211")
        return

    raw_ev = entry["event"]
    resolved, note = state.errata.resolve_ref(raw_ev)
    if note:
        state.add_log(f"[{note}]", ref_id="r211", category="errata")
    trigger_event(state, data, resolved)


def perform_offering(state: GameState, data: GameData, rich: bool = False) -> None:
    cost = 10 if rich else 1
    if state.gold < cost:
        return
    state.gold -= cost
    mem = state.memory(state.current_hex)
    # Fulfill any purification requirement across all hexes
    for hm in state.hex_memory.values():
        if hm.audience_purify_required:
            hm.audience_purify_done = True

    mod = (1 if rich else 0) + (1 if mem.temple_secret_bonus else 0) + mem.offering_bonus_tomorrow
    mem.offering_bonus_tomorrow = 0
    if state.chaga_doses > 0:
        state.chaga_doses -= 1
        mod += 1

    rec = state.add_roll(state.rng.d2d6(modifier=mod, reason="r212 Temple Offering"))
    key = "14+" if rec.total >= 14 else str(max(2, rec.total))
    entry = data.action_tables["r212_offering"][key]
    code = entry.get("code")
    state.add_log(entry["text"], ref_id="r212", category="event")
    if code == "impure_temple":
        mem.temple_impure = True
        trigger_event(state, data, "e061")
    elif code == "curse":
        mem.banned_hire = True
        for c in list(state.party):
            if not c.is_prince and not c.is_true_love and state.add_roll(state.rng.d6(reason=f"r212 curse vs {c.name}")).total != 1:
                state.party.remove(c)
    elif code == "insulted":
        trigger_event(state, data, "e060")
    elif code == "free_stay":
        state.free_food_tonight = True
        state.free_lodging_tonight = True
    elif code == "tomorrow_plus_1":
        mem.offering_bonus_tomorrow = 1
    elif code == "monk_joins":
        state.party.append(Character(id=state.next_uid("mnk"), name="Temple Monk", combat_skill=2, max_endurance=3, is_cleric=True, is_guide=True, guide_hexes=[state.current_hex]))
    elif code == "priestess_love":
        mem.banned_hex = True
        state.party.append(Character(id=state.next_uid("pri"), name="Priestess", combat_skill=2, max_endurance=4, is_true_love=True, is_cleric=True))
        from .economy import roll_treasure
        roll_treasure(state, data, 100, "r212 stolen temple treasure")
        from .travel import random_escape_hex
        random_escape_hex(state, data)
    elif code == "secret_or_plus_3":
        r = state.add_roll(state.rng.d6(reason="r212 high priest secret"))
        trigger_event(state, data, "e144" if r.total <= 2 else ("e145" if r.total <= 4 else "e146"))
    elif code == "staff_of_command":
        grant_item(state, "staff_of_command")
        for i in range(2):
            state.party.append(Character(id=state.next_uid("wmk"), name=f"Warrior Monk #{i+1}", combat_skill=5, max_endurance=6, is_cleric=True))
            can_add_mount(state, kind="horse")
    elif "event" in entry:
        trigger_event(state, data, entry["event"])


def perform_search_cache(state: GameState, data: GameData) -> None:
    hex_info = data.hex_map.get(state.current_hex)
    ev = roll_travel_event_for_line(state, data, hex_info.terrain)
    if ev is not None:
        trigger_event(state, data, ev)
        if state.combat is None and state.outcome is None:
            recover_cache(state)
    else:
        recover_cache(state)
