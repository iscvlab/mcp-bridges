# QGIS Workflow Mode Recipes & Token-Optimized QA Protocol

Detailed workflow recipes for Modes B, C, and G plus the Cartographic Verification Checklist and Lean 1-Line QA Probe disclosed from [`../SKILL.md`](../SKILL.md). For SIP C++ crash mechanics and safe layer-tree surgery, see [`tree_surgery_protocol.md`](tree_surgery_protocol.md).

---

## Mode B: Geoprocessing Automation & Spatial Modeling

1. **Vector Geoprocessing**:
   - Execute native algorithms via `execute_processing` (e.g., `native:buffer`, `native:clip`, `native:dissolve`, `native:intersection`).
   - Execute spatial joins via `spatial_join` or multi-feature updates.
   - Discover available algorithm IDs and parameter schemas via `list_processing_algorithms` and `get_algorithm_help`.
2. **Raster Surface Analysis & Map Algebra**:
   - Execute map algebra using `raster_calculator` (e.g., NDVI, NDBI, slope, hillshade, heat island LST calculations).
   - Extract zonal summaries (mean, min, max, stdDev) across polygons using `zonal_statistics`.
   - Sample point values across raster grids using `sample_raster_values`.
   - **NoData Contour & Discrete Ramp Guardrails**: When generating raster contours via GDAL (`gdal.ContourGenerate`), pass `useNoData=1` (with the raster's explicit `nodata` value) so NoData boundaries never produce spurious edge rings. When building `DISCRETE` raster color ramps (`QgsColorRampShader.Discrete`) for open-ended upper classes, include a terminal top stop with `value="inf"` so values above the last finite break do not drop to transparent.
3. **Attribute Calculations**:
   - Compute new fields or update existing columns using `field_calculator` or `add_field` / `evaluate_expression`.

---

## Mode C: Vector/Raster Styling, Selections & Cartography

1. **Feature Selection & Queries**:
   - Select features by attribute or spatial expression using `select_features` (e.g., `"area" > 10000` or `"category" = 'Park'`).
   - Read active selection via `get_selection` and clear when finished using `clear_selection`.
2. **Styling & Symbology** (layer must already be in the layer tree; see [`tree_surgery_protocol.md`](tree_surgery_protocol.md)):
   - Preferred: `save_style_qml` from a known-good sibling, or write a `.qml` on disk, then `apply_style_qml`.
   - `set_layer_style` is allowed only for `single` or `graduated` on an already-tree layer. Categorized styles: `.qml` + `apply_style_qml` only (do not build categories in `execute_code`).
   - Opacity / rename / scale-visibility: `set_layer_property` (do not rebuild the renderer to change alpha).
   - Configure raster rendering using `set_raster_style`.
   - Configure dynamic vector labeling using `set_layer_labeling`.
3. **Layer Tree & Map Themes**:
   - Add layers with `add_vector_layer` / `add_raster_layer` / `create_memory_layer` (default C++ renderer).
   - **Group-First Protocol for Dual (Labeled / No-Label) Layers**: `create_layer_group` first (e.g., `"Administrative Boundaries"`). `duplicate_layer` for the labeled copy. Unlabeled `visible=true`; labeled `visible=false`. Do not `group.clone()` or build groups in `execute_code`.
   - Same-parent draw order: `set_layer_order`. Cross-group moves: [`tree_surgery_protocol.md`](tree_surgery_protocol.md) tree-move protocol only. Do not call `move_layer_to_group` — it clones a node and can empty the project.
   - Style only after the layer is in its final group. Visibility and themes: `set_layer_visibility`, `add_map_theme`, `apply_map_theme`.
   - Non-destructive multi-tool reads/styles: `batch_commands`. Never batch `execute_code`, `remove_layer`, `delete_features`, `set_setting`, or `reload_plugin`.

---

## Mode G: Stepped Contour Density Mapping for Axonometrics (Architectural Isopleth Standard)

When rendering density distributions (Parks, Environmental Plumes, Noise dBA, Demographics) for 3D exploded axonometric plates:

1. **Academic Rigor & Zero-Bias Invariant (Strict Prohibition on Fake Weighting)**:
   - **Never Inject Arbitrary Multipliers**: Never artificially weight spatial points to force a study site into a pre-determined visual peak.
   - **Scale-Appropriate Bandwidth Selection**: Always select KDE search radius (bandwidth `h`) based on physical phenomena at the active scale (e.g., macro atmospheric transport across `3,500m–4,000m` for citywide plumes, vs. `500m–1,000m` for pedestrian walkability).
   - **Dual Spatial Reality Preservation**: Keep Point Density (KDE continuous physical intensity per km²) distinct from Administrative Aggregation (Choropleth total municipal volume per district polygon).
2. **Metric Projected KDE (`EPSG:32647` / Local UTM)**:
   - Execute `qgis:heatmapkerneldensityestimation` in metric units (Radius `3,500m–4,000m` for macro scale, Pixel `60m–100m`, Quartic kernel).
3. **Empirical Percentile Reclassification (`native:reclassifybytable`)**:
   - Reclassify into 4–5 discrete integer tiers `[1..5]` based on empirical distribution percentiles (e.g., P50, P75, P90, P95). Set background/void threshold to `0` (transparent).
4. **Vector Polygonization (`gdal:polygonize`)**:
   - Polygonize the reclassified raster to guarantee **strictly 1 clean outer contour border per tier** with zero internal sub-lines.
5. **Geometric Curve Smoothing (`native:smoothgeometry`)**:
   - Run 4 smoothing iterations (`offset=0.25`) to convert pixel step edges into clean architectural vector curves.
6. **Unclipped Organic Extent**:
   - Do not clip to municipal boundaries; allow the soft contour curves to extend smoothly into surrounding space for clean 3D axonometric plate layering.

---

## Detailed Cartographic Verification Checklist & Lean 1-Line QA Probe

### Verification Rules of Thumb
1. **Dual-Transparency & Opacity Invariants**:
   - **Presentation & Axonometric Layers (Mandatory 100% Solid)**: All boundary plates, territorial polygons, and presentation thematic layers **MUST have 100% solid opacity (`layer.opacity() == 1.0` and symbol fill `alpha == 255`)**.
   - **Internal GIS Reference / Working Overlays**:
     - **Global Layer Opacity** (`layer.opacity()`): Controls overall rendering rasterization (`0.0` = invisible, `1.0` = full). Set via `set_layer_property(property="opacity", value=1.0)`.
     - **Symbol Fill Alpha** (`color="r,g,b,alpha"` in QML / symbol): Controls polygon fill transparency (e.g., `alpha="220"` ≈ 86% fill opacity over satellite orthomosaics).
     - **Stroke Alpha**: Keep solid (`alpha="255"`) so polygon parcel boundaries stay crisp.
2. **Single-Node & Naming Symmetry**: Enforce `len([c for c in group.children() if c.layerId() == target_layer.id()]) == 1` and `{Prefix} — {Jurisdiction} ({Year})`.
3. **Dual (Labeled / No-Label) Layer Pairs**: Keep unlabeled base `visible=true` and labeled duplicate `visible=false` (Mode C.3).

### Lean One-Shot Verification Script (Token-Optimized QA)

```python
# Lean Layer QA Probe — outputs 1 line (< 30 tokens)
proj = QgsProject.instance()
layer = proj.mapLayersByName("<Layer Name>")[0]
nodes = [n for n in proj.layerTreeRoot().findLayers() if n.layerId() == layer.id()]
rend = layer.renderer()
sym = rend.symbol() if hasattr(rend, "symbol") else rend.symbols(QgsRenderContext())[0]
sl = sym.symbolLayer(0)

print(f"Layer: {layer.name()} | Nodes: {len(nodes)} | CRS: {layer.crs().authid()} | "
      f"Count: {layer.featureCount()} | Opacity: {layer.opacity():.2f} | "
      f"FillAlpha: {sym.color().alpha()} | Stroke: {sl.strokeColor().name()}:{sl.strokeWidth():.2f}mm")
```
