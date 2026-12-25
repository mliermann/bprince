"""Game-agnostic automated player, heuristic policy, and BotStats persistence."""

from __future__ import annotations

import json
import os
import random
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .engine import GenericEngine
from .pack import CompiledPack, load_pack
from .state import ViewSnapshot

STRATEGY_HEURISTIC = "heuristic"
STRATEGY_RANDOM = "random_baseline"


def default_save_dir() -> Path:
    """Return persistent user data directory for boardengine saves and bot stats."""
    override = os.environ.get("BOARDENGINE_DATA_DIR")
    if override:
        return Path(override)
    try:
        from platformdirs import user_data_dir

        return Path(user_data_dir("boardengine", "boardengine")) / "saves"
    except ImportError:
        return Path.home() / ".local" / "share" / "boardengine" / "saves"


@dataclass
class AutoplayConfig:
    strategy: str = STRATEGY_HEURISTIC
    step_delay_sec: float = 0.35
    max_steps_per_game: int = 600


@dataclass
class BotStats:
    """Persistent aggregate metrics for automated play, isolated per (game_id, ruleset_hash, strategy)."""

    game_id: str
    ruleset_hash: str
    strategy: str = STRATEGY_HEURISTIC
    games_played: int = 0
    wins: int = 0
    losses: int = 0
    draws: int = 0
    unfinished: int = 0
    total_turns: int = 0
    best_turns_win: int | None = None
    victories_by_reason: dict[str, int] = field(default_factory=dict)
    defeats_by_reason: dict[str, int] = field(default_factory=dict)
    recent_runs: list[dict[str, Any]] = field(default_factory=list)
    last_updated: str | None = None

    @property
    def win_rate(self) -> float:
        return (100.0 * self.wins / self.games_played) if self.games_played > 0 else 0.0

    @property
    def avg_turns(self) -> float:
        return (self.total_turns / self.games_played) if self.games_played > 0 else 0.0

    def record_run(
        self,
        *,
        seed: int,
        status: str,
        turns: int,
        reason: str = "",
        steps: int = 0,
    ) -> None:
        self.games_played += 1
        self.total_turns += max(0, int(turns))
        if status == "victory":
            self.wins += 1
            if self.best_turns_win is None or turns < self.best_turns_win:
                self.best_turns_win = int(turns)
            key = reason or "victory"
            self.victories_by_reason[key] = self.victories_by_reason.get(key, 0) + 1
        elif status == "defeat":
            self.losses += 1
            key = reason or "defeat"
            self.defeats_by_reason[key] = self.defeats_by_reason.get(key, 0) + 1
        elif status == "draw":
            self.draws += 1
        else:
            self.unfinished += 1

        self.recent_runs.append(
            {
                "seed": int(seed),
                "status": status,
                "turns": int(turns),
                "steps": int(steps),
                "reason": reason,
            }
        )
        if len(self.recent_runs) > 25:
            self.recent_runs = self.recent_runs[-25:]
        self.last_updated = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict[str, Any]:
        return {
            "game_id": self.game_id,
            "ruleset_hash": self.ruleset_hash,
            "strategy": self.strategy,
            "games_played": self.games_played,
            "wins": self.wins,
            "losses": self.losses,
            "draws": self.draws,
            "unfinished": self.unfinished,
            "total_turns": self.total_turns,
            "best_turns_win": self.best_turns_win,
            "win_rate": round(self.win_rate, 2),
            "avg_turns": round(self.avg_turns, 2),
            "victories_by_reason": dict(self.victories_by_reason),
            "defeats_by_reason": dict(self.defeats_by_reason),
            "recent_runs": list(self.recent_runs),
            "last_updated": self.last_updated,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> BotStats:
        return cls(
            game_id=str(raw["game_id"]),
            ruleset_hash=str(raw["ruleset_hash"]),
            strategy=str(raw.get("strategy", STRATEGY_HEURISTIC)),
            games_played=int(raw.get("games_played", 0)),
            wins=int(raw.get("wins", 0)),
            losses=int(raw.get("losses", 0)),
            draws=int(raw.get("draws", 0)),
            unfinished=int(raw.get("unfinished", 0)),
            total_turns=int(raw.get("total_turns", 0)),
            best_turns_win=raw.get("best_turns_win"),
            victories_by_reason={str(k): int(v) for k, v in raw.get("victories_by_reason", {}).items()},
            defeats_by_reason={str(k): int(v) for k, v in raw.get("defeats_by_reason", {}).items()},
            recent_runs=list(raw.get("recent_runs", [])),
            last_updated=raw.get("last_updated"),
        )


def bot_stats_path(
    game_id: str,
    ruleset_hash: str,
    *,
    strategy: str = STRATEGY_HEURISTIC,
    save_dir: Path | None = None,
) -> Path:
    base = save_dir if save_dir is not None else default_save_dir()
    safe_gid = "".join(c if (c.isalnum() or c in "-_") else "_" for c in game_id)
    safe_strat = "".join(c if (c.isalnum() or c in "-_") else "_" for c in strategy)
    return base / "bot_stats" / f"{safe_gid}_{ruleset_hash[:12]}_{safe_strat}.json"


def load_bot_stats(
    game_id: str,
    ruleset_hash: str,
    *,
    strategy: str = STRATEGY_HEURISTIC,
    save_dir: Path | None = None,
) -> BotStats:
    path = bot_stats_path(game_id, ruleset_hash, strategy=strategy, save_dir=save_dir)
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return BotStats.from_dict(raw)
        except Exception:
            pass
    return BotStats(game_id=game_id, ruleset_hash=ruleset_hash, strategy=strategy)


def save_bot_stats(stats: BotStats, *, save_dir: Path | None = None) -> Path:
    path = bot_stats_path(stats.game_id, stats.ruleset_hash, strategy=stats.strategy, save_dir=save_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(stats.to_dict(), fh, indent=2)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    return path


def _actor_location_id(pack: CompiledPack, snapshot: ViewSnapshot) -> str | None:
    board_cfg = pack.ui_layout.get("board", {}) if isinstance(pack.ui_layout, dict) else {}
    actor_global = (
        (board_cfg.get("actor_global") if isinstance(board_cfg, dict) else None)
        or pack.ui_layout.get("actor_global")
    )
    if isinstance(actor_global, str) and actor_global in snapshot.globals:
        aid = str(snapshot.globals[actor_global])
        ent = snapshot.visible_entities.get(aid)
        if isinstance(ent, dict) and ent.get("location_id"):
            return str(ent["location_id"])
    # Fallback: first visible entity that has a location_id
    for ent in snapshot.visible_entities.values():
        if isinstance(ent, dict) and ent.get("location_id"):
            return str(ent["location_id"])
    return None


def _numeric_stat(val: Any) -> float:
    if isinstance(val, bool):
        return 1.0 if val else 0.0
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, dict) and "$decimal" in val:
        try:
            return float(val["$decimal"])
        except ValueError:
            return 0.0
    return 0.0


def choose_next_command(
    pack: CompiledPack,
    snapshot: ViewSnapshot,
    *,
    strategy: str = STRATEGY_HEURISTIC,
    rng: random.Random | None = None,
) -> dict[str, Any] | None:
    """Choose the next valid engine command using purely data-driven pack UI/autoplay metadata."""
    prompt = snapshot.prompt
    if prompt is None or prompt.kind == "end_game":
        return None
    prng = rng or random.Random(snapshot.turn * 1009 + 17)
    cfg = pack.ui_layout.get("autoplay", {}) if isinstance(pack.ui_layout, dict) else {}
    if not isinstance(cfg, dict):
        cfg = {}

    if prompt.kind == "choice":
        enabled = [o for o in prompt.options if o.enabled]
        if not enabled:
            return None
        if strategy == STRATEGY_RANDOM:
            return {"type": "choice", "choice_id": prng.choice(enabled).id}

        prefer = [str(x) for x in cfg.get("prefer_choices", [])]
        avoid = set(str(x) for x in cfg.get("avoid_choices", []))
        stop_choice = cfg.get("stop_choice")

        def _score_choice(idx_opt: tuple[int, Any]) -> tuple[float, int]:
            idx, opt = idx_opt
            oid = opt.id
            score = 0.0
            if oid in avoid or any(oid.startswith(a + ":") for a in avoid):
                score -= 500.0
            if stop_choice and oid == str(stop_choice):
                score -= 5.0
            for p_idx, pat in enumerate(prefer):
                bonus = (len(prefer) - p_idx) * 12.0 + 30.0
                if oid == pat:
                    score += bonus
                    break
                if oid.startswith(pat + ":") or oid.startswith(pat + "_"):
                    score += bonus * 0.55
                    break
                if pat in oid:
                    score += bonus * 0.25
                    break
            return (score, -idx)

        best_idx, best_opt = max(enumerate(enabled), key=_score_choice)
        _ = best_idx
        return {"type": "choice", "choice_id": best_opt.id}

    if prompt.kind == "node_select":
        allowed = list(prompt.allowed_nodes)
        if not allowed:
            return None
        if strategy == STRATEGY_RANDOM:
            return {"type": "node_select", "node_id": prng.choice(allowed)}

        goal_tags = {str(t) for t in cfg.get("goal_tags", [])}
        avoid_tags = {str(t) for t in cfg.get("avoid_tags", [])}
        cur_loc = _actor_location_id(pack, snapshot)

        goal_nodes: set[str] = set()
        goal_global = cfg.get("goal_global")
        if isinstance(goal_global, str) and goal_global in snapshot.globals:
            gval = str(snapshot.globals[goal_global])
            if pack.topology.has_node(gval):
                goal_nodes.add(gval)

        avoid_nodes: set[str] = set()
        for nid, nd in pack.topology.nodes.items():
            if (avoid_tags & nd.tags) or (nd.terrain in avoid_tags):
                avoid_nodes.add(nid)
            elif (goal_tags & nd.tags) or (nd.terrain in goal_tags):
                goal_nodes.add(nid)

        def _score_node(idx_nid: tuple[int, str]) -> tuple[float, int]:
            idx, nid = idx_nid
            nd = pack.topology.get_node(nid)
            score = 0.0
            if nid in avoid_nodes:
                score -= 120.0
            if nid in goal_nodes:
                score += 60.0
            if nd is not None:
                score += 8.0 * len(goal_tags & nd.tags)
                if cur_loc and nid == cur_loc and nid not in goal_nodes:
                    score -= 12.0
            if goal_nodes:
                d = min((pack.topology.distance(nid, g) for g in goal_nodes if g not in avoid_nodes), default=0)
                if d < 9000:
                    score -= 3.5 * d
            return (score, -idx)

        _best_i, best_nid = max(enumerate(allowed), key=_score_node)
        return {"type": "node_select", "node_id": best_nid}

    if prompt.kind == "entity_select":
        cands = list(prompt.candidates)
        if not cands:
            return None
        if strategy == STRATEGY_RANDOM:
            return {"type": "entity_select", "entity_id": prng.choice(cands)}

        prefer_tags = {str(t) for t in cfg.get("prefer_entity_tags", [])}
        avoid_tags = {str(t) for t in cfg.get("avoid_entity_tags", [])}

        def _score_ent(idx_cid: tuple[int, str]) -> tuple[float, int]:
            idx, cid = idx_cid
            ent = snapshot.visible_entities.get(cid)
            if not isinstance(ent, dict):
                return (0.0, -idx)
            tags = {str(t) for t in ent.get("tags", [])}
            stats = ent.get("stats", {}) if isinstance(ent.get("stats"), dict) else {}
            score = 15.0 * len(tags & prefer_tags) - 50.0 * len(tags & avoid_tags)
            for sk, sv in stats.items():
                if "wound" in sk or "poison" in sk or "damage" in sk:
                    score -= _numeric_stat(sv) * 2.0
                else:
                    score += _numeric_stat(sv) * 0.5
            return (score, -idx)

        _bi, best_cid = max(enumerate(cands), key=_score_ent)
        return {"type": "entity_select", "entity_id": best_cid}

    if prompt.kind == "amount":
        if strategy == STRATEGY_RANDOM:
            return {"type": "amount", "amount": prng.randint(prompt.min_amount, prompt.max_amount)}
        policy = str(cfg.get("amount_policy", "max"))
        val = prompt.min_amount if policy == "min" else prompt.max_amount
        return {"type": "amount", "amount": val}

    return None


def run_game(
    pack: CompiledPack,
    *,
    seed: int = 1,
    strategy: str = STRATEGY_HEURISTIC,
    max_steps: int = 600,
) -> dict[str, Any]:
    """Execute one headless automated game on a compiled pack and return run summary."""
    engine = GenericEngine(pack)
    res = engine.new_game(seed=seed)
    rng = random.Random(seed * 7919 + 31)
    steps = 0
    while not res.finished and res.prompt is not None and steps < max_steps:
        cmd = choose_next_command(pack, res.snapshot, strategy=strategy, rng=rng)
        if cmd is None:
            break
        res = engine.apply(res.state, cmd)
        steps += 1

    outcome = res.state.outcome
    return {
        "seed": seed,
        "status": outcome.status if outcome else "unfinished",
        "reason": outcome.reason if outcome else "step_limit",
        "turns": res.state.turn,
        "steps": steps,
    }


def run_benchmark(
    pack_path: str | Path,
    *,
    num_games: int = 50,
    start_seed: int = 1,
    strategy: str = STRATEGY_HEURISTIC,
    max_steps: int = 600,
    overlays: list[str] | None = None,
    save_stats: bool = False,
    save_dir: Path | None = None,
) -> BotStats:
    """Run N deterministic games against a pack and optionally persist BotStats."""
    pack = load_pack(pack_path, overlays=overlays)
    stats = (
        load_bot_stats(pack.game_id, pack.ruleset_hash, strategy=strategy, save_dir=save_dir)
        if save_stats
        else BotStats(game_id=pack.game_id, ruleset_hash=pack.ruleset_hash, strategy=strategy)
    )
    for offset in range(max(0, num_games)):
        summary = run_game(pack, seed=start_seed + offset, strategy=strategy, max_steps=max_steps)
        stats.record_run(
            seed=summary["seed"],
            status=summary["status"],
            turns=summary["turns"],
            reason=summary["reason"],
            steps=summary["steps"],
        )
    if save_stats:
        save_bot_stats(stats, save_dir=save_dir)
    return stats
