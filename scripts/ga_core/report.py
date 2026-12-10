"""Deliverable reports: result.json, mapping.csv, checks.json, caption, README."""
from __future__ import annotations

import csv
import os
import platform
import re
import sys

from .util import now_iso, sha256_file, write_json, fmt_num

VERSION = "1.0.0"

CONTRACT_HINTS = [
    ("mapping", ("map", "mapping", "provenance", "lineage", "source_map", "trace")),
    ("checks", ("check", "preflight", "validate", "verify")),
    ("caption", ("caption", "legend_text", "description")),
    ("preview", ("png", "preview", "raster", "image", "screenshot")),
    ("print", ("pdf", "print", "export", "final")),
    ("editable", ("svg", "editable", "vector", "graphic", "figure", "diagram")),
    ("spec", ("spec", "model", "json")),
    ("result", ("result", "report", "manifest")),
]


def contract_fields(contract):
    if not contract:
        return []
    if isinstance(contract, dict):
        for key in ("fields", "required", "keys"):
            if isinstance(contract.get(key), (dict, list)):
                return contract_fields(contract[key])
        return [str(k) for k in contract.keys()]
    if isinstance(contract, list):
        names = []
        for it in contract:
            if isinstance(it, dict):
                names.append(str(it.get("name") or it.get("field") or it.get("path") or ""))
            else:
                names.append(str(it))
        return [n for n in names if n]
    if isinstance(contract, str):
        return [n.strip() for n in re.split(r"[,\n;]", contract) if n.strip()]
    return []


def map_contract(fields, outputs):
    """Assign each contract field to an artifact, or leave it null with a reason."""
    assigned = {}
    for f in fields:
        low = f.lower()
        base = os.path.basename(low)
        suf = os.path.splitext(base)[1]
        hit = None
        if suf == ".svg":
            hit = "editable"
        elif suf in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
            hit = "preview"
        elif suf == ".pdf":
            hit = "print"
        elif suf in (".csv", ".tsv"):
            hit = "mapping"
        elif suf == ".txt":
            hit = "caption"
        elif suf == ".json":
            if "result" in base:
                hit = "result"
            elif "spec" in base or "figure" in base:
                hit = "spec"
            else:
                hit = "checks"
        if hit is None:
            for out_key, words in CONTRACT_HINTS:
                if any(w in low for w in words):
                    hit = out_key
                    break
        if hit and outputs.get(hit):
            assigned[f] = outputs[hit]
        else:
            assigned[f] = None
    return assigned


def elements_for_mapping(scene):
    rows = []
    for e in scene.elements:
        src = e.get("source") or {}
        rows.append({
            "element_id": e.get("id"),
            "panel": e.get("panel") or "",
            "kind": e.get("kind") or e.get("op"),
            "label": (e.get("label") or "")[:80],
            "value": fmt_num(e["value"]) if e.get("value") is not None else "",
            "unit": (e.get("unit") or ""),
            "relation": e.get("relation") or "",
            "source_ref": src.get("ref") or "",
            "source_file": src.get("file") or "",
            "page": src.get("page") or "",
            "row": src.get("row") or "",
            "column": src.get("column") or "",
            "quote": (src.get("quote") or "")[:160],
        })
    return rows


def write_mapping_csv(path, rows):
    cols = ["element_id", "panel", "kind", "label", "value", "unit", "relation",
            "source_ref", "source_file", "page", "row", "column", "quote"]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in cols})


def write_preflight(path, checks, artifacts):
    files = []
    for name, p in artifacts.items():
        if p and os.path.exists(p):
            files.append({"role": name, "path": os.path.basename(p),
                          "bytes": os.path.getsize(p), "sha256": sha256_file(p)})
    doc = {"all_pass": bool(checks.get("all_pass")),
           "counts": checks.get("counts"),
           "checks": [{"id": i["id"], "required": i["required"],
                       "measured": i["measured"], "pass": i["pass"]}
                      for i in checks.get("items", [])],
           "files": files,
           "generated_at": now_iso(),
           "tool": "ga-skill %s" % VERSION}
    write_json(path, doc)
    return doc


def write_caption(path, spec):
    fig = spec.get("figure") or {}
    caption = (fig.get("caption") or "").strip()
    auto = False
    if not caption:
        bits = [b for b in [(fig.get("title") or "").strip(),
                            (fig.get("takeaway") or "").strip()] if b]
        caption = " ".join(bits)
        auto = True
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(caption + "\n")
    return caption, auto


def write_readme(path, spec, scene_info, checks, artifacts, sources, uncertainty):
    fig = spec.get("figure") or {}
    L = []
    L.append("# %s" % (fig.get("title") or "Graphical abstract"))
    L.append("")
    parts = ["Canvas %s x %s mm at %s dpi."
             % (fmt_num(scene_info["width_mm"], 1), fmt_num(scene_info["height_mm"], 1),
                fig.get("dpi"))]
    if artifacts.get("editable"):
        parts.append("Editable source: `%s`." % os.path.basename(artifacts["editable"]))
    if artifacts.get("preview"):
        parts.append("Preview: `%s`." % os.path.basename(artifacts["preview"]))
    if artifacts.get("print"):
        parts.append("Print: `%s`." % os.path.basename(artifacts["print"]))
    L.append(" ".join(parts))
    L.append("")
    L.append("## Panels")
    panels = scene_info.get("panels", {})
    items = panels.items() if isinstance(panels, dict) else [(p.get("id"), p) for p in panels]
    for pid, p in items:
        L.append("- **%s** %s — role: %s" % (pid, p.get("title") or "", p.get("role") or "-"))
    L.append("")
    L.append("## How to edit")
    L.append("")
    L.append("Open the SVG in Illustrator/Inkscape: each panel is a group `panel-<id>`, "
             "with subgroups per z-class (`shape`, `connector`, `text`). Every label is a "
             "`<text>` node; `data-ga-source` on each element points at the source file.")
    L.append("")
    L.append("## Sources")
    for s in sources:
        L.append("- `%s` sha256 `%s`%s" % (s.get("name") or s.get("file"),
                                            (s.get("sha256") or "")[:16],
                                            (" p%s" % s["page"]) if s.get("page") else ""))
    L.append("")
    L.append("## Checks")
    counts = checks.get("counts", {})
    L.append("Pass %s, fail %s, unverified %s." % (counts.get("pass"), counts.get("fail"),
                                                  counts.get("unverified")))
    for item in checks.get("items", []):
        flag = "PASS" if item["pass"] is True else ("FAIL" if item["pass"] is False else "N/A ")
        L.append("- `%s` %s — required %s, measured %s" % (item["id"], flag,
                                                           item["required"], item["measured"]))
    if uncertainty:
        L.append("")
        L.append("## Uncertainty")
        for u in uncertainty:
            L.append("- " + str(u))
    L.append("")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")


def environment():
    deps = {}
    for mod in ("matplotlib", "numpy", "pandas", "PIL", "fitz", "fontTools", "openpyxl"):
        try:
            m = __import__(mod)
            deps[mod] = getattr(m, "__version__", "present")
        except Exception:
            deps[mod] = None
    return {"python": sys.version.split()[0], "platform": platform.platform(),
            "deps": deps, "tool": "ga-skill", "version": VERSION}


def build_result(case_id, spec, scene, info, checks, artifacts, sources,
                 mapping_rows, svg_hash, rebuild_hash, contract, status,
                 uncertainty, changes, limitations, caption_auto=False):
    fig = spec.get("figure") or {}
    outputs = {
        "editable": artifacts.get("editable"),
        "preview": artifacts.get("preview"),
        "print": artifacts.get("print"),
        "mapping": artifacts.get("mapping"),
        "checks": artifacts.get("checks"),
        "caption": artifacts.get("caption"),
        "spec": artifacts.get("spec"),
        "result": artifacts.get("result"),
    }
    fields = contract_fields(contract)
    assigned = map_contract(fields, outputs)
    contract_block = {}
    unresolved = []
    for f in fields:
        if f.lower() in ("status", "state", "case_id"):
            continue
        v = assigned.get(f)
        contract_block[f] = v
        if v is None:
            unresolved.append(f)
    arts = []
    for role, p in outputs.items():
        if p and os.path.exists(p):
            arts.append({"role": role, "path": os.path.relpath(p, os.path.dirname(p)),
                         "bytes": os.path.getsize(p), "sha256": sha256_file(p)})
    doc = {
        "case_id": case_id,
        "status": status,
        "summary": _summary(spec, scene, checks, status),
        "figure": {"title": fig.get("title"), "subtitle": fig.get("subtitle"),
                   "takeaway": fig.get("takeaway"),
                   "canvas_mm": [round(scene.w, 2), round(scene.h, 2)],
                   "dpi": fig.get("dpi"), "formats": fig.get("formats")},
        "outputs": outputs,
        "artifacts": arts,
        "contract": contract_block,
        "sources": sources,
        "evidence": {"values": len((spec.get("evidence") or {}).get("values") or []),
                     "entities": len((spec.get("evidence") or {}).get("entities") or []),
                     "elements": len(scene.elements)},
        "data_mapping": mapping_rows[:400],
        "panels": info.get("panels", {}),
        "checks": {"all_pass": checks.get("all_pass"), "counts": checks.get("counts"),
                   "blocking_failures": checks.get("blocking_failures"),
                   "unverified": checks.get("unverified"),
                   "items": checks.get("items")},
        "reproducibility": {"spec_sha256": sha256_file(artifacts["spec"]) if artifacts.get("spec") else None,
                            "svg_sha256": svg_hash, "rebuild_svg_sha256": rebuild_hash,
                            "identical_rebuild": svg_hash == rebuild_hash},
        "uncertainty": uncertainty,
        "changes": changes or [{"step": "build", "action": "rendered",
                                "detail": "no layout adjustment was needed; the figure "
                                          "was placed exactly as the spec asked"}],
        "limitations": limitations,
        "environment": environment(),
        "generated_at": now_iso(),
    }
    if unresolved:
        doc["contract_unresolved"] = unresolved
        doc["uncertainty"].append(
            "output_contract fields without a matching artifact: %s" % ", ".join(unresolved))
    return doc


def _summary(spec, scene, checks, status):
    fig = spec.get("figure") or {}
    n_panels = len(scene.panels)
    n_el = len(scene.elements)
    counts = checks.get("counts", {})
    return ("%s — %d-panel graphical abstract (%d traceable elements), canvas %.0fx%.0f mm. "
            "Checks: %s pass, %s fail, %s unverified. Status: %s." % (
                fig.get("title") or "untitled", n_panels, n_el, scene.w, scene.h,
                counts.get("pass"), counts.get("fail"), counts.get("unverified"), status))
