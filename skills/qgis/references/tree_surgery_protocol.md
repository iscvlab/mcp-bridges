# QGIS Advanced PyQGIS, Layer Tree Surgery & Crash Prevention Protocol

Detailed reference documentation for [`qgis/SKILL.md`](../SKILL.md) regarding low-level PyQGIS quirks, C++ pointer safety, and layer tree manipulation in QGIS 3.28+ (3.x SIP).

---

## 1. SIP Symbol Clone Crash Mechanics (QGIS 3.28+ / 3.x SIP C++ Renderers)

Python-constructed `QgsSymbol` / `QgsSymbolLayer` / `Qgs*Renderer` objects hold transient pointers that SIP can prematurely garbage collect or corrupt. Any subsequent C++ `clone()` or serialization causes an instant segmentation fault (`SIGSEGV` at `sipQgsFillSymbol::clone`).

### Observed Kill Sites:
* `QgsVectorTileBasicRenderer.setStyles`
* `QgsCategorizedSymbolRenderer(field, list)`
* `QgsLayerTreeGroup.addLayer` / `insertLayer`
* `QgsProject.write`

### Safe Sequence:
1. MCP-add the layer (uses default C++ renderer).
2. Place it into its destination group using `create_layer_group` or the tree-move protocol below.
3. Style via `.qml` file on disk + `apply_style_qml`, or by editing `.qgz` XML directly on disk.
4. Call `save_project` ONLY after verifying that `len(proj.mapLayers())` is unchanged.

### Safe In-Place Mutation:
* Only mutate existing C++ symbols in-place after the layer is already placed in the tree:
  ```python
  layer.renderer().symbol().setColor(QColor(15, 23, 42))
  layer.triggerRepaint()
  ```
* **NEVER** build `QgsFillSymbol`, `QgsLineSymbol`, `QgsSingleSymbolRenderer`, or `QgsCategorizedSymbolRenderer` from scratch inside Python `execute_code`.

---

## 2. Layer-Tree Surgery & Project Wipe Prevention

In QGIS, removing a layer's **last** legend node in the tree automatically cascades and purges the layer from the project registry (`QgsLayerTreeRegistryBridge`). Calling `QgsLayerTreeGroup.clone()` followed by `removeChildNode(original)` can wipe an entire `.qgz` project to 0 layers.

### Safe Cross-Group Move Protocol:
```python
bridge = proj.layerTreeRegistryBridge()
bridge.setEnabled(False)
# 1. Add to destination group (layer now has 2 nodes)
dest_group.addLayer(layer)
# 2. Remove ONLY the old node from source group
source_group.removeChildNode(old_node)
# 3. Re-enable bridge
bridge.setEnabled(True)
```

### Critical Safeguards:
* Always verify layer count before saving:
  ```python
  assert len(proj.mapLayers()) > 0, "PROJECT CORRUPTED: Layer count dropped to 0!"
  ```
* Do not call MCP `load_project` (it may hang). Ask the user to reload via QGIS GUI or relaunch with `open -a QGIS-LTR` (macOS) / Windows shortcut.

---

## 3. Broken Datasource & Staging Directory Recovery Protocol

If layers in a `.qgz` project report `isValid() == False` (`[!]` warning icon):

1. **Verify Physical File Existence**:
   * Inspect `lyr.source()` on each invalid layer to identify the expected relative path (e.g., `./layers/<dataset>.gpkg`, `../data/raw/<zoning>.geojson`, or `../data/<landuse>.shp`).
   * Confirm the backing `.gpkg`, `.geojson`, or `.shp` (plus `.shx`, `.dbf`, `.prj` sidecars) exists on disk and has non-zero feature count.
2. **Re-stage and Reload**:
   * If paths were broken due to directory restructuring, restore the dataset to its expected relative path or update the datasource via `lyr.setDataSource(new_source, lyr.name(), lyr.providerType())` while preserving `lyr.id()`.
   * Call `lyr.dataProvider().reloadData()`.
   * Verify with the Zero-Invalid Invariant:
     ```python
     assert len([lyr for lyr in QgsProject.instance().mapLayers().values() if not lyr.isValid()]) == 0
     ```

---

## 4. Inverted `loadNamedStyle`, Headless Canvas & Non-Destructive Temp Layers

1. **Inverted `loadNamedStyle` Return Tuple & Safe XML Parsing**:
   - `QgsMapLayer.loadNamedStyle(path)` returns `(err_msg, ok)` — unpacking as `ok, err` silently treats empty error strings `""` as falsy failure. Always unpack `err_msg, ok`, and parse `.qml` XML via `xml.etree.ElementTree.parse()`:
   ```python
   import xml.etree.ElementTree as ET
   err_msg, ok = layer.loadNamedStyle(qml_path)
   assert ok, f"QML load failed: {err_msg}"
   root = ET.parse(qml_path).getroot()
   ```
2. **Headless Standalone PyQGIS & Offscreen XYZ Rendering**:
   - Always initialize `QgsApplication([], False)` (empty `argv`, avoiding Qt CLI parsing conflicts with `sys.argv`). Render XYZ/tile basemaps through an offscreen `QgsMapCanvas` — never call `waitForFinished()` on live XYZ tile layers (which deadlocks the Qt event loop).
   ```python
   qgs = QgsApplication([], False)
   qgs.initQgis()
   canvas = QgsMapCanvas()
   ```
3. **Non-Destructive Temporary Overlay Layers & Windows GDAL Locks**:
   - When loading temporary rasters/vectors solely for export or layout rendering, add them with `addToLegend=False`, release the Python reference before unlinking on Windows (avoiding GDAL file-handle locks), and restore the project's dirty flag without mutating `.qgz`:
   ```python
   was_dirty = proj.isDirty()
   proj.addMapLayer(tmp_lyr, False)
   try:
       # render layout / export plate
       pass
   finally:
       proj.removeMapLayer(tmp_lyr.id())
       del tmp_lyr  # release Windows GDAL handle before os.unlink()
       proj.setDirty(was_dirty)
   ```
