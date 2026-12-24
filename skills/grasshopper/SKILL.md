---
name: grasshopper
description: Parametric definition authoring, component wiring, data tree surgery, and solver automation via Rhino MCP g1_* tools and Python/C# (/grasshopper, /gh). Use when creating, debugging, wiring, or solving Grasshopper definitions, or managing data trees (Graft/Flatten/Simplify). Do NOT use for Rhino NURBS (/rhino), VisualARQ/Lands BIM (/visualarq, /lands-design), or GIS (/qgis).
---

# Grasshopper Parametric Definition & Data Tree Protocol (`/grasshopper`, `/gh`)

Use this skill when the user invokes `/grasshopper` or `/gh`, or asks to create, wire, inspect, debug, or optimize Grasshopper (`.gh` / `.ghx`) parametric definitions via the **`rhino` MCP server (`Rhino-MCP-Platform` `v0.3.0`)**.

---

## 0. Pre-Flight MCP & Canvas Inspection

Before placing components or mutating wires on an active Grasshopper canvas, always inspect the live state:
1. **Launch / Connect Grasshopper (`g1_start`)**: Ensure the Grasshopper plugin and canvas are active inside the target Rhino instance (`slot`).
2. **Context & Canvas Graph Audit (`get_context` + `g1_get_canvas_graph`)**:
   - Call `get_context` (optional `slot`) for a unified snapshot of Rhino document/layers/objects alongside open GH1/GH2 canvas summaries.
   - Call `g1_get_canvas_graph` (`include_data`: `true` default, `sample_size`: `3` default, optional `slot`) to inspect all existing component GUIDs, nicknames, wire connections, data tree samples, and runtime errors/warnings.
3. **Component Discovery (`g1_search_components` → `g1_describe_component`)**:
   - Never guess a component's internal name or parameter nickname. Search first with `g1_search_components(query=...)`, then call `g1_describe_component(name=...)` to verify exact input/output parameter names, types, and `Access` modes (`item`, `list`, `tree`).

---

## 1. Rhino MCP `g1_*` Tool Catalog & Exact `v0.3.0` Parameter Schemas

All `g1_*` tools accept an optional `slot` string when targeting a named multi-instance Rhino session (see `list_slots` / `spawn_slot` in `/rhino`).

| Tool | Purpose & Exact `v0.3.0` Schema Notes |
|:---|:---|
| `g1_start` | Open Grasshopper inside the active Rhino session and initialize the canvas bridge (`slot` optional). |
| `g1_get_canvas_graph` | Return canvas components, wires, runtime diagnostics, and live output data (`include_data` default `true`, `sample_size` default `3`, `slot` optional). |
| `g1_search_components` | Search installed Grasshopper and plugin components (`query` required; optional `category`, `subcategory`, `includeDeprecated` default `false`, `limit` default `20`, `slot`). |
| `g1_describe_component` | Inspect a component's exact input/output parameter names, types, and access modes (`name` required; optional `includeDeprecated` default `false`, `slot`). |
| `g1_place_component` | Place a component on the canvas (`selector` required — Component Guid or Name; optional `includeDeprecated` default `false`, `x` default `100`, `y` default `100`, `solve` default `true`, `slot`). Pass `solve=false` during multi-step wiring. |
| `g1_place_slider` | Place a numeric slider (`min`, `value`, `max` required; optional `type`: `"float"` \| `"int"` \| `"even"` \| `"odd"`, `name`, `x`, `y`, `solve` default `true`, `slot`). |
| `g1_connect` | Wire one output to one input (`src_id`, `src`, `dst_id`, `dst` required; optional `replace` default `true`, `solve` default `true`, `slot`). **Crucial**: Set `replace=false` when connecting multiple wires into a multi-input parameter (e.g., `Merge`, `Addition`, `Entwine`), and `solve=false` until wiring is complete. |
| `g1_connect_many` | Batch-wire multiple connections in a single call (`wires` required — array of `{SrcId, Src, DstId, Dst}`; optional top-level `replace` default `true`, `solve` default `true`, `slot`). |
| `g1_apply_graph` | Declaratively build a subgraph of sliders, components, and wires in one transaction (`sliders`, `components`, `wires` array of `{SrcKey, Src, DstKey, Dst}` required; optional `replace` default `true` — removes prior wires on targeted destination inputs before wiring when `true`, or appends alongside existing wires when `false`; `includeDeprecated` default `false`, `solve` default `true`, `slot`). |
| `g1_solve_graph` | Recompute the Grasshopper canvas and return structured solve results (`zoom_views`: `true` \| `false` \| `null` default `null`, `slot` optional). |
| `g1_delete_component` | Delete a specific component from the canvas (`selector` required — Component instance Guid; optional `solve` default `false`, `slot`). |
| `g1_clear_canvas` | Remove all components from the active Grasshopper document (`confirm` required — must pass `confirm=true` as a safety guard; optional `solve` default `true`, `slot`). |

---

## 2. Solver Lock & Batch Wiring Discipline (`solve=false` → `g1_solve_graph`)

Because `g1_place_component`, `g1_place_slider`, `g1_connect`, `g1_connect_many`, and `g1_apply_graph` default to **`solve=true`** in `v0.3.0`, calling incremental placement/wiring tools one-by-one with default arguments triggers a full Grasshopper solver recomputation on every single wire—causing UI freezes on heavy spatial or mesh definitions.

### Mandatory Batch Wiring Pattern
1. **Prefer `g1_apply_graph`** when constructing a new node cluster so all `sliders`, `components`, and `wires` (`{SrcKey, Src, DstKey, Dst}`) are placed and solved in a single pass. Set `replace=false` when wiring into destination inputs that already hold upstream wires you want to keep!
2. **When using incremental calls (`g1_place_component`, `g1_place_slider`, `g1_connect`, `g1_connect_many`)**:
   - Explicitly pass **`solve=false`** on every intermediate placement and connection call.
   - Explicitly pass **`replace=false`** whenever appending an additional wire to an input that already holds a wire.
   - Call **`g1_solve_graph`** **once** at the end of the wiring sequence and inspect its returned runtime messages.

```json
// Example: Incremental wiring with solver deferred and multi-input preserved
// 1. Place component with exact v0.3.0 schema (selector, x, y, solve=false)
{"selector": "Offset Curve", "x": 300, "y": 150, "solve": false}

// 2. Place slider with exact v0.3.0 schema (min, value, max, type, solve=false)
{"min": 0.0, "value": 5.0, "max": 20.0, "type": "float", "name": "OffsetDist", "x": 100, "y": 150, "solve": false}

// 3. Connect wire using exact v0.3.0 schema (src_id, src, dst_id, dst, replace, solve)
{"src_id": "<slider-guid>", "src": "Output", "dst_id": "<offset-guid>", "dst": "Distance", "replace": true, "solve": false}

// 4. Trigger a single solver pass once all wires are in place
{"zoom_views": false} // g1_solve_graph
```

---

## 3. Data Tree Surgery Protocol (Graft, Flatten, Simplify, Path Mapper)

90% of Grasshopper bugs come from **Data Tree path mismatches** causing unintended Cartesian cross-products (`100 × 100 = 10,000` geometries instead of `100` paired operations).

1. **Inspect Before Wiring**: Check whether upstream outputs emit `Item` (`{0}`), `List` (`{0}[i]`), or `Tree` (`{0;b}[i]`) structures via `g1_get_canvas_graph(include_data=true, sample_size=3)`.
2. **Match Branch Depth & Count (`Simplify`)**:
   - When two inputs represent 1-to-1 paired branches (e.g., 50 building footprints in `{0;0}`..`{0;49}` and 50 height values in `{0;0;0}`..`{0;0;49}`), **Simplify** both inputs or use `Trim Tree` so branch paths align (`{0}`..`{49}`) before they enter a component.
3. **Controlled `Graft` vs. `Flatten`**:
   - **Graft** when each item in a list requires its own isolated sub-operation (e.g., lofting curve pairs per floor).
   - **Flatten** only when aggregating into a global collection (e.g., `Bounding Box (Union)`, `Mesh Join`, or final spatial index). Never blindly Flatten mid-pipeline if branch metadata maps back to feature attributes.
4. **Heavy Iterations in C# / Python (`GH_Structure` / `DataTree<T>`)**:
   - When a data tree operation requires complex conditional filtering, spatial R-Tree indexing, or graph traversal, encapsulate it inside a single compiled **C# Script component** (`DataTree<T>` / `IGH_DataTree`, tracked via `/components-log`) or **GHPython script** rather than chaining 30+ native list-management nodes.

---

## 4. Canvas Layout, Grouping & Programmatic Alignment Standards

*Context Guard*: Apply when authoring new `.gh` definitions or refactoring canvas layout; skip re-theming when preserving an existing third-party file's layout.

1. **Group Boxes, Contrast & Naming**:
   - Always use `GH_GroupBorder.Box` (never `Blob`/`Rectangles`, which split detached inputs into duplicate labels).
   - Use uniform high-luminance phase fills at **`Alpha = 100`** (forcing crisp dark auto-contrast titles) and concise lowercase titles (`≤ 24` chars preferred, `≤ 30` max; zero `ALL CAPS` or numeric prefixes), splitting tall monolith groups into stacked pure-phase cards (`75–100 px` vertical gaps) so zoomed-out auto-scaled group titles never wrap mid-word over nodes.
2. **Default High-Luminance Phase Palette** *(override if the workspace defines its own style protocol)*:
   - **Inputs/Assets** `(100, 255, 255, 74)` `#FFFF4A` • **Solvers/Sim** `(100, 110, 235, 255)` `#6EEBFF` • **Optimization** `(100, 195, 160, 255)` `#C3A0FF` • **Visualization/HUD** `(100, 120, 240, 170)` `#78F0AA` • **Export/Bridge** `(100, 255, 185, 125)` `#FFB97D`.
3. **Strict DAG Monotonicity, Pin-Derived Y, Shared Cross-Group Spines, 2-Spine Corridors & Real `GH_Painter` Anti-Back-Swing**:
   - **Strict DAG Column Monotonicity (`Src.Bounds.Right < Dst.Bounds.Left`, `BackwardWires = 0`, `IntraColumnEdges = 0`)**: Flow strictly **Left → Right** by dependency tier (`≥ 120 px` inter-column corridors; never stack a downstream phase beneath an upstream phase). Even within the same workflow phase (e.g., `VIS`), place any shared upstream generator/parameter hub (`VIS-0`, such as shared style, offset, or detail builders) in its own upstream column strictly to the **left** of stacked peer sink cards so zero backward-left `←` wires or intra-column edges exist.
   - **Canvas-Wide Horizontal (`Y`) Alignment (`MaxHorizPinDy = 0.000 px`)**: Never hardcode `Y` for downstream nodes or relays. Derive every primary downstream component (`Merge`, solvers, cross-tier bridges, `Move`/`Material → Custom Preview`, `Pt → Pln → Tag`) and every pass-through `GH_Relay` from exact source `OutputGrip.Y` (`OutputGrip.Y == InputGrip.Y`, `dy = 0.000 px` across ALL horizontal segments: controls, reports, corridor exits/entries, and cross-column bus rails). Snap top cards across peer columns to a shared horizontal top baseline (`Group.Bounds.Top`), keep uniform intra-column vertical card gaps (`75–100 px`), lift internal pass-through relays above `Report` panels (`0` downward bottom skirts), and wire upper pins straight out when already clear above panels (`0` unnecessary in-group drop relays, `0` orphan relays).
   - **Shared Cross-Group Sub-Column Spine Grid (`MaxCrossSpineDx = 0.000 px`) & Single Vertical Outer Stack**: Stacked cards in the same vertical tier column MUST inherit **one** shared set of right-edge sub-column spine X-constants (`S1_R .. SN_R`) across all groups in that column — never just the outermost right edge (`RDiff = 0.000 px`), and never artificially widen one card off the column's shared internal spines. Stack `≤ 24 px` 1-line widgets (sliders, toggles, 1-row value lists, unnamed `NickName == ""` panels) in **one** right-aligned vertical spine; isolate taller multi-line widgets (named single-line `GH_Panel`s clamping to `≥ 20 + TitleH + 3`, `~38 px` @ 96 DPI, and `GH_GeometryPipeline`s `~80 px`) in **one** single right-aligned outer vertical column (`+12..16 px` clear vertical gaps, **never** staggered/zigzagged across two columns).
   - **Strict 2-Spine Corridors, Border Clearance, Compact Relays, Deduplicated Skyway & Positive Canvas Bounds (`MinCanvasX/Y ≥ 120 px`)**: Organize every inter-column corridor into **2 clean right-aligned spines** (`Exit Spine` + `Unified Entry Spine`, `MaxCorridorSpineDR = 0.000 px`, `0` staggered multi-column entry stacks). Keep **`Relay.Bounds.Left ≥ UpstreamGroup.Bounds.Right + 30 px`** (`0` border penetrations or `< 12 px` kisses), standardize relay `NickName`s to `≤ 4` narrow/medium chars (`W ∈ [40..48 px]`, `dW ≤ 8 px`) so edges stay uniform, and consolidate fan-ins into one collector on the unified Entry Spine at target pin `Y` (set **`Hidden = true`** only on `Param_Geometry` / `IGH_PreviewObject`; `Param_String`/scalars lack `.Hidden`; `0` duplicate 3D previews, `0` diagonal slider/relay impalements). Deduplicate skip-tier Skyway rails by unique `srcOut.InstanceGuid` (interval-packed inside positive `Y ≥ 140 px`, setting uniform `GroupTopY = skyBottomY + 80 px` or applying a uniform post-layout shift) so **every object, group box, and flattened wire point sits strictly inside `MinCanvasX ≥ 120 px` and `MinCanvasY ≥ 120 px`** (never exceeding Grasshopper's `X = 0, Y = 0` canvas border).
   - **Real `GH_Painter.ConnectionPath` Anti-Back-Swing Gate (`dx ≥ 0.26·|dy|`, `Flatten(0.10f)`)**: Never audit wires solely with a clamped horizontal-tangent Bezier approximation. Native `Grasshopper.GUI.Canvas.GH_Painter.ConnectionPath(p0, p3, right, left)` scales tangent handles proportionally to `|dy|`, swinging backward by `≈ 0.214·|dy| − 0.85·dx` (`0 px` when `dx ≥ 0.26·|dy|`, i.e., `|dy|/dx < 4.0`). Size corridor transition spans `dx` (or stage clean intermediate hops) and audit EVERY wire's real flattened `GH_Painter.ConnectionPath` using **`gp.Flatten(null, 0.10f)`** (avoiding `~3.5 px` GDI+ `0.35f` fixed-point overshoot at `X > 7,000`) against ALL `GH_Panel`s, unrelated `GH_Group` boxes + caption bands, `Component`s, unrelated `GH_Relay`s, and non-panel `Widget`s (`Pipeline`/`Slider`/`Collector`): **`WireOverPanel = 0`, `WireCrossAnyGroup = 0`, `WireCrossGroupCaption = 0`, `WireCrossComponent = 0`, `WireCrossUnrelatedRelay = 0`, `WireOverWidget = 0`** (`0` group/relay/true-widget overlaps; snug report panels).
4. **Programmatic C# & Runtime Hygiene (`run_csharp` / Custom Components)**:
   - Guard `if (obj.Attributes == null) obj.CreateAttributes();` before reading/mutating `Pivot`/`Bounds` or calling `ExpireLayout()` → `PerformLayout()` prior to `canvas.Refresh()`.
   - **`GH_Relay.AddSource()` Width Expansion Trap**: When `rl.NickName == ""`, wiring an upstream `GH_Relay` via `rl.AddSource(src)` inherits its `DisplayName` and widens `rl`, breaking `Bounds.Right` alignment — ALWAYS call `AddSource()` + `ExpireLayout()`/`PerformLayout()` **before** aligning `Bounds.Right`.
   - **Post-Solve / `Flatten` / `GH_StreamFilter` Width Drift Trap**: Setting `DataMapping = Flatten` or running `doc.NewSolution(true)` expands `GH_StreamFilter`, `Move`, and `Custom Preview` widths (`+6..14 px`) — ALWAYS run a **Post-Solve Final Right-Edge Spine Re-Snap Pass** (`ShiftObjectBy(obj, targetR - Bounds.Right, 0f)` → refresh group bounds) **after** `doc.NewSolution(true)` and **before** `GH_DocumentIO.SaveQuiet(path)`.
   - Guard optional item-access `double` inputs with `HasInputData` (`Sources.Count > 0 || VolatileDataCount > 0`), since GH passes `0.0` for unwired doubles.
   - After `GH_DocumentIO.SaveQuiet(path)`, sync `doc.FilePath = path` and `doc.IsModified = false` so subsequent saves do not target a stale path.
   - Before `ListItems.Clear()` on dynamic `GH_ValueList` rebuilds, snapshot `SelectedItems` and restore the active selection by expression/name so user picks never reset to index `0`.
   - Keep large projected/geospatial coordinates in FP64 `Point3d` (or local-origin-shifted `Point3f`) to avoid `0.125 m` single-precision jitter.
   - Render custom `DisplayConduit` HUDs in `DrawForeground` (never `DrawViewportWires`), key conduits by component `InstanceGuid`, and detach/dispose in `RemovedFromDocument` / `Dispose()`.
   - **Rhino 8+ C# & Widget API Traps**: When compiling `CSharpComponent` offline or scripting `GH_Panel`, `GH_ValueList`, `GH_GeometryPipeline`, `GH_Archive`, or 2D grips/paths directly, read [`references/rhino8_api_pitfalls.md`](references/rhino8_api_pitfalls.md) (`/checked+`, `Context.dll`, `RunScript > 80` chars, `UiScale`, `GH_ExpressionParser`, `SublayerFiltering`, `Math.Floor`, `Flatten(0.10f)`, `Console.Out` reset, raw `DeflateStream`, `.tba`/Tibidabo).

---

## 5. Composable `/xboost`, `/components-log` & Anti-"Multiple-Mouses" Canvas Gate (`/xultra`, `/swarm`, `run_workflow`)

Because the Grasshopper canvas and `GH_Document` solver run on **Rhino's single UI thread**, concurrent `g1_*` calls from parallel workers against the same Rhino slot will interleave wires, trigger mid-wire solver race conditions, or overwrite existing input wires when `replace=true`.

| Chained Skill | Synergy & Execution Handoff |
|:---|:---|
| **`/grasshopper` + `/xboost`** | **Falsifiable Data-Tree & Solver Loop**: Formulate a hypothesis on branch counts/paths (`{A;B}(N)`) before wiring, execute via `solve=false` → `g1_solve_graph`, and verify zero `Warning`/`Error` runtime messages on the canvas. |
| **`/grasshopper` + `/components-log`** | **C# Node Registry Sync**: Whenever authoring or updating custom `.cs` Grasshopper script components, run `/updatelog` (`/components-log`) to keep `components_log.json` and `components_log.md` synchronized. |
| **`/grasshopper` + `/xultra` / `/swarm` / `run_workflow`** | **Anti-"Multiple-Mouses" Canvas Serialization Gate**: Never allow `N > 1` parallel workers to call `g1_place_*`, `g1_connect*`, `g1_apply_graph`, or `g1_solve_graph` on the same Rhino `slot` simultaneously. Use one of two safe patterns:<br>1. **Offline C# / JSON Subgraph Sharding + Single Canvas Owner (Default)**: Parallel offline workers (`run_workflow` or `/swarm` `workspace:"share"`) generate self-contained `.cs` script components or declarative `g1_apply_graph` JSON payloads (`sliders`, `components`, `wires`) in isolated workspace files (`Pointer-Not-Payload`); **one designated single-writer canvas owner** (never Coordinator inline in `/swarm`) validates and applies them sequentially via `g1_apply_graph(replace=false, solve=false)` → single `g1_solve_graph`.<br>2. **Isolated Multi-Slot Tournament (`spawn_slot`)**: For `K`-vector parametric exploration, spawn dedicated Rhino instances (`slot_A`, `slot_B`) so each worker binds exclusively to its own `slot`. |

---

## 6. Verification Checklist

Before concluding any `/grasshopper` task:
- [ ] All component placements and wires use verified `v0.3.0` parameter names (`selector`, `src_id`, `src`, `dst_id`, `dst`, `wires`, `min`, `value`, `max`).
- [ ] Multi-step wiring used `g1_apply_graph` or `solve=false` followed by a single `g1_solve_graph` pass.
- [ ] `g1_get_canvas_graph` confirms **0 `Error`** and **0 unintended `Warning`** runtime messages across all wired components.
- [ ] For new `.gh` definitions or layout refactors: `GH_GroupBorder.Box` (`Alpha = 100`, lowercase titles `≤ 24` chars preferred / `≤ 30` max, anti-monolith stacked cards), strict positive canvas bounds (`MinCanvasX/Y ≥ 120 px` incl. deduplicated Skyway rails & flattened wires), strict DAG monotonicity (`BackwardWires = 0`, `IntraColumnEdges = 0`, upstream `VIS-0` hub left of stacked sinks), canvas-wide horizontal `Y` (`MaxHorizPinDy = 0.000 px`, shared top baseline, `75–100 px` card gaps, `0` bottom overhangs/orphans), shared cross-group `Bounds.Right` spines (`MaxCrossSpineDx = 0.000 px`, single vertical pipeline column with `0` zigzag), strict 2-spine corridors (`MaxCorridorSpineDR = 0.000 px`, `Relay.Left ≥ Group.Right + 30 px`, `≤ 4` narrow/medium-char relays `W ∈ [40..48 px]`, `Hidden = true` on `Param_Geometry` collectors only), real `GH_Painter.ConnectionPath` (`Flatten(0.10f)`, `dx ≥ 0.26·|dy|`, `WireOverPanel/AnyGroup/Caption/Component/Relay/Widget = 0`), `if (obj.Attributes == null) obj.CreateAttributes();`, `GH_Relay.AddSource()` before right-alignment, and post-solve spine re-snap before `SaveQuiet(path)` (`ExpireLayout()` → `PerformLayout()`).
- [ ] If custom C# components (`.cs`) were added or modified, `/components-log` is flagged or executed.
- [ ] Rhino 8+ C#/widget/pipeline API code follows [`references/rhino8_api_pitfalls.md`](references/rhino8_api_pitfalls.md) when applicable.
