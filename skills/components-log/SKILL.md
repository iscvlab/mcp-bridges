---
name: components-log
description: Manage and sync the Grasshopper C# Components Registry Log (/components-log, /looklog, /updatelog). Use when viewing components_log.md (/looklog) or parsing Grasshopper C# script components to update components_log.json and components_log.md (/updatelog). Do NOT use for live canvas wiring (/grasshopper) or Rhino modeling (/rhino).
---

# Components Log (`/components-log`)

## Purpose

Maintain a centralized components registry log (`components_log.md` and `components_log.json`) documenting Grasshopper C# script components (`RunScript`), parameter naming, types, access patterns (`Item`/`List`/`Tree`), and hover descriptions to prevent context loss and signature drift across [`/grasshopper`](../grasshopper/SKILL.md), `/xboost`, and `/xultra` workflows.

## Commands

### 1. View Log (`/looklog`)
Read and display `components_log.md` from the active workspace root.

### 2. Update Single Component (`/updatelog <filepath>`)
Parse the specified C# component file and update `components_log.json` and `components_log.md` in the workspace root (`<SKILL_DIR>` is the directory containing this `SKILL.md`):

```bash
python "<SKILL_DIR>/scripts/update_log.py" "<workspace_root>" "<filepath>"
```

### 3. Batch Update All Latest Components
Scan the workspace for the highest-versioned C# script components (`<Prefix>_<Name>_v<N>.cs` or `<Name>_v<N>.cs`) containing `RunScript` and rebuild the registry:

```bash
python "<SKILL_DIR>/scripts/batch_update.py" "<workspace_root>"
```

## Concurrency & Atomic Registry Rule (`/xultra`, `/swarm`, `run_workflow`)

Under parallel Wave 1 builds (e.g., [`/grasshopper`](../grasshopper/SKILL.md) offline `.cs` component sharding), Wave 1 workers author disjoint `.cs` files only—never call `update_log.py` concurrently across parallel workers. Assign **one designated single-writer owner** (never Coordinator inline in `/swarm`; serialized Wave 2 owner in `run_workflow`) to run `batch_update.py` once after landing; `update_log.py` commits `components_log.json` and `components_log.md` via atomic temp-file replacement (`os.replace`) so OneDrive-synced roots never see partial writes.

If a command fails, report the stderr diagnostic and ask the user for guidance.
