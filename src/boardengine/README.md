# Board Engine (`src/boardengine/`)

A game-agnostic, strictly decoupled headless rules VM and data pack runner implementing **ADR-011**.

## Modules
- `bdgl.py`: Compiles `.bdgl` source files into canonical JSON IR.
- `vm.py`: Deterministic state machine executing opcodes with gas guards, call stack preservation, priority hooks, and spawn overriding.
- `expr.py`: Safe, side-effect-free AST expression evaluator with zero eval/exec.
- `topology.py`: Pluggable spatial topologies (`hex_flat_odd_q`, `graph_p2p`, `track_linear`, `none`).
- `pack.py`: Pack loader, pre-flight manifest check, static validator, and RFC-6902 overlay merger.
- `engine.py`: Public headless `GenericEngine` and `GenericSession` persistence facade supporting atomic saves, replays, and undo.
- `autoplay.py`: Automated AI player heuristic engine, strategy policies, and isolated `BotStats` persistence.
- `ui/`: Arcade 3.3 desktop launcher (`app.py`), host view (`host_view.py`), board adapters (`adapters.py`), and layout model (`layout_model.py`).
