---
name: qgis
description: Geospatial analysis, layer inspection, geoprocessing, cartographic styling, print layouts, and CAD/Grasshopper export via QGIS MCP (/qgis). Use when inspecting, styling, analyzing, or exporting QGIS layers, maps, or projects. Do NOT use for standalone Leaflet/Turf.js web maps or pure Rhino 3D modeling (/rhino).
---

# QGIS Geospatial Intelligence & Automation Workflow (`/qgis`)

This skill enables direct AI agent interaction with active **QGIS Desktop** sessions via the **QGIS MCP Server** (`nkarasiak/qgis-mcp`). It automates GIS data discovery, spatial analysis, PyQGIS execution, print layout generation, and bridges GIS datasets into Rhino/Grasshopper computational engines and web analytics dashboards.

---

## 1. Availability & Readiness Check

Before executing any QGIS operation, perform the following verification steps:

1. **Verify MCP Server Configuration** (Dual-OS Support: macOS & Windows):
   - **Unified Cross-OS Launcher (`mcp_config.json`)**: Uses a dynamic `node -e` resolver that automatically locates `uvx` across Windows (`%USERPROFILE%\.local\bin\uvx.exe`, `%USERPROFILE%\.cargo\bin\uvx.exe`) and macOS/Linux (`~/.local/bin/uvx`, `~/.cargo/bin/uvx`, `/opt/homebrew/bin/uvx`, `/usr/local/bin/uvx`):
     ```json
     "qgis": {
       "command": "node",
       "args": [
         "-e",
         "const os=require('os'),fs=require('fs'),p=require('path'),cp=require('child_process'),h=os.homedir(),w=process.platform==='win32',e=w?'.exe':'',c=[p.join(h,'.local','bin','uvx'+e),p.join(h,'.cargo','bin','uvx'+e),'/opt/homebrew/bin/uvx','/usr/local/bin/uvx'].find(x=>fs.existsSync(x))||('uvx'+e);cp.spawn(c,process.argv.slice(1),{stdio:'inherit'}).on('exit',k=>process.exit(k??0));",
         "--from",
         "https://github.com/nkarasiak/qgis-mcp/archive/refs/heads/main.zip",
         "qgis-mcp-server"
       ]
     }
     ```
     *(Tip: For reproducible deployments, pin an immutable release tag or commit SHA instead of `refs/heads/main.zip`.)*
   - **Direct Binary Paths** (when configuring single-OS runners):
     - **macOS**: `~/.local/bin/uvx` or `/opt/homebrew/bin/uvx`
     - **Windows**: `%USERPROFILE%/.local/bin/uvx.exe`
   - **CLI Agent MCP Registration**: `<agent-cli> mcp add qgis -- uvx --from git+https://github.com/nkarasiak/qgis-mcp qgis-mcp-server`
   - Drive QGIS only through native MCP tools. Do not wrap `QgisMCPClient` in a terminal `python` blob unless MCP tools are unavailable.
2. **Verify QGIS Desktop & MCP Plugin Server**:
   - Launching QGIS: On macOS, use `open -a QGIS-LTR` or open from `/Applications/QGIS-LTR.app`. On Windows, open via Start Menu or desktop shortcut.
   - Ensure QGIS Desktop (3.28 LTS or newer) is open on the intended active `.qgz` project file (avoid opening archived backup copies).
   - Confirm the **QGIS MCP Plugin** server is started and listening (default port `9876`, or the active port configured in `QGIS_MCP_INSTANCES`).
   - Call `list_qgis_instances`, then `ping` / `diagnose` / `get_qgis_info`. If several QGIS windows exist, pass `instance` so writes hit the intended one.
   - If unreachable, prompt the user:
     > *"Please ensure QGIS Desktop is open and click **'Start Server'** in the QGIS MCP Plugin toolbar (default port `9876`, or the active port configured in `QGIS_MCP_INSTANCES`)."*
   - If the last PyQGIS call SIGSEGV'd: stop immediately. Do not retry a sibling API. Ask the user to relaunch QGIS and click **Start Server**.
3. **Check Project Context & Active CRS**:
   - Query project details using `get_project_info` and `get_layer_crs`.
   - **Planar / Metric Analysis Protocol (Meso & Micro Site Scale)**: Use metric projected coordinate systems (e.g., `EPSG:32647` UTM Zone 47N or the local UTM zone) for buffers, slopes, area calculations, and CAD/Grasshopper export.
   - **Web / Macro GeoJSON Protocol**: Use geographic CRS (`EPSG:4326` WGS84) for web mapping (Leaflet, Mapbox GL, Turf.js).
4. **Token-Budgeted Operations Guardrail (Anti-Bloat Principle)**:
   - **Bounded Scope (Zero Full-Project Dumps)**: Never execute unbounded discovery calls across the canvas root (e.g., avoid calling full unfiltered `get_layers()`, unconstrained root `get_layer_tree()`, or dumping `mapLayers().values()`). Treat the layer tree as an indexed database: use `find_layer(name="...")` or inspect strictly the immediate target group.
   - **Strict Attribute Limits**: When inspecting layer attributes or schemas, ALWAYS set `limit=3` (or `limit=5`) in `get_layer_features`. Large parcel or land-use layers (`10,000+` polygons) will otherwise return tens of megabytes of raw geometry and text, causing immediate token depletion or agent timeout.
   - **No Full XML Dumps**: When reading `.qgz` project files, parse targeted XML tags (`ElementTree`) rather than printing raw uncompressed XML strings into the agent context.

---

## 2. Task Router Matrix & Workflow Modes (Skill Tree Router)

Before executing any operation, identify your **Task Archetype** below. Execute **ONLY** its mandatory checks and skip the rest to maximize speed and prevent token depletion:

| Task Archetype | Primary Focus | Mandatory Checks (Execute) | Skip (Save Tokens) |
|:---|:---|:---|:---|
| **`[CARTOGRAPHY]`** | Styling, thematic maps, legends, palettes | Sibling Probe → Single-Node Invariant (`Nodes: 1`) → Dual-Transparency (Opacity + Fill Alpha) → Symmetrical Naming | Processing CRS conversions, feature math |
| **`[GEOPROCESSING]`** | Buffers, clips, raster calculator, KDE, zonal stats | Metric Planar CRS (`EPSG:32647`) → Non-destructive output file (never overwrite raw data) → Feature count / geometry check | QML symbology, legend hierarchy |
| **`[INSPECTION]`** | Attribute schema, unique values, extents (Read-only) | Token-capped probe (`limit=3`) → CRS check → Bounded scope (target group only) | Styling, screenshots, `save_project` |
| **`[LAYOUT_EXPORT]`** | Print boards, competition plates, A1 layouts | Canvas frame extent → DPI/resolution (300 DPI) → Legend item filtering → Clean PDF/PNG export | Layer tree surgery, geoprocessing |
| **`[CAD_BRIDGE]`** | Geometry handoff for Rhino / Grasshopper / Web | Metric planar CRS (UTM for CAD, `EPSG:4326` for Web) → Normalized attribute payloads → Clean GeoJSON/DXF | QGIS print layouts, canvas styling |

---

### Mode A: Project & Layer Discovery / Spatial QA
1. **Explore Structure (Scope-Bounded)**:
   - Use `find_layer` with exact name or regex to locate specific layers without dumping the full project layer tree.
   - To inspect a group, query only that specific group node rather than the full project tree.
2. **Inspect Attributes & Schemas (Token-Capped)**:
   - Retrieve sample feature records and schema using `get_layer_features(layer_name="...", limit=3)`.
   - Compute field summaries efficiently via `get_field_statistics` and `get_unique_values`.
   - For raster layers, inspect band counts, dimensions, resolution, and no-data values using `get_raster_info`.
3. **Validate Spatial Bounds & CRS**:
   - Verify layer extent with `get_layer_extent` and CRS with `get_layer_crs`.
   - Flag unprojected data, unclosed polygons, or missing coordinate reference systems.
   - Map-click QA: `identify_features`. Frame the layer with `zoom_to_layer` before screenshots.

---

### Mode B: Geoprocessing Automation & Spatial Modeling
> **Full Mode B/C/G Recipes & QA Probe Disclosed**: Load [`references/workflow_modes_and_qa.md`](references/workflow_modes_and_qa.md) for detailed Processing, Symbology, Layer Tree, Axonometric KDE, and Lean QA commands.
- **Vector**: `execute_processing` (`native:buffer`, `native:clip`, `native:dissolve`, `native:intersection`), `spatial_join`, `list_processing_algorithms`, `get_algorithm_help`.
- **Raster & Attributes**: `raster_calculator`, `zonal_statistics`, `sample_raster_values`, `field_calculator`, `add_field`, `evaluate_expression`.

---

### Mode C: Vector/Raster Styling, Selections & Cartography
- **Selections & Symbology**: `select_features` / `get_selection` / `clear_selection`; prefer `.qml` + `apply_style_qml` (never construct categorized renderers in `execute_code`), `set_layer_property` for opacity/rename/scale, `set_raster_style`, `set_layer_labeling`.
- **Group-First Tree & Map Themes**: `create_layer_group` first → `add_*_layer` / `duplicate_layer` (unlabeled `visible=true`, labeled `visible=false`) → style only in final group. Same-parent order: `set_layer_order`; cross-group moves: [`references/tree_surgery_protocol.md`](references/tree_surgery_protocol.md) ONLY (never `move_layer_to_group` or `group.clone()`). Batch read-only/style tools via `batch_commands` (never batch destructive or `execute_code` calls). Full recipe in [`references/workflow_modes_and_qa.md`](references/workflow_modes_and_qa.md).

---

### Mode D: Print Layout & Board Deliverable Export
1. **Layout Composition**:
   - Create or load print layouts using `create_layout` or `list_layouts`.
   - Add map canvas frame using `add_layout_map` and align extent with `set_canvas_extent` or target layer.
   - Add cartographic components: `add_layout_scalebar`, `add_layout_legend`, `add_layout_label` (title block/metadata), and `add_layout_picture` (north arrow, logo).
2. **Atlas Generation**:
   - Configure multi-page atlas series using `configure_atlas`.
   - Export atlas sheets to multi-page PDF or image sequence with `export_atlas`.
3. **High-Res Export**:
   - Export print-ready boards using `export_layout` (`.pdf`, 300 DPI `.png` or `.tif`).

---

### Mode E: Rhino/Grasshopper & Computational Engine Bridge
1. **Filter & Reproject**:
   - Isolate design intervention boundaries, site fences, topography contours, water bodies, or street centerlines.
   - Ensure the layer is reprojected to the project metric CRS (e.g., `EPSG:32647`).
2. **Export Interoperable Vectors**:
   - Export clean vector datasets using `export_layer` (`.geojson`, `.dxf`, or `.gpkg`) into the active workspace's GIS/CAD staging directory.
3. **Attribute Payload Formatting**:
   - Ensure exported GeoJSON features contain normalized weights/attributes needed for Grasshopper MCDA/MOO solvers or spatial simulations.

---

### Mode F: Direct PyQGIS & SQL Script Execution
Last resort. Prefer MCP tools from Modes A–E. `execute_code` is for processing/SQL that no tool covers — never for constructing symbols or renderers, and never for `group.clone()` / strip-last-node tree surgery (see §4).
1. **Direct PyQGIS Scripting**:
   - Run Python code in the live QGIS runtime using `execute_code`.
   - Access `QgsProject.instance()`, `iface.mapCanvas()`, `QgsProcessingFeedback`, etc.
2. **SQL Layer & Database Operations**:
   - Run spatial SQL queries across layers via `execute_sql`.
   - Connect and manage PostgreSQL / PostGIS databases using `list_connections`, `create_postgresql_connection`, and `execute_connection_sql`.

---

### Mode G: Stepped Contour Density Mapping for Axonometrics (Architectural Isopleth Standard)
Zero-bias metric KDE (`qgis:heatmapkerneldensityestimation` in local UTM) → empirical percentile reclassification (`native:reclassifybytable`, 4–5 tiers, void `0`) → `gdal:polygonize` (1 outer border/tier) → `native:smoothgeometry` (4 iterations, `offset=0.25`, unclipped extent). Full 6-step pipeline in [`references/workflow_modes_and_qa.md`](references/workflow_modes_and_qa.md).

---

## 3. Universal Cartographic & Spatial Integrity Protocol (Lean 4-Step Lifecycle)

| Step | Scope | Invariants & Key Parameters |
|:---|:---|:---|
| **1. Targeted Sibling Probe** | 1 direct sibling in destination group | Extract 4 params: naming format, stroke style, dual transparency (opacity + fill alpha), categorization field. Zero project-wide dumps. |
| **2. Clean Insertion & Single-Node** | Target parent group | Group-first (`create_layer_group`); single-node invariant (`len([c for c in group if c.layerId() == id]) == 1`); naming `{Prefix} — {Jurisdiction} ({Year})`; primary jurisdiction on top. |
| **3. Dual-Level Transparency** | Target layer + QML symbol | Presentation/axonometric layers: `opacity == 1.0` & `alpha == 255`. Working overlays: match sibling `layer.opacity()`, QML fill `alpha`, solid stroke `255`, and semantic palette. |
| **4. Lean Verification Guard** | Target layer + project | Run Lean 1-Line QA Probe ([`references/workflow_modes_and_qa.md`](references/workflow_modes_and_qa.md), `< 30` tokens), capture 1 targeted canvas screenshot, and verify `len(proj.mapLayers())` before save. |

---

## 4. Safety & Best Practice Rules

> [!IMPORTANT]
> **Deep PyQGIS Protocols Disclosed**: Detailed SIP crash mechanics, cross-group layer moves, and broken datasource recovery steps are disclosed in [`references/tree_surgery_protocol.md`](references/tree_surgery_protocol.md).

1. **SIP Symbol Clone Crash Invariant (QGIS 3.28+ / 3.x SIP)**:
   - Python-constructed symbols hold stale C++ pointers. Any later C++ `clone()` or serialization SIGSEGVs (`sipQgsFillSymbol::clone`).
   - Sequence: MCP-add layer → move to group → style via `.qml` + `apply_style_qml` on disk. **NEVER** construct `QgsFillSymbol` or `QgsCategorizedSymbolRenderer` from scratch in `execute_code`.
2. **Layer-Tree Surgery (Zero-Layer Wipe Prevention)**:
   - Removing a layer's last legend node wipes it from the project. MCP `move_layer_to_group` clones nodes and can empty projects.
   - Always disable the bridge before cross-group moves: `proj.layerTreeRegistryBridge().setEnabled(False)` → add to dest → remove old node → re-enable bridge.
   - Verify `len(proj.mapLayers()) > 0` before calling `save_project`.
3. **Broken Datasource Recovery**:
   - If layers show `isValid() == False`, restore relative file links on disk and call `reloadData()` rather than altering layer IDs.
4. **Non-Destructive Processing**:
   - Never mutate original raw input datasets in-place. Always write processing results to new GeoPackages (`.gpkg`), GeoJSON files, or memory layers (`create_memory_layer`).
5. **Transactional Editing**:
   - Bracket direct edits with `start_editing` and `commit_edits` (or `rollback_edits` on error).
6. **Strict Cross-Platform Relative Path Standard**:
   - Never commit or serialize machine-specific absolute paths into `.qgz` project files.
7. **PyQGIS Style Tuple, Headless Canvas & Temp-Layer Locks** *(full recipes in [`references/tree_surgery_protocol.md`](references/tree_surgery_protocol.md))*:
   - `loadNamedStyle(path)` returns **`(err_msg, ok)`** (inverted tuple — never unpack as `ok, err`); inspect `.qml` via `xml.etree.ElementTree.parse()`.
   - Headless scripts: initialize `QgsApplication([], False)` and render XYZ tiles via an offscreen `QgsMapCanvas` — never call `waitForFinished()` on live XYZ layers (Qt deadlock).
   - Temporary export layers: register unregistered (`proj.addMapLayer(tmp, False)`), `del tmp` before Windows unlink (releases GDAL locks), and restore `proj.setDirty(was_dirty)` without saving `.qgz`.

---

## 5. Composable `/xboost`, `/xpublish` & Anti-"Multiple-Mouses" QGIS Gate (`/xultra`, `/swarm`, `run_workflow`)

Because `QgsProject.instance()`, `QgsLayerTreeRegistryBridge`, and `iface.mapCanvas()` run on a **single Qt GUI thread** per QGIS instance (and SIP pointers can segfault under concurrent writes), parallel workers must never issue concurrent live MCP mutations against the same `instance`.

| Chained Skill | Synergy & Execution Handoff |
|:---|:---|
| **`/qgis` + `/xboost`** | **Falsifiable Spatial & Cartographic Loop**: Formulate CRS/feature-count/symbology invariants first, run the Lean 1-Line QA Probe ([`references/workflow_modes_and_qa.md`](references/workflow_modes_and_qa.md)), and verify `len(proj.mapLayers())` before saving. |
| **`/qgis` + `/xpublish`** | **Plugin Packaging Handoff**: Hand off custom PyQGIS plugins to `/xpublish` (`--platform qgis`, alias `/xpublish-qgis`) for Qt6/QGIS 4 lint auditing (`check_qt6.py`) and single-root `.zip` packaging (`package_qgis.py`). |
| **`/qgis` + `/xultra` / `/swarm` / `run_workflow`** | **Anti-"Multiple-Mouses" QGIS Serialization Gate**: Never allow `N > 1` parallel workers to call `execute_code`, `add_*_layer`, `apply_style_qml`, or tree moves on the same `instance` simultaneously:<br>1. **Offline GeoPackage / `.qml` Sharding + Single-Writer Owner (Default)**: Parallel offline workers (`run_workflow` or `/swarm` `workspace:"share"`) build `.gpkg`/`.geojson` outputs (`geopandas`/`shapely`/`pyproj`/`gdal`) and `.qml` styles on disk (`Pointer-Not-Payload`); **one designated live-QGIS writer** (never Coordinator inline in `/swarm`) attaches them sequentially while guarding `layerTreeRegistryBridge()`.<br>2. **Multi-Instance Window Isolation (`instance`)**: Bind each worker to its own dedicated `instance` ID from `list_qgis_instances` on distinct `.qgz` copies. |
