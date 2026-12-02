#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AutoCAD Hybrid MCP Server (`autocad-mcp` v1.1.0).

Zero-extra-dependency JSON-RPC 2.0 `stdio` MCP server bridging:
1. Headless AutoCAD Core Engine Console (`accoreconsole.exe` on Windows,
   `accoreconsole` on macOS) for deterministic Stage-0 `.dwg`/`.dxf`
   auditing, purging, selective OVERKILL, XRef assembly, and DXF export.
2. Live AutoCAD GUI Windows COM (`AutoCAD.Application`) via PowerShell.
3. Optional `ezdxf` fast inspection with malformed-`OBJECTS` DXF recovery.
"""

from __future__ import annotations

from collections import Counter
import glob
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Dict, List, Optional

sys.dont_write_bytecode = True

SERVER_NAME = "autocad-mcp"
SERVER_VERSION = "1.1.0"
PROTOCOL_VERSION = "2024-11-05"


def find_accoreconsole() -> Optional[str]:
    """Locate the newest installed AutoCAD `accoreconsole` binary."""
    env_path = os.environ.get("AUTOCAD_CORE_CONSOLE")
    if env_path and os.path.isfile(env_path):
        return env_path
    if sys.platform == "win32":
        patterns = [
            r"C:\Program Files\Autodesk\AutoCAD *\accoreconsole.exe",
            r"C:\Program Files\Autodesk\AutoCAD LT *\accoreconsole.exe",
        ]
    elif sys.platform == "darwin":
        patterns = [
            "/Applications/Autodesk/AutoCAD */AutoCAD *.app/"
            "Contents/MacOS/accoreconsole",
            "/Applications/Autodesk/AutoCAD LT */AutoCAD LT *.app/"
            "Contents/MacOS/accoreconsole",
        ]
    else:
        patterns = []

    for pat in patterns:
        for path in sorted(glob.glob(pat), reverse=True):
            if os.path.isfile(path):
                return path
    return shutil.which("accoreconsole")


def _decode_console_bytes(raw: bytes) -> str:
    if not raw:
        return ""
    if b"\x00" in raw[:80]:
        return raw.decode("utf-16-le", errors="replace")
    return raw.decode("utf-8", errors="replace")


def _lisp_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def run_accoreconsole(
    dwg_path: str,
    script_body: str,
    *,
    timeout_sec: int = 120,
    out_dxf_path: Optional[str] = None,
    out_dwg_path: Optional[str] = None,
    overwrite_source: bool = False,
    read_json_name: Optional[str] = None,
    extra_files: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Execute an AutoCAD script headlessly via `accoreconsole` inside an
    ASCII staging directory (safe for Unicode/Thai/CJK paths and read-only
    sources). Supports `__WORK_DIR__` placeholder (forward slashes) inside
    `script_body` and `extra_files`.
    """
    core_exe = find_accoreconsole()
    if not core_exe:
        return {
            "ok": False,
            "error": (
                "accoreconsole not found under standard Autodesk install "
                "paths or AUTOCAD_CORE_CONSOLE."
            ),
        }

    src_abs = os.path.abspath(dwg_path)
    if not os.path.isfile(src_abs):
        return {"ok": False, "error": f"Drawing file not found: {src_abs}"}

    ext = os.path.splitext(src_abs)[1].lower() or ".dwg"
    work_dir = tempfile.mkdtemp(prefix="acad_mcp_")
    try:
        staged_in = os.path.join(work_dir, f"input{ext}")
        staged_scr = os.path.join(work_dir, "run.scr")
        staged_dxf = os.path.join(work_dir, "out_clean.dxf")
        staged_dwg = os.path.join(work_dir, "out_clean.dwg")

        shutil.copy2(src_abs, staged_in)

        work_posix = work_dir.replace("\\", "/")
        if extra_files:
            for fname, content in extra_files.items():
                fpath = os.path.join(work_dir, fname)
                with open(fpath, "w", encoding="utf-8") as ef:
                    ef.write(content.replace("__WORK_DIR__", work_posix))

        rendered_body = script_body.replace("__WORK_DIR__", work_posix)
        lines = ["FILEDIA", "0", "CMDECHO", "0"]
        for raw_line in rendered_body.splitlines():
            if raw_line.strip():
                lines.append(raw_line)

        if out_dxf_path:
            lines.extend(["_.DXFOUT", f'"{staged_dxf}"', "16"])
        if out_dwg_path or overwrite_source:
            lines.extend(["_.SAVEAS", "", f'"{staged_dwg}"'])

        with open(staged_scr, "w", encoding="ascii", errors="replace") as f:
            f.write("\n".join(lines) + "\n")

        cmd = [core_exe, "/i", staged_in, "/s", staged_scr]
        if sys.platform == "win32":
            cmd.extend(["/l", "en-US"])

        proc = subprocess.run(
            cmd,
            cwd=work_dir,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout_sec,
            check=False,
        )
        stdout_txt = _decode_console_bytes(proc.stdout + proc.stderr)

        exported_dxf = None
        if out_dxf_path and os.path.isfile(staged_dxf):
            dest_dxf = os.path.abspath(out_dxf_path)
            os.makedirs(os.path.dirname(dest_dxf), exist_ok=True)
            shutil.move(staged_dxf, dest_dxf)
            exported_dxf = dest_dxf

        exported_dwg = None
        if (out_dwg_path or overwrite_source) and os.path.isfile(staged_dwg):
            dest_dwg = (
                src_abs
                if overwrite_source
                else os.path.abspath(str(out_dwg_path))
            )
            os.makedirs(os.path.dirname(dest_dwg), exist_ok=True)
            shutil.move(staged_dwg, dest_dwg)
            exported_dwg = dest_dwg

        json_payload = None
        if read_json_name:
            jpath = os.path.join(work_dir, read_json_name)
            if os.path.isfile(jpath):
                with open(jpath, "rb") as jf:
                    jbytes = jf.read()
                for enc in ("utf-8", "cp874", "cp1252"):
                    try:
                        decoded = jbytes.decode(enc)
                        json_payload = (
                            json.loads(decoded)
                            if read_json_name.endswith(".json")
                            else decoded
                        )
                        break
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        continue

        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "core_console": core_exe,
            "source_file": src_abs,
            "exported_dxf": exported_dxf,
            "exported_dwg": exported_dwg,
            "json_payload": json_payload,
            "log_tail": stdout_txt[-4000:],
            "raw_log": stdout_txt,
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "error": f"accoreconsole timed out after {timeout_sec}s",
        }
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def run_powershell_com(ps_body: str, timeout_sec: int = 20) -> Dict[str, Any]:
    """Run a PowerShell snippet bridging to live AutoCAD Windows COM."""
    if sys.platform != "win32":
        return {
            "ok": False,
            "error": (
                "Live Windows COM requires Windows AutoCAD GUI; use "
                "headless accoreconsole or ezdxf tools on macOS/Linux."
            ),
        }
    header = "\n".join([
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8",
        "$ErrorActionPreference = 'Stop'",
        "function Get-LiveAcad {",
        "    $progs = @(",
        "        'AutoCAD.Application',",
        "        'AutoCAD.Application.26',",
        "        'AutoCAD.Application.25',",
        "        'AutoCAD.Application.24'",
        "    )",
        "    foreach ($prog in $progs) {",
        "        try {",
        "            return [System.Runtime.InteropServices.Marshal]::"
        "GetActiveObject($prog)",
        "        } catch {}",
        "    }",
        "    return $null",
        "}",
    ])
    full_ps = header + "\n" + ps_body
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", full_ps],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout_sec,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "error": (
                f"AutoCAD COM timed out after {timeout_sec}s. AutoCAD may be "
                "mid-prompt or displaying a modal dialog; send single-line "
                "commands or clear the active prompt."
            ),
        }
    out = proc.stdout.decode("utf-8", errors="replace").strip()
    err = proc.stderr.decode("utf-8", errors="replace").strip()
    if proc.returncode != 0:
        msg = err or out or f"PowerShell exited {proc.returncode}"
        if "0x80010001" in msg or "RPC_E_CALL_REJECTED" in msg:
            msg += (
                " (Hint: AutoCAD is mid-prompt or busy; inspect command bar "
                "via /xmouse and satisfy or ESC the pending prompt.)"
            )
        return {"ok": False, "error": msg}
    if not out:
        return {"ok": True}
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return {"ok": True, "raw": out}


def tool_acad_status() -> Dict[str, Any]:
    core_exe = find_accoreconsole()
    ezdxf_ver = None
    try:
        import ezdxf  # type: ignore

        ezdxf_ver = getattr(ezdxf, "__version__", "installed")
    except ImportError:
        ezdxf_ver = None

    if sys.platform == "win32":
        com_info = run_powershell_com("\n".join([
            "$procs = @(Get-Process acad -ErrorAction SilentlyContinue |",
            "    Select-Object -ExpandProperty Id)",
            "$acad = Get-LiveAcad",
            "if ($null -eq $acad) {",
            "    @{",
            "        ok = $true",
            "        acad_pids = $procs",
            "        live_com_connected = $false",
            "        note = 'AutoCAD COM unavailable (Start tab or closed).'",
            "    } | ConvertTo-Json -Compress",
            "} else {",
            "    $active = $null",
            "    $docCount = 0",
            "    try {",
            "        $docCount = $acad.Documents.Count",
            "        if ($docCount -gt 0) {",
            "            $d = $acad.ActiveDocument",
            "            $active = @{",
            "                name = $d.Name",
            "                full_name = $d.FullName",
            "                layers = $d.Layers.Count",
            "                blocks = $d.Blocks.Count",
            "                modelspace_count = $d.ModelSpace.Count",
            "            }",
            "        }",
            "    } catch {}",
            "    @{",
            "        ok = $true",
            "        acad_pids = $procs",
            "        live_com_connected = $true",
            "        acad_version = $acad.Version",
            "        documents_open = $docCount",
            "        active_document = $active",
            "    } | ConvertTo-Json -Depth 4 -Compress",
            "}",
        ]))
    else:
        com_info = {
            "ok": True,
            "acad_pids": [],
            "live_com_connected": False,
            "note": "Non-Windows OS: using headless accoreconsole / ezdxf.",
        }

    com_info["accoreconsole"] = core_exe
    com_info["accoreconsole_ready"] = bool(
        core_exe and os.path.isfile(core_exe)
    )
    com_info["ezdxf_version"] = ezdxf_ver
    return com_info


def _read_dxf_resilient(dxf_path: str):
    """Read DXF via `ezdxf`, recovering from malformed `OBJECTS` tails."""
    import ezdxf  # type: ignore

    try:
        return ezdxf.readfile(dxf_path), False
    except Exception:
        with open(dxf_path, "r", encoding="utf-8", errors="ignore") as f:
            raw = f.read()
        marker = "\n  0\nSECTION\n  2\nOBJECTS\n"
        idx = raw.find(marker)
        if idx == -1:
            raise
        trimmed = raw[:idx] + "\n  0\nEOF\n"
        return ezdxf.read(io.StringIO(trimmed)), True


def _inspect_dxf_via_ezdxf(dxf_path: str) -> Dict[str, Any]:
    doc, trimmed_objects = _read_dxf_resilient(dxf_path)
    msp = doc.modelspace()
    layer_counts: Counter = Counter()
    type_counts: Counter = Counter()
    blk_counts: Counter = Counter()
    origin_outliers = 0
    far_projected = 0

    for ent in msp:
        dxftype = ent.dxftype()
        type_counts[dxftype] += 1
        layer_counts[ent.dxf.layer] += 1
        if dxftype == "INSERT":
            blk_counts[ent.dxf.name] += 1
            ins = ent.dxf.insert
            if abs(ins.x) <= 100.0 and abs(ins.y) <= 100.0:
                origin_outliers += 1
            elif abs(ins.x) > 10000.0 or abs(ins.y) > 10000.0:
                far_projected += 1

    layers = [
        {
            "name": lay.dxf.name,
            "on": lay.is_on(),
            "frozen": lay.is_frozen(),
            "entities": layer_counts.get(lay.dxf.name, 0),
        }
        for lay in doc.layers
    ]
    all_blk_names = [
        b.name for b in doc.blocks if not b.name.startswith("*")
    ]
    xrefs = [b.name for b in doc.blocks if b.is_xref]
    unused_blocks = [b for b in all_blk_names if blk_counts.get(b, 0) == 0]

    return {
        "ok": True,
        "backend": "ezdxf",
        "recovered_malformed_objects_tail": trimmed_objects,
        "file": os.path.abspath(dxf_path),
        "dxfversion": doc.dxfversion,
        "modelspace_count": len(msp),
        "layer_count": len(layers),
        "layers": sorted(layers, key=lambda x: -x["entities"])[:80],
        "entity_types": dict(type_counts.most_common()),
        "top_blocks": dict(blk_counts.most_common(30)),
        "total_named_blocks": len(all_blk_names),
        "unreferenced_named_blocks": len(unused_blocks),
        "xrefs": xrefs,
        "origin_insert_outliers_within_100m": origin_outliers,
        "far_projected_inserts": far_projected,
    }


def tool_acad_inspect_dwg(dwg_path: str) -> Dict[str, Any]:
    abs_path = os.path.abspath(dwg_path)
    if not os.path.isfile(abs_path):
        return {"ok": False, "error": f"File not found: {abs_path}"}

    if abs_path.lower().endswith(".dxf"):
        try:
            return _inspect_dxf_via_ezdxf(abs_path)
        except Exception:  # nosec B110
            pass

    inspect_lines = "\n".join([
        '(setq xref_names \'() blk_total 0 br (tblnext "BLOCK" T))',
        '(while br (setq bn (cdr (assoc 2 br)) bf (cdr (assoc 70 br)))',
        '(if (= (logand bf 4) 4) (setq xref_names (cons bn xref_names)))',
        '(if (/= (substr bn 1 1) "*") (setq blk_total (1+ blk_total)))'
        ' (setq br (tblnext "BLOCK")))',
        '(setq sa (ssget "_X") na (if sa (sslength sa) 0))',
        '(setq so (ssget "_X" \'((0 . "INSERT") (-4 . "<AND")'
        ' (-4 . ">=") (10 -100.0 -100.0 -1e99)'
        ' (-4 . "<=") (10 100.0 100.0 1e99) (-4 . "AND>"))))',
        '(setq no (if so (sslength so) 0) ll \'() lr (tblnext "LAYER" T))',
        '(while lr (setq ll (cons lr ll) lr (tblnext "LAYER")))',
        '(setq fh (open "__WORK_DIR__/inspect.tsv" "w"))',
        '(write-line (strcat "META\\t" (itoa (length ll)) "\\t" (itoa na)'
        ' "\\t" (itoa blk_total) "\\t" (itoa no)) fh)',
        '(foreach x (reverse xref_names)'
        ' (write-line (strcat "XREF\\t" x) fh))',
        '(foreach lr (reverse ll)'
        ' (setq ln (cdr (assoc 2 lr)) col (cdr (assoc 62 lr))'
        ' lf (cdr (assoc 70 lr)) sl (ssget "_X" (list (cons 8 ln)))'
        ' cn (if sl (sslength sl) 0))'
        ' (write-line (strcat "LYR\\t" (if (> col 0) "1" "0") "\\t"'
        ' (if (= (logand lf 1) 1) "1" "0") "\\t" (itoa cn) "\\t" ln) fh))',
        '(close fh) (princ)',
    ])
    res = run_accoreconsole(
        abs_path,
        inspect_lines,
        timeout_sec=120,
        read_json_name="inspect.tsv",
    )
    res.pop("raw_log", None)
    raw_tsv = res.pop("json_payload", None)
    if isinstance(raw_tsv, str) and "META\t" in raw_tsv:
        meta = {
            "layers": 0,
            "total_entities": 0,
            "named_blocks": 0,
            "origin_insert_outliers": 0,
        }
        xrefs: List[str] = []
        layers_list: List[Dict[str, Any]] = []
        for line in raw_tsv.splitlines():
            parts = line.split("\t")
            if parts[0] == "META" and len(parts) >= 5:
                meta = {
                    "layers": int(parts[1]),
                    "total_entities": int(parts[2]),
                    "named_blocks": int(parts[3]),
                    "origin_insert_outliers": int(parts[4]),
                }
            elif parts[0] == "XREF" and len(parts) >= 2:
                xrefs.append(parts[1])
            elif parts[0] == "LYR" and len(parts) >= 5:
                layers_list.append({
                    "name": parts[4],
                    "on": parts[1] == "1",
                    "frozen": parts[2] == "1",
                    "entities": int(parts[3]),
                })
        return {
            "ok": True,
            "backend": "accoreconsole",
            "file": abs_path,
            **meta,
            "xrefs": xrefs,
            "layers_sorted": sorted(
                layers_list, key=lambda x: -x["entities"]
            ),
        }
    res["ok"] = False
    res.setdefault(
        "error", "Failed to read inspect.tsv from accoreconsole work_dir"
    )
    return res


def tool_acad_run_script(
    dwg_path: str,
    script_lines: List[str],
    out_dxf_path: Optional[str] = None,
    out_dwg_path: Optional[str] = None,
    overwrite_source: bool = False,
    timeout_sec: int = 120,
) -> Dict[str, Any]:
    body = "\n".join(script_lines)
    res = run_accoreconsole(
        dwg_path,
        body,
        timeout_sec=timeout_sec,
        out_dxf_path=out_dxf_path,
        out_dwg_path=out_dwg_path,
        overwrite_source=overwrite_source,
    )
    res.pop("raw_log", None)
    return res


def tool_acad_stage0_clean(
    dwg_path: str,
    out_dxf_path: str,
    out_dwg_path: Optional[str] = None,
    run_audit: bool = True,
    purge_passes: int = 3,
    delete_origin_outliers: bool = True,
    origin_outlier_radius: float = 100.0,
    delete_layers: Optional[List[str]] = None,
    overkill_layers: Optional[List[str]] = None,
    timeout_sec: int = 180,
) -> Dict[str, Any]:
    """
    Deterministic Stage-0 `.dwg` Cleaner via `accoreconsole`:
    - Preserves raw coordinates & Z elevations (never moves/rotates/flattens).
    - Keeps symbol `INSERT`s and elevation `TEXT`s unexploded.
    - Optionally deletes `(0, 0)` origin block outliers (`|x|,|y| <= R`).
    - Runs `_AUDIT Y`, multi-pass `-PURGE ALL` & `REGAPPS`, optional selective
      `_-OVERKILL` on specified 2D layers, and exports R2018 ASCII `.dxf`.
    """
    cmds: List[str] = []
    r_val = abs(float(origin_outlier_radius))

    if delete_origin_outliers and r_val > 0.0:
        cmds.append(
            f'(progn (setq ss (ssget "_X" \'((0 . "INSERT") (-4 . "<AND") '
            f'(-4 . ">=") (10 -{r_val:.4f} -{r_val:.4f} -1e99) '
            f'(-4 . "<=") (10 {r_val:.4f} {r_val:.4f} 1e99) (-4 . "AND>")))) '
            '(if ss (progn (setq i 0) (repeat (sslength ss) '
            '(entdel (ssname ss i)) (setq i (1+ i))) '
            '(princ (strcat "\\nDELETED_ORIGIN_OUTLIERS=" '
            '(itoa (sslength ss)) "\\n"))) '
            '(princ "\\nDELETED_ORIGIN_OUTLIERS=0\\n")) (princ))'
        )

    if delete_layers:
        for lay in delete_layers:
            esc = _lisp_escape(lay)
            cmds.append(
                f'(progn (setq ss (ssget "_X" (list (cons 8 "{esc}")))) '
                '(if ss (progn (setq i 0) (repeat (sslength ss) '
                '(entdel (ssname ss i)) (setq i (1+ i))) '
                f'(princ (strcat "\\nDELETED_LAYER[{esc}]=" '
                '(itoa (sslength ss)) "\\n")))) (princ))'
            )

    if overkill_layers:
        layer_csv = ",".join(_lisp_escape(lay) for lay in overkill_layers)
        cmds.append(
            f'(progn (setq ss (ssget "_X" (list (cons 8 "{layer_csv}")))) '
            '(if ss (command "_.-OVERKILL" ss "" "_Done") '
            '(princ "\\nOVERKILL_EMPTY\\n")) (princ))'
        )

    if run_audit:
        cmds.extend(["_AUDIT", "Y"])

    for _ in range(max(0, int(purge_passes))):
        cmds.extend(["_-PURGE", "ALL", "*", "N"])
        cmds.extend(["_-PURGE", "REGAPPS", "*", "N"])

    res = run_accoreconsole(
        dwg_path,
        "\n".join(cmds),
        timeout_sec=timeout_sec,
        out_dxf_path=out_dxf_path,
        out_dwg_path=out_dwg_path,
        overwrite_source=False,
    )
    res.pop("raw_log", None)
    return res


def tool_acad_bma_stage0_clean(
    dwg_path: str,
    out_dxf_path: str,
    out_dwg_path: Optional[str] = None,
    run_audit: bool = True,
    purge_passes: int = 3,
    delete_origin_outliers: bool = True,
    origin_outlier_radius: float = 100.0,
    delete_layers: Optional[List[str]] = None,
    overkill_layers: Optional[List[str]] = None,
    timeout_sec: int = 180,
) -> Dict[str, Any]:
    """Backward-compatible alias delegating to `tool_acad_stage0_clean`."""
    return tool_acad_stage0_clean(
        dwg_path=dwg_path,
        out_dxf_path=out_dxf_path,
        out_dwg_path=out_dwg_path,
        run_audit=run_audit,
        purge_passes=purge_passes,
        delete_origin_outliers=delete_origin_outliers,
        origin_outlier_radius=origin_outlier_radius,
        delete_layers=delete_layers,
        overkill_layers=overkill_layers,
        timeout_sec=timeout_sec,
    )


def tool_acad_live_command(command: str) -> Dict[str, Any]:
    import base64

    normalized = command.replace("\r\n", "\r").replace("\n", "\r")
    if not normalized.endswith("\r"):
        normalized += "\r"
    cmd_b64 = base64.b64encode(normalized.encode("utf-8")).decode("ascii")
    return run_powershell_com("\n".join([
        "$acad = Get-LiveAcad",
        "if ($null -eq $acad -or $acad.Documents.Count -eq 0) {",
        "    @{",
        "        ok = $false",
        "        error = 'No active drawing open in AutoCAD GUI COM.'",
        "    } | ConvertTo-Json -Compress",
        "    exit 0",
        "}",
        "$doc = $acad.ActiveDocument",
        "$bytes = [System.Convert]::FromBase64String('" + cmd_b64 + "')",
        "$cmd = [System.Text.Encoding]::UTF8.GetString($bytes)",
        "$doc.SendCommand($cmd)",
        "@{ ok = $true; doc_name = $doc.Name; sent = $cmd } |",
        "    ConvertTo-Json -Compress",
    ]))


def tool_acad_live_save_dxf(out_dxf_path: str) -> Dict[str, Any]:
    dest = os.path.abspath(out_dxf_path)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    dest_posix = dest.replace("\\", "/")
    cmd = f'_FILEDIA 0 _.DXFOUT "{dest_posix}" 16 _FILEDIA 1\r'
    res = tool_acad_live_command(cmd)
    if res.get("ok"):
        res["target_dxf"] = dest
    return res


def tool_acad_live_open(
    dwg_path: str, zoom_extents: bool = True
) -> Dict[str, Any]:
    import base64

    target = os.path.abspath(dwg_path)
    if not os.path.isfile(target):
        return {"ok": False, "error": f"File not found: {target}"}
    path_b64 = base64.b64encode(target.encode("utf-8")).decode("ascii")
    zoom_stmt = (
        '$doc.SendCommand("_TILEMODE 1 _ZOOM _E `r")' if zoom_extents else ""
    )
    return run_powershell_com("\n".join([
        "$acad = Get-LiveAcad",
        "if ($null -eq $acad) {",
        "    @{ ok = $false; error = 'AutoCAD GUI COM not running.' } |",
        "        ConvertTo-Json -Compress",
        "    exit 0",
        "}",
        "$bytes = [System.Convert]::FromBase64String('" + path_b64 + "')",
        "$path = [System.Text.Encoding]::UTF8.GetString($bytes)",
        "$doc = $acad.Documents.Open($path)",
        "Start-Sleep -Milliseconds 1000",
        zoom_stmt,
        "@{",
        "    ok = $true",
        "    name = $doc.Name",
        "    full_name = $doc.FullName",
        "    layers = $doc.Layers.Count",
        "    blocks = $doc.Blocks.Count",
        "    modelspace_count = $doc.ModelSpace.Count",
        "} | ConvertTo-Json -Compress",
    ]))


_STAGE0_PROPS: Dict[str, Any] = {
    "dwg_path": {
        "type": "string",
        "description": "Input .dwg or .dxf path.",
    },
    "out_dxf_path": {
        "type": "string",
        "description": "Output clean R2018 ASCII .dxf path.",
    },
    "out_dwg_path": {
        "type": "string",
        "description": "Optional clean .dwg output path.",
    },
    "run_audit": {"type": "boolean", "default": True},
    "purge_passes": {"type": "integer", "default": 3},
    "delete_origin_outliers": {"type": "boolean", "default": True},
    "origin_outlier_radius": {
        "type": "number",
        "default": 100.0,
        "description": "Half-box radius around (0,0) for stray INSERT purge.",
    },
    "delete_layers": {"type": "array", "items": {"type": "string"}},
    "overkill_layers": {
        "type": "array",
        "items": {"type": "string"},
        "description": "Optional 2D layer names for selective OVERKILL.",
    },
    "timeout_sec": {"type": "integer", "default": 180},
}


MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "acad_status",
        "description": (
            "Check AutoCAD headless accoreconsole availability, running "
            "acad PIDs, live Windows COM active document telemetry, and "
            "ezdxf status."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "acad_inspect_dwg",
        "description": (
            "Inspect any .dwg or .dxf (read-only): returns layer and entity "
            "counts, block & XRef inventory, ModelSpace count, and (0,0) "
            "origin INSERT outlier count."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "dwg_path": {
                    "type": "string",
                    "description": "Path to .dwg or .dxf file.",
                }
            },
            "required": ["dwg_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "acad_run_script",
        "description": (
            "Run AutoCAD commands or AutoLISP on an isolated copy of a "
            ".dwg/.dxf via headless accoreconsole, optionally exporting "
            "R2018 ASCII .dxf and/or .dwg."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "dwg_path": {
                    "type": "string",
                    "description": "Input .dwg or .dxf path.",
                },
                "script_lines": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Lines of AutoCAD commands or AutoLISP.",
                },
                "out_dxf_path": {
                    "type": "string",
                    "description": "Optional output ASCII .dxf path (R2018).",
                },
                "out_dwg_path": {
                    "type": "string",
                    "description": "Optional output .dwg path.",
                },
                "overwrite_source": {
                    "type": "boolean",
                    "default": False,
                    "description": "Overwrite dwg_path in place if true.",
                },
                "timeout_sec": {"type": "integer", "default": 120},
            },
            "required": ["dwg_path", "script_lines"],
            "additionalProperties": False,
        },
    },
    {
        "name": "acad_stage0_clean",
        "description": (
            "Run deterministic Stage-0 pre-clean on a copy of a .dwg via "
            "headless accoreconsole: strip (0,0) outlier INSERTs & junk "
            "layers, run _AUDIT Y, multi-pass -PURGE ALL/REGAPPS, selective "
            "OVERKILL on safe 2D layers, and export R2018 ASCII .dxf without "
            "shifting projected coordinates or exploding survey points."
        ),
        "inputSchema": {
            "type": "object",
            "properties": _STAGE0_PROPS,
            "required": ["dwg_path", "out_dxf_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "acad_bma_stage0_clean",
        "description": (
            "Backward-compatible alias for acad_stage0_clean (Stage-0 "
            "headless DWG pre-clean and 16-decimal R2018 ASCII DXF export)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": _STAGE0_PROPS,
            "required": ["dwg_path", "out_dxf_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "acad_live_command",
        "description": (
            "Send an atomic command string to the active open drawing in "
            "AutoCAD GUI via Windows COM SendCommand."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": (
                        "Single-line space-delimited AutoCAD command or "
                        "_.SCRIPT <posix_path> call."
                    ),
                }
            },
            "required": ["command"],
            "additionalProperties": False,
        },
    },
    {
        "name": "acad_live_save_dxf",
        "description": (
            "Export the currently active drawing in AutoCAD GUI to an R2018 "
            "ASCII .dxf file."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "out_dxf_path": {
                    "type": "string",
                    "description": "Target output .dxf path.",
                }
            },
            "required": ["out_dxf_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "acad_live_open",
        "description": (
            "Open a .dwg or .dxf file directly inside the live AutoCAD GUI "
            "window via Windows COM Documents.Open and optionally Zoom "
            "Extents."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "dwg_path": {
                    "type": "string",
                    "description": "Path to .dwg or .dxf file to open.",
                },
                "zoom_extents": {"type": "boolean", "default": True},
            },
            "required": ["dwg_path"],
            "additionalProperties": False,
        },
    },
]


def dispatch_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "acad_status":
        return tool_acad_status()
    if name == "acad_inspect_dwg":
        return tool_acad_inspect_dwg(str(args["dwg_path"]))
    if name == "acad_run_script":
        return tool_acad_run_script(
            dwg_path=str(args["dwg_path"]),
            script_lines=[str(x) for x in args["script_lines"]],
            out_dxf_path=args.get("out_dxf_path"),
            out_dwg_path=args.get("out_dwg_path"),
            overwrite_source=bool(args.get("overwrite_source", False)),
            timeout_sec=int(args.get("timeout_sec", 120)),
        )
    if name in ("acad_stage0_clean", "acad_bma_stage0_clean"):
        return tool_acad_stage0_clean(
            dwg_path=str(args["dwg_path"]),
            out_dxf_path=str(args["out_dxf_path"]),
            out_dwg_path=args.get("out_dwg_path"),
            run_audit=bool(args.get("run_audit", True)),
            purge_passes=int(args.get("purge_passes", 3)),
            delete_origin_outliers=bool(
                args.get("delete_origin_outliers", True)
            ),
            origin_outlier_radius=float(
                args.get("origin_outlier_radius", 100.0)
            ),
            delete_layers=args.get("delete_layers"),
            overkill_layers=args.get("overkill_layers"),
            timeout_sec=int(args.get("timeout_sec", 180)),
        )
    if name == "acad_live_command":
        return tool_acad_live_command(str(args["command"]))
    if name == "acad_live_save_dxf":
        return tool_acad_live_save_dxf(str(args["out_dxf_path"]))
    if name == "acad_live_open":
        return tool_acad_live_open(
            dwg_path=str(args["dwg_path"]),
            zoom_extents=bool(args.get("zoom_extents", True)),
        )
    return {"ok": False, "error": f"Unknown tool: {name}"}


def handle_jsonrpc(req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    method = req.get("method", "")
    req_id = req.get("id")
    params = req.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": (
                    params.get("protocolVersion") or PROTOCOL_VERSION
                ),
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": SERVER_VERSION,
                },
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}
    if method == "tools/call":
        tname = str(params.get("name", ""))
        targs = params.get("arguments") or {}
        try:
            payload = dispatch_tool(tname, targs)
            txt = json.dumps(payload, ensure_ascii=False)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": txt}],
                    "isError": not bool(payload.get("ok", True)),
                },
            }
        except Exception as exc:
            err_txt = json.dumps({"ok": False, "error": str(exc)})
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": err_txt}],
                    "isError": True,
                },
            }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> None:
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) >= 3 and sys.argv[1] == "--call":
        tname = sys.argv[2]
        targs = json.loads(sys.argv[3]) if len(sys.argv) >= 4 else {}
        out = dispatch_tool(tname, targs)
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle_jsonrpc(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
