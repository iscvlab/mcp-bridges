# AutoCAD DWG / DXF / XRef Production Recipes (`ezdxf` + `accoreconsole`)

Reusable, project-agnostic Python (`ezdxf`) and AutoLISP (`accoreconsole`) recipes for resilient DXF recovery, lossless curve/hatch reconstruction, multilingual typography, and multi-slot XRef board verification.

---

## 1. Resilient Malformed-`OBJECTS` DXF Loader

Municipal, civil, and third-party CAD exports often contain corrupt dictionary handles inside the trailing `OBJECTS` section, crashing both `ezdxf.readfile()` and `ezdxf.recover.readfile()`. Truncating at `SECTION / 2 / OBJECTS` preserves 100% of `HEADER`, `TABLES`, `BLOCKS`, and `ENTITIES`:

```python
import io
import ezdxf


def read_dxf_resilient(dxf_path: str) -> ezdxf.document.Drawing:
    """Load an ASCII DXF, stripping corrupt trailing OBJECTS dictionaries if needed."""
    try:
        return ezdxf.readfile(dxf_path)
    except Exception:
        with open(dxf_path, "r", encoding="utf-8", errors="ignore") as f:
            raw = f.read()
        marker = "\n  0\nSECTION\n  2\nOBJECTS\n"
        idx = raw.find(marker)
        if idx == -1:
            raise
        return ezdxf.read(io.StringIO(raw[:idx] + "\n  0\nEOF\n"))
```

---

## 2. Lossless Bulge Hatches, Hairpin Despiking & Artificial Chord Guards

### A. World-Space Hatch Extraction (`ezdxf.path.from_hatch`) & 2-Vertex Bulge Expansion
Copying `HATCH` `ArcEdge`s manually without OCS/CCW sweep orientation inverts clockwise arcs into giant `> 300°` "balloon" solid fills, while 2-vertex closed bulge circles (`len(verts) == 2`) fail in downstream polyline viewers unless expanded to 4 vertices:

```python
import math
from ezdxf import path as ezpath


def expand_two_vertex_bulge_path(verts: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """Expand a 2-vertex closed bulge loop (circle/lens) into an exact 4-vertex bulge loop."""
    if len(verts) != 2:
        return verts
    out: list[tuple[float, float, float]] = []
    for i in range(2):
        x0, y0, b = verts[i]
        x1, y1, _ = verts[(i + 1) % 2]
        if abs(b) > 1e-7:
            mx = 0.5 * (x0 + x1) + b * 0.5 * (y1 - y0)
            my = 0.5 * (y0 + y1) - b * 0.5 * (x1 - x0)
            bh = b / (1.0 + math.sqrt(1.0 + b * b))
            out.extend([(x0, y0, bh), (mx, my, bh)])
        else:
            out.append((x0, y0, 0.0))
    return out


def emit_hatch_safe(target_msp, src_hatch, layer: str, color: int, solid: bool = True,
                    pattern: str = "ANSI31", scale: float = 8.0, angle: float = 45.0, flatten_tol: float = 0.15):
    """Copy a HATCH preserving exact OCS/ArcEdge orientation via ezdxf.path.from_hatch."""
    paths = list(ezpath.from_hatch(src_hatch))
    h = target_msp.add_hatch(color=int(color), dxfattribs={"layer": layer, "color": int(color)})
    if solid:
        h.set_solid_fill(color=int(color))
    else:
        h.set_pattern_fill(pattern, color=int(color), angle=angle, scale=scale)
    added = 0
    for p in paths:
        pts = [(float(v.x), float(v.y)) for v in p.flattening(flatten_tol)]
        if len(pts) >= 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-4:
            pts = pts[:-1]
        if len(pts) >= 3:
            h.paths.add_polyline_path(pts, is_closed=True)
            added += 1
    if added == 0:
        target_msp.delete_entity(h)
        return None
    return h
```

### B. Pinched Hairline Sliver Despiker (`despike_closed_xyb`)
Boolean offsets and GIS-to-CAD exports often leave pinched zero-width corridor spikes (`neck < max_neck` with long `detour > min_detour`) that create stray needles across adjacent roads:

```python
def despike_closed_xyb(
    pts_xyb: list[tuple[float, float, float]],
    max_neck: float = 1.8,
    min_detour: float = 8.0,
) -> list[tuple[float, float, float]]:
    """Iteratively remove pinched zero-width straight spikes while preserving curved bulge segments."""
    pts = list(pts_xyb)
    while len(pts) >= 6:
        n = len(pts)
        removed = False
        for k in (5, 4, 3, 2):
            if k >= n - 2:
                continue
            for i in range(n):
                j = (i + k) % n
                if math.hypot(pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]) >= max_neck:
                    continue
                if any(abs(pts[(i + s) % n][2]) >= 1e-6 for s in range(k)):
                    continue
                detour = sum(
                    math.hypot(
                        pts[(i + s + 1) % n][0] - pts[(i + s) % n][0],
                        pts[(i + s + 1) % n][1] - pts[(i + s) % n][1],
                    )
                    for s in range(k)
                )
                if detour > min_detour:
                    drop = {(i + s) % n for s in range(1, k)}
                    pts = [pt for idx, pt in enumerate(pts) if idx not in drop]
                    removed = True
                    break
            if removed:
                break
        if not removed:
            break
    return pts
```

### C. Sheet-Bounds Sub-Chain Splitting & Long Closing-Chord Guard
- **Sub-Chain Splitting**: When clipping a polyline to a sheet bounding box, split out-of-bounds spans into separate open sub-chains rather than dropping out-of-bounds vertices in place (which connects exit and re-entry points with false diagonal chords).
- **Artificial Closing-Chord Guard**: On open corridors or lakes accidentally flagged `closed=True` (`len(pts) >= 12`), if `closing_edge > max(abs_thresh, 8.0 * median_edge)`, emit `close=False` instead of slicing across the feature.

---

## 3. Multilingual / Thai Typography & Callout Clearance

### A. Pure AutoLISP `STYLE` Table Remapper (`tahoma.ttf` + Charset `56866`)
Legacy SHX fonts (`cordia.shx`, `browalia.shx`, `txt.shx`) display Thai/non-Latin strings as `???` when missing on target workstations. Remap all non-XRef styles cleanly in `accoreconsole` or `.scr`:

```lisp
(regapp "ACAD")
(setq sr (tblnext "STYLE" T))
(while sr
  (setq sn (cdr (assoc 2 sr)) sf (cdr (assoc 70 sr)))
  (if (and sn (/= sn "") (= (logand sf 1) 0) (not (wcmatch sn "*|*")))
    (progn
      (setq se (tblobjname "STYLE" sn) sed (entget se '("ACAD")))
      (setq sed (subst '(3 . "tahoma.ttf") (assoc 3 sed) sed))
      (if (assoc 4 sed) (setq sed (subst '(4 . "") (assoc 4 sed) sed)))
      (setq sed (vl-remove-if '(lambda (x) (= (car x) -3)) sed))
      (setq sed (append sed '((-3 ("ACAD" (1000 . "Tahoma") (1071 . 56866))))))
      (entmod sed)
    )
  )
  (setq sr (tblnext "STYLE"))
)
```

### B. Control-Code Sanitizer & Marker Callout Flip Rule
- Strip raw single-line codes (`%%U`, `%%O` → `""`; `%%D` → `°`; `%%P` → `±`; `%%C` → `Ø`) and extract MTEXT plain text via `ezdxf.tools.text.plain_mtext(...)` before re-emitting clean text.
- When placing `MTEXT` labels next to circular pin markers of radius `r`, anchor single pins with `attachment_point = 8` (`BOTTOM_CENTER`) at `(x, y + r + gap)` (`gap ≥ 1.5 * char_height`). When two pins sit close vertically (`|Δx| < text_width` and `|Δy| < 6 * char_height`), flip the lower pin to `attachment_point = 2` (`TOP_CENTER`) at `(x, y - r - gap)` so labels grow away from each other.

---

## 4. Multi-Slot XRef Sheet Compilation & Fit-to-Cell Transform

1. **Isolated Child Slot DWGs**: Compile each thematic layer slice into its own Model-Space `.dwg` (`_TILEMODE 1`, `_-XREF _D *`), asserting `DWG_entities == DXF_entities` and `0` stray `(0,0)` wrapper blocks via `accoreconsole`.
2. **Exact Detail Fit Transform**: Query compiled child `EXTMIN..EXTMAX` via `(rtos (car (getvar "EXTMIN")) 2 8)` and compute uniform scale and centered insertion for target cell inner box `[cx - W/2, cx + W/2] × [cy - H/2, cy + H/2]`:
   ```python
   scale = min(W / (xmax - xmin), H / (ymax - ymin))
   insert_x = cx - scale * 0.5 * (xmin + xmax)
   insert_y = cy - scale * 0.5 * (ymin + ymax)
   ```
3. **Thawing XRef Layers After Attach**: After `_-XREF _A`, clear negative color (off) and frozen/locked bits (`logand flags (~ 5)`) on matching `SLOT_*|*` layer records so every attached thematic map renders deterministically.
