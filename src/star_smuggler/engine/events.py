"""Entry/contact table lookup (r233, r205) and interactive event resolution for Star Smuggler."""

from __future__ import annotations

from .combat import start_combat
from .data_loader import GameData
from .dice import DiceRoller
from .economy import make_trade_offer
from .state import Character, EnemyUnit, GameState, Prompt, PromptOption
from .victory import trigger_defeat


def lookup_r233(
    state: GameState,
    data: GameData,
    dice: DiceRoller,
    terrain: str,
    is_entry: bool,
) -> tuple[str, int]:
    """Roll on r233 Entry & Contact Table. Returns (code, roll_total)."""
    rows = data.tables["r233_entry_contact"]
    cols = rows.get(terrain) or rows.get("City")
    if is_entry:
        rec = dice.d6(f"Entry check in {terrain} (1d6-1)", modifier=-1, rule_ref="r233")
        idx = max(0, min(6, rec.total))
    else:
        bonus = state.consecutive_contact_days.get(state.current_node, 0)
        rec = dice.d6(f"Contact try in {terrain} (+{bonus} consecutive days)", modifier=bonus, rule_ref="r233")
        idx = max(0, min(6, rec.total))
    code = str(cols[idx])

    if code == "SYST":
        s_rec = dice.d6(f"System table ({data.system_meta(state.current_system).name})", rule_ref="r233")
        code = str(data.tables["r233_syst"].get(state.current_system, {}).get(str(s_rec.total), "e025"))
    elif code.startswith("r205"):
        sub = data.tables["r205_tables"].get(code)
        if sub:
            cnt = 2 if sub["dice"] == "2d6" else 1
            sub_rec = dice.roll(cnt, 6, reason=f"Area contact subtable {code}", rule_ref=code)
            picked = str(sub["entries"].get(str(sub_rec.total), "none"))
            if picked == "none":
                return "none", rec.total
            code = picked
    return code, rec.total


def resolve_stasis_recovery(state: GameState, data: GameData, dice: DiceRoller) -> str:
    """r240 Recovery from Stasis Table."""
    state.times_in_stasis += 1
    rec = dice.d6("Stasis recovery roll", rule_ref="r240")
    entry = data.tables["r240_stasis"][str(rec.total)]
    outcome = str(entry["outcome"])
    text = str(entry["text"])
    mult = float(entry["cash_mult"])
    if outcome.startswith("defeat"):
        state.add_log(f"STASIS ({rec.total}): {text}", category="stasis", ref_id="r240")
        trigger_defeat(state, text, data=data, ref_id="r240")
        return text
    if mult < 1.0:
        state.money_on_hand = int(state.money_on_hand * mult)
        for sid in list(state.bank_accounts):
            state.bank_accounts[sid] = int(state.bank_accounts[sid] * mult)
    state.day += 10
    state.add_log(f"STASIS ({rec.total}): {text}", category="stasis", ref_id="r240")
    return text


def _event_excerpt(meta: dict | None, fallback: str) -> str:
    if not meta:
        return fallback
    txt = str(meta.get("text", "")).strip()
    if not txt:
        return fallback
    if len(txt) > 360:
        return txt[:357].rsplit(" ", 1)[0] + "..."
    return txt


def trigger_event(
    state: GameState,
    data: GameData,
    dice: DiceRoller,
    event_id: str,
    context: str = "contact",
) -> Prompt | None:
    """Dispatch an event ID into combat, trade, jail, or interactive choice prompt."""
    if event_id == "none":
        state.add_log("No useful contact turned up.", category="contact")
        return None

    state.record_event_seen(event_id)
    meta = data.event_meta(event_id)
    title = data.event_title(event_id)
    excerpt = _event_excerpt(meta, f"Encounter {event_id} in {data.node_meta(state.current_node).name}.")

    # Deduct small event duration if specified (never below 0 hours left)
    if meta and context == "contact":
        hrs = int(meta.get("hours", 1))
        if meta.get("rest_of_day"):
            state.hours_left = 0
        elif hrs > 1:
            state.hours_left = max(0, state.hours_left - (hrs - 1))

    # --- Iconic Trade / Supply Events ---
    if event_id == "e025":
        offer = make_trade_offer(state, data, dice, event_id, title, forced_item="hc")
        state.active_trade = offer
        state.phase = "trade"
        state.add_log(f"Contacted {event_id} '{title}' — HC at {offer.buy_price:,} S.", category="trade", ref_id=event_id)
        return None

    if event_id == "e016":
        offer = make_trade_offer(state, data, dice, event_id, title, forced_item="brandy")
        state.active_trade = offer
        state.phase = "trade"
        state.add_log(f"Contacted {event_id} '{title}' — illegal Kroyxan Brandy.", category="trade", ref_id=event_id)
        return None

    if event_id == "e424":
        offer = make_trade_offer(state, data, dice, event_id, title, forced_item="stolen_art")
        state.active_trade = offer
        state.phase = "trade"
        state.add_log(f"Contacted {event_id} '{title}' — high-stakes syndicate trade.", category="trade", ref_id=event_id)
        return None

    if event_id in ("r328", "r329", "r330", "r331", "r332", "r333", "r335", "r336", "r337", "r338", "r339"):
        forced = "forged_papers" if event_id == "r332" and state.papers_type != "real" else None
        offer = make_trade_offer(state, data, dice, event_id, title, forced_item=forced)
        state.active_trade = offer
        state.phase = "trade"
        state.add_log(f"Trade contact {event_id} '{title}': {offer.item_name}.", category="trade", ref_id=event_id)
        return None

    # --- Iconic Jail Event ---
    if event_id == "e023":
        state.in_jail = True
        state.jail_days = 0
        state.times_jailed += 1
        seized = state.money_on_hand
        state.money_on_hand = 0
        if state.current_system not in state.wanted_systems:
            state.wanted_systems.append(state.current_system)
        state.phase = "jail"
        state.add_log(f"Arrested ({event_id})! Seized {seized:,} S and placed in jail.", category="jail", ref_id=event_id)
        return None

    # --- Iconic Authority / Inspection Events ---
    if event_id in ("e017", "e018", "e019", "e409", "e417") or (meta and meta.get("kind") == "inspection"):
        state.phase = "event"
        has_contraband = any(
            data.equipment_meta(k).get("illegal") and v > 0
            for k, v in state.ship.cargo.items()
        )
        bribe_cost = 150 if event_id in ("e019", "e409") else 220
        status_note = []
        if state.is_wanted_here:
            status_note.append("You are WANTED in this system!")
        if has_contraband:
            status_note.append("Unconcealed contraband detected in main hold!")
        if state.papers_type == "forged":
            status_note.append("You carry forged ID papers.")
        body = f"{excerpt}\n\n" + (" ".join(status_note) if status_note else "Routine security check.")
        return Prompt(
            kind="choice",
            title=f"{event_id}: {title}",
            body=body,
            rule_ref=event_id,
            event_id=event_id,
            options=[
                PromptOption(id=f"ev_comply:{event_id}", label="Submit to inspection", detail="Risk fines/arrest if wanted or carrying contraband"),
                PromptOption(id=f"ev_bribe:{event_id}:{bribe_cost}", label=f"Offer bribe ({bribe_cost:,} S)", detail="Test Cunning to slip past", enabled=state.money_on_hand >= bribe_cost),
                PromptOption(id=f"ev_fight:{event_id}", label="Draw weapon & fight!", detail="Starts combat; makes you wanted here"),
            ],
        )

    # --- Casino / Gambling Deal ---
    if event_id == "r334" or (meta and meta.get("kind") == "deal"):
        state.phase = "event"
        bet = min(max(100, state.money_on_hand // 4), 1000)
        return Prompt(
            kind="choice",
            title=f"{event_id}: {title}",
            body=excerpt,
            rule_ref=event_id,
            event_id=event_id,
            options=[
                PromptOption(id=f"ev_wager:{event_id}:{bet}", label=f"Take the wager ({bet:,} S)", detail="Roll 1d6: 4+ doubles stake (5+ if low cunning)", enabled=state.money_on_hand >= bet),
                PromptOption(id=f"ev_skip:{event_id}", label="Walk away", detail="Keep your Sees safe"),
            ],
        )

    # --- Hireling Events ---
    if meta and meta.get("kind") == "hire" and len(state.crew) < 5:
        state.phase = "event"
        hire_cost = 400
        return Prompt(
            kind="choice",
            title=f"{event_id}: {title}",
            body=excerpt,
            rule_ref=event_id,
            event_id=event_id,
            options=[
                PromptOption(id=f"ev_hire:{event_id}:{hire_cost}", label=f"Hire specialist ({hire_cost:,} S)", detail="Adds +1 crewman for combat/ship duties", enabled=state.money_on_hand >= hire_cost),
                PromptOption(id=f"ev_skip:{event_id}", label="Decline offer", detail="Save your Sees"),
            ],
        )

    # --- Generic Trade Events from Catalog ---
    if meta and meta.get("kind") == "trade":
        offer = make_trade_offer(state, data, dice, event_id, title)
        state.active_trade = offer
        state.phase = "trade"
        state.add_log(f"Trade offer {event_id} '{title}': {offer.item_name}.", category="trade", ref_id=event_id)
        return None

    # --- Combat Events from Catalog ---
    if meta and meta.get("kind") == "combat":
        ed = meta.get("enemy") or {}
        cnt = int(ed.get("count", 1))
        enemies = [
            EnemyUnit(
                name=str(ed.get("name", title)),
                marksmanship=int(ed.get("m", 4)),
                hand_to_hand=int(ed.get("h", 4)),
                max_endurance=int(ed.get("e", 6)),
                weapon_tech=int(ed.get("tech", 1)),
                reward=int(ed.get("reward", 80)),
            )
            for _ in range(max(1, min(3, cnt)))
        ]
        is_space = data.node_meta(state.current_node).level == "system"
        start_combat(
            state,
            source_event=event_id,
            title=f"{event_id}: {title}",
            enemies=enemies,
            is_space=is_space,
            can_surrender=True,
            surrender_jail=("police" in title.lower() or "patrol" in title.lower() or "guard" in title.lower()),
            reward_sees=120 if is_space else 60,
        )
        state.add_log(f"Combat triggered: {event_id} '{title}'!", category="combat", ref_id=event_id)
        return None

    # --- Story / Windfall / Hazard Fallback (covers all remaining 243 catalog entries) ---
    rec = dice.d6(f"Resolve {event_id} ({title})", rule_ref=event_id)
    if rec.total >= 5:
        gain = 150 + rec.total * 40
        state.money_on_hand += gain
        outcome_line = f"Opportunity pays off: gained {gain:,} S (roll {rec.total})."
    elif rec.total == 1:
        state.duke.wounds += 1
        outcome_line = f"Bad break! Duke takes 1 wound escaping a mishap (roll {rec.total})."
    else:
        outcome_line = f"You gather useful local intel and move on (roll {rec.total})."
    state.add_log(f"{event_id} '{title}': {outcome_line}", category="event", ref_id=event_id)
    state.phase = "event"
    return Prompt(
        kind="choice",
        title=f"{event_id}: {title}",
        body=f"{excerpt}\n\n{outcome_line}",
        rule_ref=event_id,
        event_id=event_id,
        options=[PromptOption(id="ev_continue", label="Continue", detail="Return to daily actions")],
    )


def resolve_event_choice(
    state: GameState,
    data: GameData,
    dice: DiceRoller,
    action_id: str,
) -> None:
    parts = action_id.split(":")
    verb = parts[0]
    event_id = parts[1] if len(parts) > 1 else "event"

    if verb in ("ev_continue", "ev_skip"):
        state.phase = "action"
        return

    if verb == "ev_comply":
        has_contraband = any(
            data.equipment_meta(k).get("illegal") and v > 0
            for k, v in state.ship.cargo.items()
        )
        if state.is_wanted_here:
            state.in_jail = True
            state.jail_days = 0
            state.times_jailed += 1
            state.money_on_hand = 0
            state.phase = "jail"
            state.add_log(f"Wanted warrant matched ({event_id})! Arrested and thrown in jail.", category="jail", ref_id=event_id)
            return
        if has_contraband:
            # r229d search roll
            srec = dice.d66_sum("Starship cargo search", rule_ref="r229d")
            code = str(data.tables["r229d_search"].get(str(srec.total), "NONE"))
            if "M" in code or "B" in code or "H" in code or code == "e058":
                seized_items = [k for k in list(state.ship.cargo) if data.equipment_meta(k).get("illegal")]
                for k in seized_items:
                    state.ship.cargo.pop(k, None)
                fine = min(state.money_on_hand, 400)
                state.money_on_hand -= fine
                if state.current_system not in state.wanted_systems:
                    state.wanted_systems.append(state.current_system)
                state.add_log(
                    f"Contraband seized ({', '.join(seized_items)})! Fined {fine:,} S and now WANTED (search {srec.total}).",
                    category="event",
                    ref_id=event_id,
                )
            else:
                state.add_log(f"Search missed your illicit goods (roll {srec.total})! Cleared to pass.", category="event", ref_id=event_id)
        elif state.papers_type == "forged":
            frec = dice.d6("Forged papers inspection vs Cunning", rule_ref="r229")
            if frec.total > state.cunning:
                fine = min(state.money_on_hand, 250)
                state.money_on_hand -= fine
                if state.current_system not in state.wanted_systems:
                    state.wanted_systems.append(state.current_system)
                state.add_log(f"Forged papers spotted! Fined {fine:,} S and flagged WANTED.", category="event", ref_id=event_id)
            else:
                state.add_log(f"Forged papers passed inspection (roll {frec.total} <= Cunning {state.cunning}).", category="event", ref_id=event_id)
        else:
            state.add_log(f"Inspection ({event_id}) cleared without incident.", category="event", ref_id=event_id)
        state.phase = "action"
        return

    if verb == "ev_bribe":
        cost = int(parts[2]) if len(parts) > 2 else 150
        if state.money_on_hand < cost:
            state.add_log("Not enough Sees for that bribe.", category="event", ref_id=event_id)
            state.phase = "action"
            return
        state.money_on_hand -= cost
        rec = dice.d6("Bribe attempt vs Cunning", rule_ref="r325")
        if rec.total <= max(3, state.cunning):
            state.add_log(f"Bribe of {cost:,} S accepted! Authorities look the other way (roll {rec.total}).", category="event", ref_id=event_id)
            state.phase = "action"
        else:
            if state.current_system not in state.wanted_systems:
                state.wanted_systems.append(state.current_system)
            state.add_log(f"Bribe backfired (roll {rec.total})! Security opens fire!", category="combat", ref_id=event_id)
            start_combat(
                state,
                source_event=event_id,
                title=f"Security Squad ({event_id})",
                enemies=[EnemyUnit(name="Security Officer", marksmanship=4, hand_to_hand=4, max_endurance=5, weapon_tech=2, reward=90)],
                can_surrender=True,
                surrender_jail=True,
                reward_sees=60,
            )
        return

    if verb == "ev_fight":
        if state.current_system not in state.wanted_systems:
            state.wanted_systems.append(state.current_system)
        start_combat(
            state,
            source_event=event_id,
            title=f"Authority Confrontation ({event_id})",
            enemies=[
                EnemyUnit(name="Enforcer", marksmanship=4, hand_to_hand=4, max_endurance=6, weapon_tech=2, reward=100),
                EnemyUnit(name="Deputy", marksmanship=3, hand_to_hand=3, max_endurance=4, weapon_tech=1, reward=50),
            ],
            can_surrender=True,
            surrender_jail=True,
            reward_sees=75,
        )
        state.add_log(f"You drew first on {event_id}! Now WANTED here.", category="combat", ref_id=event_id)
        return

    if verb == "ev_wager":
        bet = int(parts[2]) if len(parts) > 2 else 100
        if state.money_on_hand < bet:
            state.phase = "action"
            return
        need = 4 if state.cunning >= 3 else 5
        rec = dice.d6(f"Wager {bet:,} S (need {need}+)", rule_ref=event_id)
        if rec.total >= need:
            state.money_on_hand += bet
            state.add_log(f"Won the wager! Pocketed +{bet:,} S (roll {rec.total}).", category="trade", ref_id=event_id)
        else:
            state.money_on_hand -= bet
            state.add_log(f"Lost the wager: -{bet:,} S (roll {rec.total}).", category="trade", ref_id=event_id)
        state.phase = "action"
        return

    if verb == "ev_hire":
        cost = int(parts[2]) if len(parts) > 2 else 400
        if state.money_on_hand >= cost and len(state.crew) < 5:
            state.money_on_hand -= cost
            names = ("Vex", "Tala", "Korin", "Sable", "Juno", "Drax")
            roles = ("gunner", "engineer", "medic", "pilot", "muscle")
            name = names[len(state.crew) % len(names)]
            role = roles[len(state.crew) % len(roles)]
            state.crew.append(
                Character(
                    id=f"crew_{len(state.crew) + 1}",
                    name=name,
                    role=role,
                    marksmanship=4,
                    hand_to_hand=4,
                    max_endurance=6,
                    weapon="sidearm",
                    weapon_tech=1,
                    has_suit=True,
                    daily_wage=20,
                    is_duke=False,
                )
            )
            state.add_log(f"Hired {name} ({role.title()}) for {cost:,} S!", category="event", ref_id=event_id)
        state.phase = "action"
        return

    state.phase = "action"
