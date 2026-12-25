"""Game pack loader (.bgpack / .zip / local directory), manifest pre-flight check, and static validator."""

from __future__ import annotations

import hashlib
import json
import posixpath
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .bdgl import compile_bdgl
from .overlays import apply_overlays
from .topology import BaseTopology, build_topology
from .types import ManifestError, ValidationError, sha256_json

_REQUIRED_MANIFEST_KEYS = ("id", "title", "version", "engine_version", "entry_phase", "files")


@dataclass
class ValidationReport:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checked_files: int = 0
    ruleset_hash: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "checked_files": self.checked_files,
            "ruleset_hash": self.ruleset_hash,
        }


@dataclass
class CompiledPack:
    """Validated, overlay-merged, compiled game pack ready for GenericEngine."""

    manifest: dict[str, Any]
    ruleset_hash: str
    active_overlays: list[str]
    topology: BaseTopology
    archetypes: dict[str, dict[str, Any]]
    zones: list[dict[str, Any]]
    globals_init: dict[str, Any]
    tables: dict[str, dict[str, Any]]
    procs: dict[str, dict[str, Any]]
    phases: dict[str, dict[str, Any]]
    hooks: list[dict[str, Any]]
    locales: dict[str, str]
    overlays: dict[str, dict[str, Any]]
    ui_layout: dict[str, Any]
    license_text: str | None
    golden_scenarios: list[dict[str, Any]]

    @property
    def game_id(self) -> str:
        return str(self.manifest["id"])

    @property
    def version(self) -> str:
        return str(self.manifest["version"])


class _PackReader:
    """Uniform read-only accessor over a local directory or .zip/.bgpack archive with path-traversal guards."""

    def __init__(self, path: Path) -> None:
        self.root = path
        self._is_zip = path.is_file()
        self._zip: zipfile.ZipFile | None = None
        self._prefix = ""
        if self._is_zip:
            if not zipfile.is_zipfile(path):
                raise ManifestError(f"Pack file is neither a directory nor a valid zip archive: {path}")
            self._zip = zipfile.ZipFile(path, "r")
            self._validate_zip_paths()
            names = [n for n in self._zip.namelist() if not n.endswith("/")]
            # Allow a single wrapping top-level folder inside the zip
            if "manifest.json" not in names:
                tops = {n.split("/", 1)[0] for n in names if "/" in n}
                if len(tops) == 1:
                    cand = next(iter(tops)) + "/"
                    if cand + "manifest.json" in names:
                        self._prefix = cand
        elif not path.is_dir():
            raise ManifestError(f"Pack path does not exist: {path}")

    def _validate_zip_paths(self) -> None:
        assert self._zip is not None
        for info in self._zip.infolist():
            name = info.filename
            if name.startswith("/") or "\\" in name or ".." in posixpath.normpath(name).split("/"):
                raise ManifestError(f"Unsafe path in zip archive (path traversal blocked): {name!r}")

    def _safe_rel(self, rel_path: str) -> str:
        if rel_path.startswith("/") or "\\" in rel_path:
            raise ManifestError(f"Unsafe relative path in pack manifest: {rel_path!r}")
        norm = posixpath.normpath(rel_path)
        if norm in (".", "..") or norm.startswith("../"):
            raise ManifestError(f"Path traversal blocked in pack manifest: {rel_path!r}")
        return norm

    def exists(self, rel_path: str) -> bool:
        norm = self._safe_rel(rel_path)
        if self._is_zip:
            assert self._zip is not None
            return (self._prefix + norm) in self._zip.namelist()
        target = (self.root / norm).resolve()
        try:
            target.relative_to(self.root.resolve())
        except ValueError as exc:
            raise ManifestError(f"Path escapes pack directory: {rel_path!r}") from exc
        return target.is_file()

    def read_bytes(self, rel_path: str) -> bytes:
        norm = self._safe_rel(rel_path)
        if not self.exists(norm):
            raise ManifestError(f"Required pack file missing: {norm!r}")
        if self._is_zip:
            assert self._zip is not None
            return self._zip.read(self._prefix + norm)
        return (self.root / norm).read_bytes()

    def read_text(self, rel_path: str) -> str:
        return self.read_bytes(rel_path).decode("utf-8")

    def read_json(self, rel_path: str) -> Any:
        try:
            return json.loads(self.read_text(rel_path))
        except json.JSONDecodeError as exc:
            raise ValidationError(f"Invalid JSON in {rel_path!r}: {exc}") from exc

    def close(self) -> None:
        if self._zip is not None:
            self._zip.close()
            self._zip = None

    def __enter__(self) -> _PackReader:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def _preflight_manifest(reader: _PackReader) -> tuple[dict[str, Any], int]:
    """Verify manifest.json completeness, declared files existence, optional SHA-256 digests, and license."""
    if not reader.exists("manifest.json"):
        raise ManifestError("Missing required 'manifest.json' at pack root")
    manifest = reader.read_json("manifest.json")
    if not isinstance(manifest, dict):
        raise ManifestError("'manifest.json' must be a JSON object")

    for key in _REQUIRED_MANIFEST_KEYS:
        if key not in manifest:
            raise ManifestError(f"manifest.json missing required key: {key!r}")

    files = manifest["files"]
    if not isinstance(files, dict):
        raise ManifestError("manifest.json 'files' section must be an object")

    checked = 0
    def _check_file(rel: str) -> None:
        nonlocal checked
        if not reader.exists(rel):
            raise ManifestError(f"Pre-flight check failed: missing declared file {rel!r}")
        checked += 1

    # Required / optional single-file or list entries inside manifest["files"]
    for section, val in files.items():
        if isinstance(val, str):
            _check_file(val)
        elif isinstance(val, list):
            for item in val:
                if not isinstance(item, str):
                    raise ManifestError(f"manifest.json files.{section} entries must be relative path strings")
                _check_file(item)
        else:
            raise ManifestError(f"manifest.json files.{section} must be a path string or list of path strings")

    # Optional checksums verification: {"rel/path": "sha256hex"}
    checksums = manifest.get("checksums", {})
    if isinstance(checksums, dict):
        for rel, expected in checksums.items():
            actual = hashlib.sha256(reader.read_bytes(rel)).hexdigest()
            if actual != str(expected).lower():
                raise ManifestError(f"Checksum mismatch for {rel!r}: expected {expected}, got {actual}")

    # License completeness check
    lic = manifest.get("license", {})
    if isinstance(lic, dict) and lic.get("display_required") and lic.get("file"):
        _check_file(str(lic["file"]))

    return manifest, checked


def _collect_refs_in_ops(
    ops: list[dict[str, Any]],
    proc_refs: set[str],
    locale_refs: set[str],
    archetype_refs: set[str],
    table_refs: set[str],
) -> None:
    def _scan_expr(expr: Any) -> None:
        if isinstance(expr, dict):
            if expr.get("fn") in ("lookup", "lookup2d") and expr.get("args"):
                first = expr["args"][0]
                if isinstance(first, str):
                    table_refs.add(first)
            if expr.get("fn") == "t" and expr.get("args"):
                first = expr["args"][0]
                if isinstance(first, str):
                    locale_refs.add(first)
            for v in expr.values():
                _scan_expr(v)
        elif isinstance(expr, list):
            for v in expr:
                _scan_expr(v)

    for stmt in ops:
        for op, body in stmt.items():
            if not isinstance(body, dict):
                continue
            if op == "call":
                if isinstance(body.get("proc"), str):
                    proc_refs.add(body["proc"])
                _scan_expr(body.get("args", {}))
            elif op == "schedule":
                if isinstance(body.get("proc"), str):
                    proc_refs.add(body["proc"])
                _scan_expr(body.get("args", {}))
            elif op == "spawn":
                if isinstance(body.get("archetype"), str):
                    archetype_refs.add(body["archetype"])
                _scan_expr(body)
            elif op == "log":
                if isinstance(body.get("key"), str):
                    locale_refs.add(body["key"])
                _scan_expr(body.get("params"))
            elif op == "end_game":
                if isinstance(body.get("reason_key"), str):
                    locale_refs.add(body["reason_key"])
            elif op in ("prompt_choice", "prompt_select_node", "prompt_select_entity", "prompt_amount"):
                for k in ("title_key", "text_key"):
                    if isinstance(body.get(k), str):
                        locale_refs.add(body[k])
                for opt in body.get("options", []):
                    if isinstance(opt.get("label_key"), str):
                        locale_refs.add(opt["label_key"])
                    if isinstance(opt.get("tooltip_key"), str):
                        locale_refs.add(opt["tooltip_key"])
                    _scan_expr(opt.get("when"))
                    _scan_expr(opt.get("params"))
                _scan_expr(body.get("params"))
                _scan_expr(body.get("meta"))
                _scan_expr(body.get("options_expr"))
                _scan_expr(body.get("allowed_nodes"))
                _scan_expr(body.get("candidates"))
                _scan_expr(body.get("min"))
                _scan_expr(body.get("max"))
            elif op == "run_scheduled":
                _scan_expr(body.get("when"))
            elif op == "set_key":
                _scan_expr(body.get("key"))
                _scan_expr(body.get("value"))
            elif op == "if":
                _scan_expr(body.get("cond"))
                _collect_refs_in_ops(body.get("then", []), proc_refs, locale_refs, archetype_refs, table_refs)
                _collect_refs_in_ops(body.get("else", []), proc_refs, locale_refs, archetype_refs, table_refs)
            elif op == "match":
                _scan_expr(body.get("expr"))
                for branch in body.get("cases", {}).values():
                    _collect_refs_in_ops(branch, proc_refs, locale_refs, archetype_refs, table_refs)
            elif op in ("for_each", "while"):
                _scan_expr(body.get("in") if op == "for_each" else body.get("cond"))
                _collect_refs_in_ops(body.get("do", []), proc_refs, locale_refs, archetype_refs, table_refs)
            else:
                _scan_expr(body)


def _resolve_pack_path(path: str | Path) -> Path:
    p = Path(path)
    if p.exists():
        return p
    alt1 = Path("packs") / path
    if alt1.exists():
        return alt1
    alt2 = Path(__file__).resolve().parents[2] / path
    if alt2.exists():
        return alt2
    return p


def load_pack(path: str | Path, overlays: list[str] | None = None) -> CompiledPack:
    """Load, pre-flight check, compile (.bdgl -> JSON IR), patch overlays, and validate a pack."""
    p = _resolve_pack_path(path)
    with _PackReader(p) as reader:
        manifest, _checked = _preflight_manifest(reader)
        files = manifest["files"]

        board_spec: dict[str, Any] | None = None
        if "board" in files:
            board_spec = reader.read_json(files["board"])

        archetypes: dict[str, dict[str, Any]] = {}
        zones: list[dict[str, Any]] = []
        globals_init: dict[str, Any] = dict(manifest.get("globals", {}))
        ent_files = files.get("entities", [])
        if isinstance(ent_files, str):
            ent_files = [ent_files]
        for ef in ent_files:
            raw = reader.read_json(ef)
            if isinstance(raw, dict):
                if "archetypes" in raw:
                    for aid, spec in raw["archetypes"].items():
                        archetypes[str(aid)] = spec
                if "zones" in raw:
                    zones.extend(raw["zones"])
                if "globals" in raw:
                    globals_init.update(raw["globals"])

        tables: dict[str, dict[str, Any]] = {}
        tbl_files = files.get("tables", [])
        if isinstance(tbl_files, str):
            tbl_files = [tbl_files]
        for tf in tbl_files:
            raw = reader.read_json(tf)
            if isinstance(raw, dict):
                if "tables" in raw and isinstance(raw["tables"], dict):
                    for tid, tspec in raw["tables"].items():
                        tables[str(tid)] = {**tspec, "id": str(tspec.get("id", tid))}
                elif "id" in raw:
                    tables[str(raw["id"])] = raw
                else:
                    for tid, tspec in raw.items():
                        tables[str(tid)] = {**tspec, "id": str(tspec.get("id", tid))}

        procs: dict[str, dict[str, Any]] = {}
        phases: dict[str, dict[str, Any]] = {}
        hooks: list[dict[str, Any]] = []
        rule_files = files.get("rules", [])
        if isinstance(rule_files, str):
            rule_files = [rule_files]
        for rf in rule_files:
            if rf.endswith(".bdgl"):
                compiled = compile_bdgl(reader.read_text(rf), source=rf)
            else:
                compiled = reader.read_json(rf)
            procs.update(compiled.get("procs", {}))
            phases.update(compiled.get("phases", {}))
            hooks.extend(compiled.get("hooks", []))

        locales: dict[str, str] = {}
        loc_files = files.get("locales", [])
        if isinstance(loc_files, str):
            loc_files = [loc_files]
        for lf in loc_files:
            raw = reader.read_json(lf)
            if isinstance(raw, dict):
                for k, v in raw.items():
                    locales[str(k)] = str(v)

        overlay_defs: dict[str, dict[str, Any]] = {}
        ov_files = files.get("overlays", [])
        if isinstance(ov_files, str):
            ov_files = [ov_files]
        for of in ov_files:
            raw = reader.read_json(of)
            if isinstance(raw, dict) and "id" in raw:
                overlay_defs[str(raw["id"])] = raw

        ui_layout: dict[str, Any] = reader.read_json(files["ui_layout"]) if "ui_layout" in files else {}
        license_text: str | None = None
        lic_meta = manifest.get("license", {})
        if isinstance(lic_meta, dict) and lic_meta.get("file"):
            license_text = reader.read_text(str(lic_meta["file"]))

        golden_scenarios: list[dict[str, Any]] = []
        if "tests" in files:
            test_files = files["tests"] if isinstance(files["tests"], list) else [files["tests"]]
            for tf in test_files:
                raw = reader.read_json(tf)
                if isinstance(raw, list):
                    golden_scenarios.extend(raw)
                elif isinstance(raw, dict) and "scenarios" in raw:
                    golden_scenarios.extend(raw["scenarios"])

    # Merge overlays via RFC 6902 before final compilation/hash
    selected = list(overlays) if overlays is not None else list(manifest.get("default_overlays", []))
    merged_doc = {
        "manifest": manifest,
        "board": board_spec or {"kind": "none"},
        "archetypes": archetypes,
        "zones": zones,
        "globals": globals_init,
        "tables": tables,
        "procs": procs,
        "phases": phases,
        "hooks": hooks,
        "locales": locales,
        "ui_layout": ui_layout,
    }
    if selected:
        merged_doc = apply_overlays(merged_doc, overlay_defs, selected)

    # Allow archetype-declared hooks to register on the global hook list when spawned (kept in archetype spec)
    topology = build_topology(merged_doc["board"])
    ruleset_hash = sha256_json(merged_doc)

    pack = CompiledPack(
        manifest=merged_doc["manifest"],
        ruleset_hash=ruleset_hash,
        active_overlays=selected,
        topology=topology,
        archetypes=merged_doc["archetypes"],
        zones=merged_doc["zones"],
        globals_init=merged_doc["globals"],
        tables=merged_doc["tables"],
        procs=merged_doc["procs"],
        phases=merged_doc["phases"],
        hooks=merged_doc["hooks"],
        locales=merged_doc["locales"],
        overlays=overlay_defs,
        ui_layout=merged_doc.get("ui_layout", {}),
        license_text=license_text,
        golden_scenarios=golden_scenarios,
    )
    report = validate_compiled_pack(pack)
    if not report.ok:
        raise ValidationError("Pack validation failed:\n- " + "\n- ".join(report.errors))
    return pack


def validate_compiled_pack(pack: CompiledPack) -> ValidationReport:
    """Run static referential-integrity, entry-phase, and overlay dry-run checks."""
    errors: list[str] = []
    warnings: list[str] = []

    entry = str(pack.manifest.get("entry_phase", ""))
    if entry not in pack.phases:
        errors.append(f"entry_phase {entry!r} not found in compiled phases")

    proc_refs: set[str] = set()
    locale_refs: set[str] = set()
    archetype_refs: set[str] = set()
    table_refs: set[str] = set()

    for phase in pack.phases.values():
        _collect_refs_in_ops(phase.get("do", []), proc_refs, locale_refs, archetype_refs, table_refs)
    for proc in pack.procs.values():
        _collect_refs_in_ops(proc.get("do", []), proc_refs, locale_refs, archetype_refs, table_refs)
    for hook in pack.hooks:
        _collect_refs_in_ops(hook.get("do", []), proc_refs, locale_refs, archetype_refs, table_refs)
    for arch in pack.archetypes.values():
        for h in arch.get("hooks", []):
            _collect_refs_in_ops(h.get("do", []), proc_refs, locale_refs, archetype_refs, table_refs)

    for pr in sorted(proc_refs):
        if pr not in pack.procs:
            errors.append(f"Missing procedure reference: {pr!r}")
    for ar in sorted(archetype_refs):
        if ar not in pack.archetypes:
            errors.append(f"Missing archetype reference: {ar!r}")
    for tr in sorted(table_refs):
        if tr not in pack.tables:
            errors.append(f"Missing table reference: {tr!r}")
    for lr in sorted(locale_refs):
        if lr not in pack.locales:
            warnings.append(f"Missing locale key: {lr!r}")

    return ValidationReport(
        ok=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        ruleset_hash=pack.ruleset_hash,
    )


def validate_pack(path: str | Path, overlays: list[str] | None = None) -> ValidationReport:
    """Validate a pack directory or .zip/.bgpack archive without throwing on validation errors."""
    p = _resolve_pack_path(path)
    try:
        with _PackReader(p) as reader:
            _manifest, checked = _preflight_manifest(reader)
        pack = load_pack(p, overlays=overlays)
        report = validate_compiled_pack(pack)
        report.checked_files = checked
        # Also dry-run every declared non-conflicting single overlay
        for oid in pack.overlays:
            if oid not in pack.active_overlays:
                try:
                    load_pack(p, overlays=[oid])
                except Exception as exc:
                    report.errors.append(f"Overlay {oid!r} dry-run failed: {exc}")
                    report.ok = False
        return report
    except Exception as exc:
        return ValidationReport(ok=False, errors=[str(exc)])
