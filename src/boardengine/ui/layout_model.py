"""Layout model extraction, HUD formatting, and pack discovery for boardengine UI."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..pack import CompiledPack, load_pack, validate_pack
from ..state import LogEvent, ViewSnapshot, WorldState


@dataclass
class PackInfo:
    id: str
    title: str
    version: str
    path: Path
    description: str
    has_ui_layout: bool
    display_required: bool
    summary: str


def discover_packs(packs_root: Path | None = None, extra_paths: list[Path] | None = None) -> list[PackInfo]:
    """Discover valid game packs under root directories or archive paths (.bgpack / .zip)."""
    roots: list[Path] = []
    if packs_root and packs_root.is_dir():
        roots.append(packs_root)

    for r_cand in (
        Path.cwd() / "packs",
        Path.cwd(),
        Path(__file__).resolve().parents[3] / "packs",
        Path(__file__).resolve().parents[2] / "packs",
    ):
        if r_cand.is_dir() and r_cand not in roots:
            roots.append(r_cand)

    candidates: list[Path] = []
    for r in roots:
        if not r.is_dir():
            continue
        for child in r.iterdir():
            if child.is_dir() and (child / "manifest.json").is_file():
                candidates.append(child)
            elif child.is_file() and child.suffix in (".zip", ".bgpack"):
                candidates.append(child)

    if extra_paths:
        for p in extra_paths:
            if p.exists() and p not in candidates:
                candidates.append(p)

    found: list[PackInfo] = []
    seen_ids: set[str] = set()
    for path in candidates:
        try:
            report = validate_pack(path)
            if not report.ok and not report.warnings:
                continue
            # Read manifest directly
            if path.is_dir():
                m_path = path / "manifest.json"
                m_data = json.loads(m_path.read_text(encoding="utf-8"))
            else:
                import zipfile
                with zipfile.ZipFile(path, "r") as zf:
                    names = zf.namelist()
                    m_name = "manifest.json" if "manifest.json" in names else next((n for n in names if n.endswith("manifest.json")), "")
                    if not m_name:
                        continue
                    m_data = json.loads(zf.read(m_name).decode("utf-8"))

            gid = str(m_data.get("id", path.name))
            if gid in seen_ids:
                continue
            seen_ids.add(gid)
            lic = m_data.get("license", {}) if isinstance(m_data.get("license"), dict) else {}
            found.append(
                PackInfo(
                    id=gid,
                    title=str(m_data.get("title", gid)),
                    version=str(m_data.get("version", "1.0.0")),
                    path=path,
                    description=str(m_data.get("description", m_data.get("genre", "Board Game"))),
                    has_ui_layout=bool("ui_layout" in m_data.get("files", {})),
                    display_required=bool(lic.get("display_required", False)),
                    summary=str(lic.get("summary", lic.get("name", ""))),
                )
            )
        except Exception:
            continue
    return found


def format_hud_tracks(pack: CompiledPack, snapshot: ViewSnapshot) -> list[tuple[str, str]]:
    """Evaluate or format declarative HUD tracks defined in ui_layout."""
    tracks_cfg = pack.ui_layout.get("hud", {}).get("tracks", []) if isinstance(pack.ui_layout, dict) else []
    if not isinstance(tracks_cfg, list):
        return []

    from ..expr import EvalContext, eval_expr
    from ..topology import build_topology

    # Construct temporary eval context for expression HUD tracks
    ctx = EvalContext(
        state=WorldState(
            game_id=snapshot.game_id,
            pack_version=snapshot.game_id,
            ruleset_hash="",
            turn=snapshot.turn,
            phase=snapshot.phase,
            active_seat=snapshot.active_seat,
            globals=snapshot.globals,
            seats=snapshot.seats,
        ),
        topology=pack.topology,
        tables=pack.tables,
        locales=pack.locales,
        locals={},
    )

    results: list[tuple[str, str]] = []
    for item in tracks_cfg:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label", "Track"))
        expr = item.get("expr")
        if expr is not None:
            try:
                val = eval_expr(expr, ctx)
                results.append((label, str(val)))
            except Exception:
                results.append((label, "—"))
        elif "value" in item:
            results.append((label, str(item["value"])))
    return results


def extract_recent_outcomes(snapshot: ViewSnapshot, max_items: int = 6) -> list[LogEvent]:
    """Return recent non-dice log events for the 'WHAT JUST HAPPENED' outcome display."""
    events = [e for e in snapshot.recent_events if e.category != "dice"]
    if not events and snapshot.history:
        events = [e for e in snapshot.history[-10:] if e.category != "dice"]
    return events[-max_items:]
