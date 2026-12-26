"""Economy, banking, loan payments, medical care, caches, and repairs for Star Smuggler."""

from __future__ import annotations

from .data_loader import GameData
from .dice import DiceRoller
from .sector import used_cargo_cu, used_secret_cu
from .state import CacheRecord, GameState, TradeOffer


def _nearest_wealth_key(wealth: int, table: dict[str, list[float]]) -> str:
    keys = sorted(int(k) for k in table)
    best = min(keys, key=lambda k: abs(k - wealth))
    return str(best)


def roll_price_multiplier(state: GameState, data: GameData, dice: DiceRoller) -> float:
    """r241 Base Price Multiplier using current system wealth code and 1d6."""
    wealth = data.system_meta(state.current_system).wealth
    tbl = data.tables["r241_price_mult"]
    key = _nearest_wealth_key(wealth, tbl)
    rec = dice.d6(f"Price multiplier (wealth {wealth})", rule_ref="r241")
    mult = float(tbl[key][max(0, min(5, rec.total - 1))])
    return mult


def buy_item_cost(data: GameData, item_id: str, mult: float) -> int:
    meta = data.equipment_meta(item_id)
    base = int(meta.get("base_price", 100))
    if item_id == "hc":
        # e025: hypercharges stay close to 500 S base (small wealth variance)
        return max(350, int(round(base * (0.8 + 0.1 * min(mult, 4.0)) / 10) * 10))
    return max(20, int(round(base * mult / 10) * 10))


def sell_item_price(data: GameData, item_id: str, mult: float, sys_wealth: int) -> int:
    meta = data.equipment_meta(item_id)
    base = int(meta.get("base_price", 100))
    # Higher wealth systems pay premium for luxury/illegal cargo
    wealth_bonus = 1.0 + (sys_wealth / 180.0)
    illegal_bonus = 1.35 if meta.get("illegal") else 1.0
    return max(25, int(round(base * (0.75 + 0.35 * min(mult, 4.0)) * wealth_bonus * illegal_bonus / 10) * 10))


def make_trade_offer(
    state: GameState,
    data: GameData,
    dice: DiceRoller,
    source_event: str,
    title: str,
    forced_item: str | None = None,
) -> TradeOffer:
    node = data.node_meta(state.current_node)
    pool = data.tables.get("trade_goods_by_area", {}).get(node.terrain, ["ore", "spices", "electronics", "hc"])
    item_id = forced_item if forced_item else str(dice.choice(pool))
    meta = data.equipment_meta(item_id)
    mult = roll_price_multiplier(state, data, dice)
    wealth = data.system_meta(state.current_system).wealth
    buy_p = buy_item_cost(data, item_id, mult)
    # Give occasional bargain buys or lucrative seller markets
    market_roll = dice.d6(f"Market spread for {meta['name']}", rule_ref="r229a").total
    sell_p = sell_item_price(data, item_id, mult, wealth)
    # Separate merchant modes: either a seller's market (good sell price) or a bargain buy,
    # never allowing buy-low + sell-high arbitrage to the exact same dealer.
    if market_roll <= 2:
        buy_p = max(20, int(round(buy_p * 0.72 / 10) * 10))
        sell_p = max(10, int(round(min(sell_p, buy_p * 0.85) / 10) * 10))
    elif market_roll >= 5:
        sell_p = int(round(sell_p * 1.32 / 10) * 10)
        buy_p = max(buy_p, int(round(sell_p * 1.15 / 10) * 10))
    else:
        sell_p = max(10, int(round(min(sell_p, buy_p * 0.9) / 10) * 10))

    max_qty = 6 if item_id == "hc" else (4 if meta.get("category") in ("supply", "cargo") else 2)
    return TradeOffer(
        source_event=source_event,
        title=title,
        item_id=item_id,
        item_name=str(meta["name"]),
        buy_price=buy_p,
        sell_price=sell_p,
        max_buy_qty=max_qty,
        illegal=bool(meta.get("illegal", False)),
        price_multiplier=mult,
    )


def can_store_item(state: GameState, data: GameData, item_id: str, qty: int, secret: bool = False) -> bool:
    if item_id == "hc":
        return state.ship.hypercharges + qty <= state.ship.max_hypercharges
    if item_id == "forged_papers":
        return True
    cu_needed = int(data.equipment_meta(item_id).get("cu", 1)) * qty
    if secret:
        return used_secret_cu(state, data) + cu_needed <= state.ship.max_secret_cu
    return used_cargo_cu(state, data) + cu_needed <= state.ship.max_cargo_cu


def execute_buy(state: GameState, data: GameData, offer: TradeOffer, qty: int = 1, secret: bool = False) -> tuple[bool, str]:
    if qty <= 0:
        return False, "Quantity must be positive."
    cost = offer.buy_price * qty
    if state.money_on_hand < cost:
        return False, f"Need {cost:,} S on hand (have {state.money_on_hand:,} S)."
    if offer.item_id == "forged_papers":
        state.money_on_hand -= cost
        state.papers_type = "forged"
        state.total_trades += 1
        return True, f"Acquired forged ID papers for {cost:,} S."
    if not can_store_item(state, data, offer.item_id, qty, secret=secret):
        # Auto-try main hold if secret was full
        if secret and can_store_item(state, data, offer.item_id, qty, secret=False):
            secret = False
        else:
            return False, "Insufficient cargo/hypercharge capacity."
    state.money_on_hand -= cost
    state.ship.add_item(offer.item_id, qty, secret=secret)
    state.total_trades += 1
    bay = " (concealed bay)" if secret else ""
    return True, f"Bought {qty}x {offer.item_name}{bay} for {cost:,} S."


def execute_sell(state: GameState, offer: TradeOffer, qty: int = 1) -> tuple[bool, str]:
    if qty <= 0:
        return False, "Quantity must be positive."
    if offer.item_id == "hc":
        have = state.ship.hypercharges
    else:
        have = state.ship.total_cargo_items(offer.item_id)
    if have < qty:
        return False, f"You only carry {have}x {offer.item_name}."
    state.ship.remove_item(offer.item_id, qty)
    earned = offer.sell_price * qty
    state.money_on_hand += earned
    state.total_trades += 1
    return True, f"Sold {qty}x {offer.item_name} for {earned:,} S."


def deposit_bank(state: GameState, data: GameData, amount: int) -> tuple[bool, str]:
    node = data.node_meta(state.current_node)
    if not node.banking:
        return False, "No banking terminal at this location."
    if state.is_wanted_here:
        return False, "Your accounts in this system are frozen while wanted!"
    amt = min(max(0, amount), state.money_on_hand)
    if amt <= 0:
        return False, "No Sees available to deposit."
    state.money_on_hand -= amt
    state.bank_accounts[state.current_system] = state.current_bank_balance + amt
    return True, f"Deposited {amt:,} S into {data.system_meta(state.current_system).name} Bank."


def withdraw_bank(state: GameState, data: GameData, dice: DiceRoller, amount: int) -> tuple[bool, str]:
    node = data.node_meta(state.current_node)
    if not node.banking:
        return False, "No banking terminal at this location."
    if state.is_wanted_here:
        return False, "Bank accounts are frozen while wanted in this system!"
    bal = state.current_bank_balance
    amt = min(max(0, amount), bal)
    if amt <= 0:
        return False, "No funds in this system's bank account."
    if state.papers_type == "none":
        return False, "Bank requires ID papers to withdraw funds."
    if state.papers_type == "forged":
        rec = dice.d6("Forged ID bank check vs Cunning", rule_ref="r232a")
        if rec.total > state.cunning:
            if state.current_system not in state.wanted_systems:
                state.wanted_systems.append(state.current_system)
            return False, f"Forged papers flagged! Roll {rec.total} > Cunning {state.cunning}. Now WANTED in {data.system_meta(state.current_system).name}!"
    state.bank_accounts[state.current_system] = bal - amt
    state.money_on_hand += amt
    return True, f"Withdrew {amt:,} S from {data.system_meta(state.current_system).name} Bank."


def pay_loan_principal(state: GameState, amount: int) -> tuple[bool, str]:
    amt = min(max(0, amount), state.money_on_hand, state.loan_principal)
    if amt <= 0:
        return False, "Need cash on hand to pay loan principal."
    state.money_on_hand -= amt
    state.loan_principal -= amt
    state.total_principal_paid += amt
    if state.loan_principal == 0:
        state.loan_in_default = False
        state.loan_default_days_left = 0
        return True, f"Paid final {amt:,} S! Your Antelope-class starship is FREE AND CLEAR!"
    return True, f"Paid {amt:,} S toward loan principal. Remaining debt: {state.loan_principal:,} S."


def process_weekly_loan(state: GameState, data: GameData) -> tuple[bool, str]:
    """r203e: Pay weekly interest at end of every 10-day week; miss triggers 30-day default."""
    if state.loan_principal <= 0:
        return True, "No loan remaining."
    due = state.loan_interest_due
    # Try cash on hand first, then any non-wanted bank account
    if state.money_on_hand >= due:
        state.money_on_hand -= due
        state.total_interest_paid += due
        return True, f"Week {state.week} loan interest paid: {due:,} S (Principal: {state.loan_principal:,} S)."
    for sid, bal in list(state.bank_accounts.items()):
        if sid not in state.wanted_systems and bal >= due:
            state.bank_accounts[sid] = bal - due
            state.total_interest_paid += due
            return True, f"Week {state.week} loan interest ({due:,} S) debited from {data.system_meta(sid).name} Bank."

    if not state.loan_in_default:
        state.loan_in_default = True
        state.loan_default_days_left = state.config.default_grace_days
        return False, f"Missed {due:,} S loan interest! DEFAULT triggered: {state.loan_default_days_left} days to pay full principal."
    return False, f"Loan remains in default ({state.loan_default_days_left} days left before repossession)."


def medical_heal_cost_per_hit(node_terrain: str) -> int:
    """r231c: City=15 S/hit, Colony=25 S/hit."""
    if node_terrain == "City":
        return 15
    if node_terrain == "Colony":
        return 25
    return 35


def heal_duke_medical(state: GameState, data: GameData) -> tuple[bool, str]:
    node = data.node_meta(state.current_node)
    if not node.medical:
        return False, "No medical center at this location."
    if state.duke.wounds <= 0:
        return False, "Duke is already at full endurance."
    tech = data.system_meta(state.current_system).tech
    max_hits = 3 if tech <= 20 else state.duke.wounds
    cost_each = medical_heal_cost_per_hit(node.terrain)
    healed = 0
    spent = 0
    while healed < max_hits and state.duke.wounds > 0 and state.money_on_hand >= cost_each:
        state.duke.wounds -= 1
        state.money_on_hand -= cost_each
        healed += 1
        spent += cost_each
    if healed == 0:
        return False, f"Need at least {cost_each} S per wound healed."
    return True, f"Medical center healed {healed} wound(s) for {spent:,} S (END {state.duke.current_endurance}/{state.duke.max_endurance})."


def repair_ship(state: GameState, amount_ru: int = 1) -> tuple[bool, str]:
    """r219: Spend RUs during RRR to fix broken systems or hull hits."""
    if state.ship.hull_hits == 0 and not state.ship.broken_systems:
        return False, "Antelope is already in good repair."
    have_ru = state.ship.total_cargo_items("ru")
    if have_ru <= 0:
        return False, "No Repair Units (RU) aboard."
    used = 0
    msgs: list[str] = []
    while used < amount_ru and state.ship.total_cargo_items("ru") > 0:
        if state.ship.broken_systems:
            sys_name = state.ship.broken_systems.pop(0)
            state.ship.remove_item("ru", 1)
            used += 1
            msgs.append(f"repaired {sys_name}")
        elif state.ship.hull_hits > 0:
            state.ship.hull_hits -= 1
            state.ship.remove_item("ru", 1)
            used += 1
            msgs.append("patched 1 hull hit")
        else:
            break
    return True, f"Used {used} RU: {', '.join(msgs)}."


def place_cache(state: GameState, data: GameData, cash: int) -> tuple[bool, str]:
    amt = min(max(0, cash), state.money_on_hand)
    if amt <= 0:
        return False, "Need cash on hand to stash in a cache."
    node = data.node_meta(state.current_node)
    state.money_on_hand -= amt
    state.caches.append(
        CacheRecord(
            node_id=node.id,
            sys_id=state.current_system,
            terrain=node.terrain,
            day_placed=state.day,
            cash=amt,
        )
    )
    return True, f"Cached {amt:,} S at {node.name} (r242 base factor {data.tables['r242_cache_base'].get(node.terrain, 3)})."


def recover_caches_here(state: GameState, data: GameData, dice: DiceRoller) -> list[str]:
    """r242: roll 1d6 > (base_factor + time_mod) to recover each cache at current node."""
    msgs: list[str] = []
    remaining: list[CacheRecord] = []
    for c in state.caches:
        if c.node_id != state.current_node:
            remaining.append(c)
            continue
        base = int(data.tables["r242_cache_base"].get(c.terrain, 3))
        age = state.day - c.day_placed
        tmod = 0 if age < 10 else (1 if age < 40 else (2 if age < 365 else 3))
        factor = base + tmod
        rec = dice.d6(f"Recover cache ({c.cash} S) vs factor {factor}", rule_ref="r242")
        if rec.total > factor:
            state.money_on_hand += c.cash
            msgs.append(f"Recovered cache of {c.cash:,} S (roll {rec.total} > {factor})!")
        else:
            msgs.append(f"Cache of {c.cash:,} S was lost/looted (roll {rec.total} <= {factor}).")
    state.caches = remaining
    return msgs
