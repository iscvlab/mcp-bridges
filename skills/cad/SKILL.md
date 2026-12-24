---
name: cad
description: "AutoCAD (.dwg/.dxf) inspection, headless accoreconsole cleaning, lossless arc/hatch geometry, XRef sheet assembly, and live COM automation via AutoCAD MCP (/cad, /autocad). Use when inspecting, cleaning, scripting, or automating AutoCAD files. Do NOT use for 3D Rhino modeling (/rhino), Grasshopper (/grasshopper), or GIS (/qgis)."
---

# AutoCAD DWG / DXF & Core Console Automation Skill (`/cad`, `/autocad`)

Use this skill whenever the user invokes `/cad` or `/autocad`, or asks to inspect, clean, audit, reconstruct, assemble XRef comparison boards, export high-precision `.dxf`/`.dwg` files, or automate live **Autodesk AutoCAD** sessions via the **AutoCAD Hybrid MCP Server** (`autocad-mcp`).

For copy-paste Python (`ezdxf`) and AutoLISP (`accoreconsole`) geometry/typography helpers, load [`references/dwg_dxf_xref_recipes.md`](references/dwg_dxf_xref_recipes.md).

---

## 0. Dual-OS Environment & MCP Server Registration (`Windows` + `macOS`)

This skill ships with a self-contained, zero-extra-dependency JSON-RPC 2.0 `stdio` MCP server at `<SKILL_DIR>/scripts/autocad_mcp_server.py` (`python` on Windows, `python3` on macOS/Linux; optional `pip install ezdxf` in a local venv for sub-second `.dxf` inspection):

- **Headless Batch Engine (`accoreconsole`)**: Auto-detects `C:\Program Files\Autodesk\AutoCAD *\accoreconsole.exe` on Windows and `/Applications/Autodesk/AutoCAD */AutoCAD *.app/Contents/MacOS/accoreconsole` on macOS (or `AUTOCAD_CORE_CONSOLE` env override). Stages inputs inside an ASCII `tempfile.mkdtemp(prefix="acad_mcp_")` directory so Unicode/Thai/CJK folder names and read-only source files never fail or mutate in place.
- **Live GUI Bridge (Windows COM + `/xmouse`)**: Connects to active `AutoCAD.Application` instances (`acad_status`, `acad_live_open`, `acad_live_command`, `acad_live_save_dxf`). On macOS/Linux (or when AutoCAD is on its Start tab), execute all `.dwg`/`.dxf` work headlessly via `acad_inspect_dwg`, `acad_stage0_clean`, and `acad_run_script`.

```json
{
  "mcpServers": {
    "autocad": {
      "command": "python",
      "args": ["<GLOBAL_SKILLS_DIR>/cad/scripts/autocad_mcp_server.py"]
    }
  }
}
```
*(Replace `python` with `python3` on macOS/Linux and `<GLOBAL_SKILLS_DIR>` with your active agent skills root, e.g. `~/.agents/skills` or `%USERPROFILE%/.gemini/config/skills`.)*

### MCP Tool Inventory

| Tool | Execution Tier | Primary Purpose |
|:---|:---|:---|
| `acad_status` | Headless + Live COM | Report `accoreconsole` binary path, running `acad` PIDs, `ezdxf` availability, and open live document counts. |
| `acad_inspect_dwg` | `ezdxf` → `accoreconsole` | Read-only forensic inventory of layers, entity types, blocks, XRefs, and `(0,0)` origin `INSERT` outliers (auto-recovers malformed DXF `OBJECTS` tails). |
| `acad_stage0_clean` | Headless `accoreconsole` | Non-destructive Stage-0 `.dwg` pre-clean (`(0,0)` outlier purge, `_AUDIT Y`, multi-pass `-PURGE ALL`/`REGAPPS`, selective 2D `OVERKILL`, 16-decimal R2018 `.dxf` export). |
| `acad_run_script` | Headless `accoreconsole` | Execute AutoCAD commands / AutoLISP expressions on an isolated copy of a `.dwg`/`.dxf` and export `.dwg` and/or `.dxf`. |
| `acad_live_open` | Live Windows COM | Open a `.dwg`/`.dxf` directly inside the running AutoCAD GUI (`Documents.Open`) and optionally switch to Model Space + `_ZOOM _E`. |
| `acad_live_command` | Live Windows COM | Send **one atomic single-line space-delimited command** (or `_.SCRIPT <posix_path>`) to the active live AutoCAD document. |
| `acad_live_save_dxf` | Live Windows COM | Export the active live AutoCAD drawing to a 16-decimal R2018 ASCII `.dxf`. |

---

## 1. Six Core AutoCAD Engineering Workflows

### Mode A — Forensic Inspection & Malformed DXF Recovery (`Read-First`)
1. **Inspect Before Editing**: Always call `acad_inspect_dwg` first to inventory layers, entity counts, unreferenced block bloat, unbound `XREF`s, and coordinate extents (`EXTMIN..EXTMAX`).
2. **Malformed DXF `OBJECTS` Tail Recovery**: Civil and municipal CAD exports frequently contain corrupt dictionary handles in the trailing `SECTION / 2 / OBJECTS` block that crash both `ezdxf.readfile()` and `ezdxf.recover.readfile()`. Truncate at `\n  0\nSECTION\n  2\nOBJECTS\n` + `\n  0\nEOF\n` in memory (`read_dxf_resilient` in [`references/dwg_dxf_xref_recipes.md`](references/dwg_dxf_xref_recipes.md)) to recover 100% of `HEADER`, `TABLES`, `BLOCKS`, and `ENTITIES` losslessly.
3. **Never Mutate Original Source DWGs**: Keep `overwrite_source=false` on survey/client packages; write cleaned `.dxf`/`.dwg` outputs to a dedicated build or staging directory.

### Mode B — Stage-0 Headless Cleaning & Selective `OVERKILL`
1. **Origin `(0,0)` & Far-Field Outlier Purge**: Drafters often leave stray detail/door blocks near `(0,0)` (`|x|,|y| ≤ 100 m`) or stray construction hatches/frames kilometers away while site geometry sits in projected UTM coordinates (`X > 100,000 m`), causing `_ZOOM _E` to zoom across `> 1,000 km` into blank space. Strip confirmed origin/far-field outliers before computing sheet extents.
2. **Audit & Multi-Pass Purge**: Run `_AUDIT Y` followed by `3` passes of `_-PURGE ALL * N` and `_-PURGE REGAPPS * N` to shed `80–90%` unreferenced library block bloat.
3. **Selective 2D `OVERKILL` Only (`Zero Z-Flatten`)**: Pass `overkill_layers` **only** for 2D plan linework (curbs, parcel lines). **Never** run global `OVERKILL`, `FLATTEN`, or `EXPLODE` on 3D `Z` topographic contours, tree symbol `INSERT`s, or survey elevation `POINT`/`TEXT` layers.

### Mode C — Lossless Arc Bulges, Clean Hatches, Spot Elevations & Semantic Filtering
1. **True `LWPOLYLINE` Arc Bulges (`format="xyb"`)**: Preserve DXF Group Code `42` `bulge = tan(θ/4)` (`ezdxf.math.bulge_3_points`) on curved roads, medians, ponds, and parcels. Never apply coarse global vertex-drop simplification to engineered curves, and expand 2-vertex closed bulge circles into 4-vertex semicircular bulge paths when constructing polyline hatches.
2. **World-Space Hatch Sweep & Sliver Despiking**:
   - Extract copied `HATCH` boundaries via `ezdxf.path.from_hatch(h)` so clockwise `ArcEdge`s never invert into giant `> 300°` solid "balloon" fills.
   - Despike pinched zero-width hairline spikes (`despike_closed_xyb`) and drop sub-threshold slivers before adding `SOLID` or `ANSI31` hatches.
3. **Artificial Closing Chords & Sheet Clipping**:
   - Unclose open corridors/waterbodies mistakenly flagged `closed=True` when the closing segment exceeds `max(abs_min, 8 × median_edge_length)`.
   - Split polylines crossing sheet clip bounds into contiguous open sub-chains rather than deleting out-of-bounds vertices in place (which stitches false cross-sheet chords).
4. **Vanilla AutoCAD Spot-Elevation Law (`Zero Fake TIN Contours`)**:
   - Standard AutoCAD cannot generate TIN terrain surfaces or contour lines directly from raw `POINT`/`TEXT` clouds (unlike Rhino or Civil 3D). Emit discrete survey elevations natively as `POINT` (`$PDMODE=34`, `$PDSIZE`) + spatial-grid-decluttered `TEXT` clipped strictly inside the site boundary polygon, and separate drainage/utility networks onto dedicated infrastructure layers.
5. **Planning Envelope (`*-PA-Outline`) vs. Building Footprint Triage**:
   - Masterplan DWGs often mix schematic program/envelope boxes (`*-PA-Outline`), open curb lines (`*-Pave-Line`), or non-plot guides (`*-No-Plot`) with architectural building footprints. Cross-check overlaps against surveyed existing footprints and **ask the user before hard-removing ambiguous consultant geometry**.

### Mode D — Multilingual / Thai CAD Typography & Callout Layout
1. **`STYLE` Table TrueType Remapping**: Remap non-XRef `STYLE` entries (`(not (wcmatch sn "*|*"))`) to `tahoma.ttf` with empty bigfont `(4 . "")` and XDATA `(-3 ("ACAD" (1000 . "Tahoma") (1071 . 56866)))` so Thai and multilingual glyphs never render as `???` boxes.
2. **Format-Code Stripping & Overview Decluttering**: Strip raw `%%U`/`%%O`/`%%D`/`%%P`/`%%C` and `\pxqc;` MTEXT prefixes before emitting text; exclude dense interior room/equipment tags and coordinate grid labels from site-wide overview maps.
3. **Full Metadata & Marker Clearance**: Read full attribute/`UserString` names instead of truncated viewport dots. Anchor pin callouts at `attachment_point = 8` (`BOTTOM_CENTER`, `y + r + gap`) and flip the lower marker of close vertical pairs to `attachment_point = 2` (`TOP_CENTER`, `y - r - gap`) to guarantee collision-free labels; preserve native `TEXT` rotation/alignment on angled structures.

### Mode E — Multi-Slot XRef Comparison Boards & Lock-Free Reload
1. **Standalone Child Slot DWGs (`0` Nested XRefs, `0` Wrapper Bleed)**: Compile each thematic map slice (`slot_02..slot_N.dwg`) in Model Space (`_TILEMODE 1`), detaching nested XRefs (`_-XREF _D *`) and asserting `DWG_entities == DXF_entities` + `0` `(0,0)` wrapper blocks so no phantom geometry repeats across every cell.
2. **Exact Fit-to-Box Scaling**: For detail enlargements, read compiled `EXTMIN..EXTMAX` (`rtos ... 2 8`) via `accoreconsole`, compute uniform scale `min(W/w, H/h)` and centered `insert_xy`, and assert mapped extents fit inside cell margins before writing `.scr`.
3. **Unload-Before-Compile Windows File-Lock Rule**: When a master board `.dwg` is open in live AutoCAD, Windows locks attached child `.dwg` XRefs. Always send `_.-XREF _U *` via `acad_live_command` *before* recompiling child `.dwg`s, dry-run the `.scr` on a temp copy via `accoreconsole` (`rc == 0`, `0` `Invalid`/`Unknown command` errors), and then run `_.SCRIPT C:/.../apply_board.scr` in live AutoCAD.

### Mode F — Live COM Single-Line Discipline & `/xmouse` Off-Screen Visual QA
1. **Single-Line `acad_live_command` Rule (`Zero Multi-Line Prompt Hangs`)**:
   - **NEVER** chain multiple newline-separated interactive commands in one `acad_live_command` call (which can leave AutoCAD parked mid-prompt such as `Enter new value for FILEDIA <1>:`, causing COM `ActiveDocument` to return `null` / `RPC_E_CALL_REJECTED`).
   - Send **one atomic single-line command per call** using forward-slash paths: `"_FILEDIA 0"` → `"_.SCRIPT C:/path/to/apply.scr"` → `"_ZOOM _W x1,y1 x2,y2"` → `"_ZOOM _E"` → `"_.QSAVE"`.
2. **Non-Intrusive `/xmouse` Recovery & Visual Verification (`0.0 px` Cursor Hijack)**:
   - If `acad_status` shows `active_document: null` while `acad.exe` is running, inspect the floating command bar HWND via `xmouse_som_capture` to read the pending prompt, then satisfy or cancel it by targeting the **MDI viewport canvas child HWND** with `xmouse_ghost_click` + `xmouse_ghost_type(..., text="0\r", use_uia=false)` (WPF `HwndWrapper` command bars ignore background `WM_CHAR`, whereas the MDI viewport routes input directly to AutoCAD's command line).
   - Visually verify compiled slots and overlap fixes off-screen via `_ZOOM _W` + `xmouse_som_capture(hwnd=<acad_hwnd>, draw_controls=false, grid_cols=1, grid_rows=1)`, then restore `_ZOOM _E` and `_.QSAVE`.
3. **Read-Only ASCII Staging for `acad_live_open`**: Because `acad_live_open` opens drawings read-write (`Documents.Open`) and Windows COM can mangle non-ASCII paths, stage a read-only ASCII copy (`attrib +R` on Windows) before opening raw source or non-ASCII `.dwg` files in live AutoCAD.

---

## 2. Anti-"Multiple-Mouses" Live AutoCAD Serialization Gate (`/xultra`, `/swarm` & `run_workflow`)

1. **Wave 1 (Parallel Headless Safe — `run_workflow` / `/swarm` Offline Workers)**: Multiple workers may run read-only `ezdxf` scripts, build disjoint child `slot_XX.dxf` files, and invoke `acad_inspect_dwg` / `acad_run_script` / `acad_stage0_clean` concurrently because each `accoreconsole` call executes in its own isolated `tempfile.mkdtemp(prefix="acad_mcp_")` directory.
2. **Wave 2 (Single-Writer Live COM Gate — `/swarm` Board Ownership)**: Live AutoCAD GUI COM (`acad_live_open`, `acad_live_command`, `acad_live_save_dxf`) shares one active document and command line. **Strictly forbid concurrent `/xultra`, `/swarm`, or `run_workflow` workers from calling `acad_live_*` simultaneously** — assign **one designated live-CAD single-writer worker** in `/swarm` (never Coordinator inline; serialized Wave 2 applier in `run_workflow` / `invoke_subagent`) to serialize all live XRef unload/reload, `_ZOOM`, `/xmouse` captures, and `_.QSAVE` steps after Wave 1 headless dry-runs pass `100%`.

---

## 3. Pre-Flight CAD Verification Checklist

- [ ] **Zero Source Mutation**: Original survey/client `.dwg` files remain untouched; all outputs are written to clean staging/deliverable paths.
- [ ] **DWG ↔ DXF Entity & Extent Parity**: Headless `accoreconsole` `EXTMIN..EXTMAX` is finite/tight (zero `(0,0)` or `> 5 km` stray outliers) and `DWG_entities == DXF_entities`.
- [ ] **Curve, Hatch & Typography Fidelity**: Road/water `bulge` arcs preserved (`> 0`), `0` inverted balloon hatches or hairline spikes, `tahoma.ttf` (`1071 . 56866`) applied to non-XRef text styles, and `0` raw `%%U`/`\pxqc;` codes or colliding pin labels.
- [ ] **Clean Live Viewport State**: `0` `Invalid`/`Unknown command` lines in `.scr` dry-run, live XRefs reloaded cleanly, off-screen `/xmouse` capture visually verified, and drawing parked at `_ZOOM _E` + `_.QSAVE`.
