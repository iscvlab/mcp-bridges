# Rhino 8+ Grasshopper API, Roslyn & Canvas Layout Pitfalls (`S-01 .. S-11`)

> **On-Demand Reference** for [`SKILL.md`](../SKILL.md) • **Scope**: `.NET 8` / Roslyn C# script authoring, widget layout measurement, `GH_GeometryPipeline`, `GH_Archive`, and 2D canvas grip/path alignment against Rhino 8+ (`<RHINO8_INSTALL>` placeholder for OS install root).

## Table of Contents

- [1. Roslyn `/checked+` & Overflow Arithmetic (`S-01`)](#1-roslyn-checked--overflow-arithmetic-s-01)
- [2. `CSharpComponent` Programmatic API & Offline Compilation (`S-02`)](#2-csharpcomponent-programmatic-api--offline-compilation-s-02)
- [3. `RunScript` `> 80`-Char Header Rewrite & Parity Normalization (`S-03`)](#3-runscript--80-char-header-rewrite--parity-normalization-s-03)
- [4. `GH_Panel` `Multiline` & Headless `UiScale = 2.0f` Trap (`S-04`)](#4-gh_panel-multiline--headless-uiscale--20f-trap-s-04)
- [5. `GH_ValueList` Expression Quoting & Layout Widths (`S-05`)](#5-gh_valuelist-expression-quoting--layout-widths-s-05)
- [6. `GH_GeometryPipeline` Private `SublayerFiltering` & `Extrusion` Capture (`S-06`)](#6-gh_geometrypipeline-private-sublayerfiltering--extrusion-capture-s-06)
- [7. 2D Canvas `Math.Floor` Grip Quantization (`S-07`)](#7-2d-canvas-mathfloor-grip-quantization-s-07)
- [8. GDI+ `GraphicsPath.Flatten(0.35f)` Overshoot at Large Canvas `X` (`S-08`)](#8-gdi-graphicspathflatten035f-overshoot-at-large-canvas-x-s-08)
- [9. `doc.NewSolution(true)` Resetting `Console.Out` (`S-09`)](#9-docnewsolutiontrue-resetting-consoleout-s-09)
- [10. `GH_Archive` Raw `DeflateStream` Binary Payload Scan (`S-10`)](#10-gh_archive-raw-deflatestream-binary-payload-scan-s-10)
- [11. Mixed-Mode C++/CLI .tba Roslyn Trap and Tibidabo Active-Canvas Baking (`S-11`)](#11-mixed-mode-ccli-tba-roslyn-trap-and-tibidabo-active-canvas-baking-s-11)

---

## 1. Roslyn `/checked+` & Overflow Arithmetic (`S-01`)

- **Mechanism**: On **Rhino 8+ Roslyn**, `<RHINO8_INSTALL>/System/Rhino.Runtime.Code.dll` (`Rhino.Runtime.Code.Execution.Roslyn.CSharpCompiler.CreateCSharpCompilation`) unconditionally enables `WithOverflowChecks(true)` (`IL_00B8: ldc.i4.1`) with no toggle. Legacy Rhino 7 `Component_CSNET` used CodeDom without `/checked+`, while `unchecked { ... }` compiles cleanly on both.
- **Guard**: Wrap **only** intentional wrapping math (hashes, PRNGs, bit-mixing) in `unchecked { ... }`. Never wrap buffer/grid allocations or loop counters in `unchecked`, so genuine overflows still throw.

```csharp
uint hash = unchecked(seed * 16777619u); // intentional 32-bit wrap
var grid = new double[checked(nx * ny * nz)]; // keep allocations checked
```

---

## 2. `CSharpComponent` Programmatic API & Offline Compilation (`S-02`)

- **Assembly & Offline Compile vs. Live Runtime**: `CSharpComponent` resides in `<RHINO8_INSTALL>/Plug-ins/Grasshopper/Components/RhinoCodePluginGH.gha` (not `System/`).
  - Offline `.NET 8` compilation (`dotnet build`) requires `<RHINO8_INSTALL>/System/RhinoCodePlatform.GH.Context.dll` (`IScriptObject`, `IScriptAttribute`, `IScriptCommand` — `3× CS0012` without it) alongside `Grasshopper.dll`, `GH_IO.dll`, `RhinoCommon.dll`, `RhinoCodePlatform.GH1.dll`, `RhinoCodePlatform.GH.dll`, and `RhinoCodePlatform.Rhino3D.dll`.
  - Executing `CSharpComponent.Create(...)` at runtime requires live Rhino (`rhcommon_c` native DLL; throws `DllNotFoundException` offline).
- **Parameter Sync, Standard `out` & TypeHints**:
  - Call `comp.Params.OnParametersChanged(); comp.VariableParameterMaintenance();` (`comp.OnParametersChanged()` emits `CS1061`).
  - `BaseScriptComponent<,>.RegisterOutputParams` defaults `UsingStandardOutputParam = true` (`Output[0] == "out"`). Disable **opt-in only**; keep `"out"` intact when downstream nodes or diagnostics read `Output[0]`.
  - Call `ScriptVariableParam.TypeHints.Select(typeof(T))` **only** on strongly-typed `T` ports (`TypeHints.Find(Type)` / `Select(typeof(T))` throws `InvalidOperationException` on unsupported `T` such as `object`).

---

## 3. `RunScript` `> 80`-Char Header Rewrite & Parity Normalization (`S-03`)

- **Mechanism**: `<RHINO8_INSTALL>/System/RhinoCodePlatform.Rhino3D.dll` (`Grasshopper1Script.GH_CSScriptRunMethodTransformer.Transform()`, during `BaseScriptComponent<,>.SetParametersFromScript()`) matches `private [async] void RunScript(...)`, filters `!IsHidden` params, prefixes outputs with `"ref "`, and when `signature + "(...)".Length > 80` splits on `','` and rejoins with `"," + lineEnding + "\t\t"` and `"RunScript(" + lineEnding + "\t\t"`.
- **Parity Check Rule**: Normalize header whitespace/line-breaks and `out ↔ ref` during script-parity checks while keeping method-body comparison strict.

---

## 4. `GH_Panel` `Multiline` & Headless `UiScale = 2.0f` Trap (`S-04`)

- **`Multiline` Default**: `GH_Panel.Properties.Multiline` defaults `true` (1 string item). Set `false` **opt-in only** when `\r\n`, `\r`, or `\n` (`Regex.Split`) must split into list items; keep `true` for single-item multi-line text or JSON panels.
- **Headless `UiScale = 2.0f`**: Without an active Eto GUI, `GH_GraphicsUtil.UiScale` catches Eto unavailability and falls back to `2.0f`, halving `GH_FontServer.Adjusted` (`StandardAdjusted`: `8pt → 4pt`). This shrinks headless-measured `GH_Panel` titles, `GH_Relay`, `GH_NumberSlider`, and `GH_BooleanToggle` widths (`~50%`), whereas `GH_ValueList` uses `Standard`. Read final layout `Bounds` inside live Rhino before snapping corridors or spines.

---

## 5. `GH_ValueList` Expression Quoting & Layout Widths (`S-05`)

- **Expression Quoting**: `GH_ValueListItem(name, expr)` evaluates via `GH_ExpressionParser` and silently returns `null` on error (`"Text"` or `"bad_ident"` → `<null>`). Quote literal strings (`"\"Text\""`, `"\"001\""` so leading zeros stay `GH_String`), and leave numbers, booleans, and formulas unquoted (`"2"`, `"true"`, `"Pi/2"`). Never use naive `isNumeric` heuristics that misquote booleans or formulas.
- **Layout Width**: `GH_ValueListAttributes.Layout()` unions `NameBounds` (suppressed when `NickName` is whitespace or `"List"`) + widest item across all `ListMode`s (`Sequence`/`Cycle` add `+44 px` chrome vs `+22 px` for `DropDown`/`CheckList`). Size corridors from `Bounds.Width` after `PerformLayout()`.

---

## 6. `GH_GeometryPipeline` Private `SublayerFiltering` & `Extrusion` Capture (`S-06`)

- **Private Property & `Read()` Reset**: `GH_GeometryPipeline.SublayerFiltering` getter/setter are `private` (`CS1061`), and `Read()` unconditionally calls `set_SublayerFiltering(false)` (`IL_0011`) if the archive chunk is absent (despite `.ctor` defaulting `true`).
- **Safe Access & TypeFilter Defaults**: Use null-safe reflection (safe on Rhino 7 if absent) and verify `"SublayerFiltering"` in `GH_Archive` round-trips. Because `.ctor` sets `TypeFilter = ObjectType.None (0)`, `IncludeHidden = true`, and `IncludeLocked = true`, set symbolic `ObjectType` flags explicitly (including `ObjectType.Extrusion` for extrusions) and never force `IncludeHidden = true` / `IncludeLocked = true` where hidden or locked layers are intentionally excluded.

```csharp
var prop = typeof(GH_GeometryPipeline).GetProperty(
    "SublayerFiltering",
    BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
prop?.SetValue(pipe, true);
pipe.TypeFilter = ObjectType.Brep | ObjectType.Extrusion | ObjectType.Curve;
```

---

## 7. 2D Canvas `Math.Floor` Grip Quantization (`S-07`)

- **Mechanism**: `GH_Convert.ToPoint`/`ToRectangle` and `GH_Attributes<T>.InputGrip`/`OutputGrip` apply `Math.Floor` to integer canvas pixels (`GH_LinkedParamAttributes` already exposes integer-floored `InputGrip.Y`/`OutputGrip.Y` even when `Pivot.Y` is fractional).
- **Guard**: Align 2D canvas objects directly to `InputGrip.Y`/`OutputGrip.Y` (or `(float)Math.Round(y)` when assigning a 2D `Pivot.Y` from a fractional coordinate). Strictly 2D canvas pixels only — **never** quantize 3D Rhino geometry coordinates or continuous solver inputs.

---

## 8. GDI+ `GraphicsPath.Flatten(0.35f)` Overshoot at Large Canvas `X` (`S-08`)

- **Mechanism**: When auditing `GH_Painter.ConnectionPath` wires at large canvas coordinates (`X > 7,000 px`), calling `gp.Flatten(null, 0.35f)` invokes GDI+ coarse fixed-point subdivision that injects `~3.5 px` horizontal overshoot jitter even when the exact analytical cubic Bezier has `0.000 px` back-swing.
- **Guard**: Flatten real `GH_Painter.ConnectionPath` geometries with **`gp.Flatten(null, 0.10f)`** (eliminating false-positive back-swing jitter while tightening crossing detection).

---

## 9. `doc.NewSolution(true)` Resetting `Console.Out` (`S-09`)

- **Mechanism**: Inside Rhino 8 `run_csharp` automation scripts, triggering `doc.NewSolution(true)` executes embedded Grasshopper C# components whose internal script runners redirect and reset `Console.Out`, silently swallowing subsequent `Console.WriteLine(...)` audit output from the outer builder script.
- **Guard**: Save `var origOut = Console.Out;` before `doc.NewSolution(true)` and restore `Console.SetOut(origOut);` in a `finally` block (or right after solve) before printing audit telemetry.

---

## 10. `GH_Archive` Raw `DeflateStream` Binary Payload Scan (`S-10`)

- **Mechanism**: Binary `.gh` files written by `GH_DocumentIO.SaveQuiet` / `GH_Archive.WriteToFile` are compressed with **raw Deflate** (no GZip `0x1F 0x8B` header; also check `zlib` fallback). Scanning only for GZip `0x1F 0x8B` and falling back to compressed raw bytes silently misses embedded string leaks (`C:\Users\...`, stale paths) inside `.gh` archives.
- **Guard**: Decompress saved `.gh` payloads via `DeflateStream` (or parse chunks directly via `GH_Archive.ReadFromFile`) when running post-save path-leak or string-hygiene audits.

---

## 11. Mixed-Mode C++/CLI .tba Roslyn Trap and Tibidabo Active-Canvas Baking (`S-11`)

- **Roslyn `#r *.tba` Silent-Empty-Return**: Rhino 8 Roslyn (`run_csharp`) silently returns `""` (`isError: false`, zero compile error, zero execution) when referencing mixed-mode C++/CLI `.tba` assemblies directly (`#r ".../GhVa30.tba"`, `#r ".../GhLaRhino8.tba"`, `#r ".../TbGh21.tba"`). Always run `g1_start(slot=...)`, `#r` only `.dll` assemblies (`Grasshopper.dll`, `GH_IO.dll`, `VisualARQ.Script.dll`, `Lands.Script.dll`), and reflect `GhVa*`/`GhLa*`/`TB_*` types from `AppDomain.CurrentDomain.GetAssemblies()` (or emit via `Instances.ComponentServer.EmitObject(guid)`).
- **Shared `TB_BakeComponent` Contract**: Both VisualARQ `VA_BakeComponent` and Lands Design `GhLaBakeComponent` inherit from `TbGh21.tba`'s `TB_BakeComponent`. Solving/baking on a detached `new GH_Document()` fails (`eNoDatabase` in Lands; `0` outputs in VisualARQ) — attach to `Instances.ActiveCanvas.Document`, wrap style/species names in `new GH_String(name)` (raw `string`/`Guid` return `false`), and diff `__rhino_doc__.Objects` GUIDs around `BakeGeometry` (which appends `Guid.Empty`).
- **Per-Plugin Cleanup & Canvas Safety**: `GhLa*` components tolerate synchronous `ghDoc.RemoveObject(comp, false)` in a `finally` block (`/lands-design`), whereas `GhVa30` defers `GhRxImpDefinition.bakeEnd()` until `run_csharp` exits — removing or disposing baked `GhVa*` components in the same `run_csharp` call crashes Rhino 8 (`0xC0000005`). Track emitted `InstanceGuid`s in Call 1, exit `run_csharp`, then query committed GUIDs and remove only tracked components via `ghDoc.RemoveObject(o, false)` in Call 2 (reserve `g1_clear_canvas(confirm=true)` strictly for dedicated disposable canvases; see `/visualarq`).
