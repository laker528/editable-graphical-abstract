"""Spec normalisation, validation and data binding.

The spec is the only thing the agent has to write: entities, relations, numbers
and their sources.  Everything geometric is derived here so that two runs of the
same spec produce the same file.
"""
from __future__ import annotations

import os
import re

from . import case as case_mod
from .layout import CANVAS_PRESETS
from .util import clean_text, fmt_num, split_label_unit

CHART_TYPES = ("bar", "grouped_bar", "line", "scatter", "heatmap")
NODE_SHAPES = ("roundrect", "ellipse", "hexagon", "diamond", "cell", "membrane",
               "protein", "device", "band", "text")
EDGE_KINDS = ("activate", "inhibit", "transform", "translocate", "bind", "flow")


def _col_letter(idx):
    s = ""
    idx = int(idx)
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        s = chr(65 + rem) + s
    return s


def defaults():
    return {
        "spec_version": "1.0",
        "figure": {
            "stem": "graphical_abstract",
            "canvas": {"preset": "double_column"},
            "dpi": 300,
            "formats": ["svg", "png", "pdf"],
            "title": "",
            "subtitle": "",
            "takeaway": "",
            "caption": "",
        },
        "style": {},
        "palette": "okabe_ito",
        "layout": {"template": "auto"},
        "panels": [],
        "legend": {"items": []},
        "annotations": [],
        "evidence": {"values": [], "entities": []},
        "provenance": {},
        "uncertainty": [],
    }


def _merge(base, patch):
    if isinstance(base, dict) and isinstance(patch, dict):
        out = dict(base)
        for k, v in patch.items():
            out[k] = _merge(base.get(k), v) if isinstance(v, dict) else v
        return out
    return patch if patch is not None else base


def normalize(spec, base_dir=None, digest=None):
    spec = _merge(defaults(), spec or {})
    fig = spec["figure"]
    canvas = fig.get("canvas") or {}
    preset = canvas.get("preset")
    if canvas.get("width_mm") and canvas.get("height_mm"):
        fig["width_mm"] = float(canvas["width_mm"])
        fig["height_mm"] = float(canvas["height_mm"])
        fig["canvas_preset"] = "custom"
    elif preset and preset in CANVAS_PRESETS:
        fig["width_mm"], fig["height_mm"] = CANVAS_PRESETS[preset]
        fig["canvas_preset"] = preset
    else:
        fig["width_mm"] = float(fig.get("width_mm") or CANVAS_PRESETS["double_column"][0])
        fig["height_mm"] = float(fig.get("height_mm") or CANVAS_PRESETS["double_column"][1])
        fig["canvas_preset"] = "custom"
    fig["dpi"] = int(fig.get("dpi") or 300)
    fig["formats"] = [f.lower() for f in (fig.get("formats") or ["svg", "png", "pdf"])]
    fig["stem"] = fig.get("stem") or "graphical_abstract"

    notes = []
    panels = spec.get("panels") or []
    for i, p in enumerate(panels):
        p["id"] = str(p.get("id") or chr(97 + i))
        p.setdefault("role", "")
        p.setdefault("type", "chart" if p.get("chart") else "diagram")
        nodes = p.get("nodes") or []
        seen = {}
        for j, n in enumerate(nodes):
            n["id"] = str(n.get("id") or "n%d" % (j + 1))
            if n["id"] in seen:
                new = "%s-%d" % (n["id"], j + 1)
                notes.append("duplicate node id %s renamed to %s" % (n["id"], new))
                n["id"] = new
            seen[n["id"]] = True
            if isinstance(n.get("source"), str):
                n["source"] = {"ref": n["source"]}
            shape = (n.get("shape") or "roundrect").lower()
            n["shape"] = shape if shape in NODE_SHAPES else "roundrect"
        by_label = {str(n.get("label") or ""): n["id"] for n in nodes}
        for e in (p.get("edges") or []):
            for key in ("from", "to"):
                v = str(e.get(key) or "")
                if v and v not in seen and v in by_label:
                    e[key] = by_label[v]
            if isinstance(e.get("source"), str):
                e["source"] = {"ref": e["source"]}
            kind = (e.get("kind") or "activate").lower()
            e["kind"] = kind if kind in EDGE_KINDS else "activate"
        if p.get("chart"):
            resolved, ev = expand_chart(p["chart"], base_dir, digest)
            p["chart"] = resolved
            if ev:
                spec.setdefault("evidence", {}).setdefault("values", []).extend(ev)
        for ann in p.get("annotations") or []:
            if isinstance(ann, str):
                p.setdefault("_bad_annotations", []).append(ann)
    spec["panels"] = panels
    spec.setdefault("_notes", []).extend(notes)
    if spec.get("evidence"):
        vals = spec["evidence"].get("values") or []
        dedup, seen_keys = [], set()
        for v in vals:
            key = (v.get("label"), str(v.get("value")), (v.get("source") or {}).get("ref"))
            if key in seen_keys:
                continue
            seen_keys.add(key)
            dedup.append(v)
        spec["evidence"]["values"] = dedup
    return spec


# --------------------------------------------------------------- chart data
def _num(v):
    if v is None:
        return None
    s = str(v).strip().replace(",", "")
    if s in ("", "NA", "na", "NaN", "nan", "-", "--"):
        return None
    pct = s.endswith("%")
    s = s.rstrip("%").strip()
    try:
        f = float(s)
    except ValueError:
        return None
    return f


def expand_chart(cspec, base_dir=None, digest=None):
    """Resolve `data:{file,x,y}` into categories/series and per-value evidence."""
    cspec = dict(cspec or {})
    data = cspec.get("data") or {}
    if not data or not data.get("file"):
        return cspec, _inline_evidence(cspec)
    path = data["file"]
    if not os.path.isabs(path) and base_dir:
        cand = os.path.join(base_dir, path)
        if not os.path.exists(cand):
            found = case_mod.resolve_ref(path, base_dir)
            path = found or path
        else:
            path = cand
    table = case_mod.load_table(path, data.get("sheet"))
    if not table:
        cspec["_error"] = "table not readable: %s" % data["file"]
        return cspec, []
    header = table["header"]
    idx = {h: i for i, h in enumerate(header)}
    rows = table["rows"]
    orient = (data.get("orient") or "wide").lower()
    unit = ""
    evidence = []
    file_name = os.path.basename(path)

    def column(name):
        if name not in idx:
            return None
        j = idx[name]
        return [r[j] if j < len(r) else None for r in rows]

    if orient == "long":
        s_col, v_col = data.get("series"), data.get("value")
        x_col = data.get("x")
        sv, vv = column(s_col), column(v_col)
        if sv is None or vv is None:
            cspec["_error"] = "long format needs series/value columns"
            return cspec, []
        cats, order = [], []
        buckets = {}
        for r_i, (s, v) in enumerate(zip(sv, vv)):
            s = str(s)
            if s not in buckets:
                buckets[s] = {}
                order.append(s)
            xval = str(column(x_col)[r_i]) if x_col and column(x_col) else str(r_i + 1)
            if xval not in cats:
                cats.append(xval)
            buckets[s][xval] = _num(v)
        series = [{"name": s, "values": [buckets[s].get(c) for c in cats],
                   "source": {"file": file_name, "ref": "%s!%s" % (file_name, v_col)}}
                  for s in order]
        cspec.update({"categories": cats, "series": series, "_orient": "long"})
    else:
        x_col = data.get("x")
        xv = column(x_col) if x_col else [str(i + 1) for i in range(len(rows))]
        cats = [str(v) for v in xv]
        y_cols = data.get("y") or []
        err_cols = data.get("y_err") or []
        if isinstance(err_cols, dict):
            err_cols = [err_cols.get(y) for y in y_cols]
        series = []
        for k, y in enumerate(y_cols):
            vals = column(y)
            if vals is None:
                continue
            label, u = split_label_unit(y)
            unit = unit or u
            err = None
            if k < len(err_cols) and err_cols[k]:
                ecol = column(err_cols[k])
                if ecol:
                    err = [_num(v) for v in ecol]
            vals_n = [_num(v) for v in vals]
            series.append({"name": data.get("series_names", [None] * len(y_cols))[k]
                           if data.get("series_names") else label,
                           "values": [round(v, 6) if v is not None else None for v in vals_n],
                           "err": err,
                           "source": {"file": file_name,
                                      "ref": "%s!%s" % (file_name, y)}})
            j = idx.get(y)
            for r_i, v in enumerate(vals_n):
                if v is None:
                    continue
                evidence.append({
                    "label": "%s %s" % (fmt_num(v), unit or ""),
                    "value": v, "unit": unit or "",
                    "source": {"file": file_name, "sheet": table.get("sheet"),
                               "row": r_i + 2, "column": _col_letter(j + 1),
                               "column_name": y, "ref": "%s%s!%s:r%d" % (
                                   file_name, "!" + str(table.get("sheet")) if table.get("sheet") else "",
                                   _col_letter(j + 1), r_i + 2)}})
        cspec.update({"categories": cats, "series": series, "unit": unit})

    labels = cspec.setdefault("labels", {})
    labels.setdefault("values", False)
    axes = cspec.setdefault("axes", {})
    if not axes.get("xlabel") and data.get("x"):
        axes["xlabel"] = split_label_unit(data["x"])[0]
    if not axes.get("ylabel") and (data.get("y") or []):
        lab, u = split_label_unit(data["y"][0])
        axes["ylabel"] = ("%s (%s)" % (lab, u)) if u else lab
    cspec["type"] = cspec.get("type") or ("bar" if len(series) == 1 else "grouped_bar")
    cspec.setdefault("source", {"file": file_name, "ref": "%s!%s" % (
        file_name, ",".join(data.get("y") or []))})
    return cspec, evidence


def _inline_evidence(cspec):
    """Register inline numbers so value labels stay traceable to the spec."""
    out = []
    src = cspec.get("source") or {"ref": "spec:inline", "kind": "spec"}
    cspec["source"] = src
    unit = cspec.get("unit") or ""
    series = cspec.get("series") or []
    for s in series:
        if not s.get("source"):
            s["source"] = src
        for v in s.get("values") or []:
            if v is None:
                continue
            out.append({"label": "%s %s" % (fmt_num(v), unit), "value": float(v),
                        "unit": unit, "source": src})
    matrix = cspec.get("matrix") or []
    for row in matrix:
        for v in row:
            if v is None:
                continue
            out.append({"label": "%s %s" % (fmt_num(v), unit), "value": float(v),
                        "unit": unit, "source": src})
    return out


# ---------------------------------------------------------------- validation
def validate(spec):
    errs, warns = [], []
    fig = spec.get("figure") or {}
    if not fig.get("title"):
        warns.append({"path": "figure.title", "message": "no title; the abstract loses its headline",
                      "hint": "set figure.title to the study's main claim"})
    if not spec.get("panels"):
        errs.append({"path": "panels", "message": "spec has no panels",
                     "hint": "add at least three panels: problem, method, result"})
    roles = {(p.get("role") or "") for p in spec.get("panels") or []}
    for need in ("problem", "method", "result"):
        if need not in roles:
            warns.append({"path": "panels", "message": "no panel with role '%s'" % need,
                          "hint": "set panel.role to problem/method/result/conclusion"})
    for p in spec.get("panels") or []:
        pid = p.get("id")
        ptype = p.get("type")
        if ptype not in ("diagram", "chart", "text"):
            errs.append({"path": "panels.%s.type" % pid, "message": "unknown panel type %r" % ptype,
                         "hint": "use diagram, chart or text"})
        if ptype == "diagram":
            if not p.get("nodes"):
                errs.append({"path": "panels.%s.nodes" % pid, "message": "diagram panel has no nodes",
                             "hint": "add nodes with id/label/source"})
            ids = {str(n.get("id")) for n in p.get("nodes") or []}
            for e in p.get("edges") or []:
                for key in ("from", "to"):
                    if str(e.get(key)) not in ids:
                        errs.append({"path": "panels.%s.edges" % pid,
                                     "message": "edge endpoint %r is not a node id" % e.get(key),
                                     "hint": "use node ids, not labels"})
            for n in p.get("nodes") or []:
                if not n.get("source"):
                    warns.append({"path": "panels.%s.nodes.%s" % (pid, n.get("id")),
                                  "message": "node without source",
                                  "hint": "add source.ref = 'file p3' or the quoted phrase"})
        if ptype == "chart":
            c = p.get("chart") or {}
            if c.get("_error"):
                errs.append({"path": "panels.%s.chart" % pid, "message": c["_error"],
                             "hint": "check the file path and column names"})
            if not c.get("series") and not c.get("matrix"):
                errs.append({"path": "panels.%s.chart" % pid, "message": "chart has no data",
                             "hint": "set chart.data.file/x/y or inline categories+series"})
        if p.get("box"):
            b = p["box"]
            if len(b) != 4 or any(float(v) < 0 or float(v) > 1 for v in b):
                errs.append({"path": "panels.%s.box" % pid,
                             "message": "box must be 4 fractions in [0,1]",
                             "hint": "e.g. [0,0,0.5,0.55]"})
    for it in (spec.get("legend") or {}).get("items") or []:
        if not it.get("label"):
            warns.append({"path": "legend.items", "message": "legend item without label",
                          "hint": "every glyph needs a word"})
    return errs, warns


# ------------------------------------------------------------------- drafts
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


def _sentences(text, limit=12):
    text = clean_text(text or "")
    parts = [s.strip() for s in SENT_SPLIT.split(text) if len(s.strip()) > 30]
    return parts[:limit]


def draft_case_id(case):
    return str(case.get("case_id") or case.get("id") or "case")


def auto_draft(digest, case=None, preset=None, width_mm=None, height_mm=None,
               formats=None):
    """A valid starting spec: what can be read without interpretation."""
    case = case or {}
    task = digest.get("task_text") or ""
    title = clean_text(case.get("title") or case.get("name") or "") or \
        _title_from_task(task) or "Graphical abstract"
    spec = defaults()
    spec["case_id"] = digest.get("case_id")
    fig = spec["figure"]
    fig["title"] = title[:140]
    if preset:
        fig["canvas"] = {"preset": preset}
    if width_mm and height_mm:
        fig["canvas"] = {"width_mm": float(width_mm), "height_mm": float(height_mm)}
    if formats:
        fig["formats"] = formats
    spec["_auto"] = True

    sents = _sentences(task)
    steps = extract_steps(task) or extract_steps(
        "\n".join(b.get("text") or "" for b in digest.get("text_blocks") or [] if b.get("file", "").endswith((".md", ".txt"))))
    proto_ref = next((b.get("file") for b in digest.get("text_blocks") or []), "materials")
    panels = []
    panels.append({"id": "a", "title": "Question", "role": "problem", "type": "text",
                   "bullets": [sents[0]] if sents else ["State the question the study answers."]})
    if len(steps) >= 3:
        wf = _workflow_panel(steps, proto_ref)
        panels.append({"id": "b", "title": "Workflow", "role": "method", "type": "diagram",
                       "nodes": wf["nodes"], "edges": wf["edges"]})
        chart_spec = _best_chart(digest)
        if chart_spec:
            panels.append({"id": "c", "title": "Key result", "role": "result",
                           "type": "chart", "chart": chart_spec})
        else:
            panels.append({"id": "c", "title": "Key result", "role": "result", "type": "text",
                           "bullets": ["Report the central measurement with its unit and n."]})
    else:
        panels.append({"id": "b", "title": "Approach", "role": "method", "type": "text",
                       "bullets": [sents[1]] if len(sents) > 1 else
                       ["Name the model, material or dataset and the measurements used."]})
        chart_spec = _best_chart(digest)
        if chart_spec:
            panels.append({"id": "c", "title": "Key result", "role": "result",
                           "type": "chart", "chart": chart_spec})
        else:
            panels.append({"id": "c", "title": "Key result", "role": "result", "type": "text",
                           "bullets": ["Report the central measurement with its unit and n."]})
    panels.append({"id": "d", "title": "Conclusion", "role": "conclusion", "type": "text",
                   "bullets": [sents[-1]] if len(sents) > 2 else
                   ["State what the result changes, with its condition."]})
    spec["panels"] = panels
    spec["annotations"] = []
    spec["uncertainty"] = ["AUTO DRAFT: panel text and entities are placeholders; replace them "
                           "with statements and names taken from the materials."]
    return spec


def _title_from_task(text):
    for line in (text or "").splitlines():
        line = clean_text(line).lstrip("#").strip()
        if 12 < len(line) <= 240 and not line.lower().startswith(("task", "you ", "the task")):
            if len(line) > 110:
                cut = line[:110].rsplit(" ", 1)[0]
                return cut.rstrip(",;:") + "\u2026"
            return line
    return ""


STEP_RE = re.compile(r"^\s*(?:\(?\d+[.)]|step\s*\d+[:.]?|[-*\u2022])\s+(.{6,220})$",
                     re.IGNORECASE | re.MULTILINE)


def extract_steps(text, limit=6):
    steps = []
    for m in STEP_RE.finditer(text or ""):
        s = clean_text(m.group(1))
        if s and s not in steps:
            steps.append(s)
        if len(steps) >= limit:
            break
    return steps


def _workflow_panel(steps, file_ref):
    nodes, edges = [], []
    for i, s in enumerate(steps):
        nid = "s%d" % (i + 1)
        nodes.append({"id": nid, "label": s[:120], "shape": "roundrect",
                      "fill": "c%d" % ((i % 4) + 1), "size_pt": 6.4,
                      "source": {"ref": file_ref, "quote": s[:120]}})
        if i:
            edges.append({"from": "s%d" % i, "to": nid, "kind": "flow",
                          "source": {"ref": file_ref}})
    return {"nodes": nodes, "edges": edges}


def _best_chart(digest):
    best = None
    for t in digest.get("tables") or []:
        cols = t.get("columns") or []
        num = [c for c in cols if c.get("numeric")]
        cat = [c for c in cols if not c.get("numeric")]
        if len(num) < 1 or t.get("n_rows", 0) < 2:
            continue
        score = len(num) * 2 + (2 if cat else 0) + min(t["n_rows"], 10) / 10.0
        if best is None or score > best[0]:
            best = (score, t, num, cat)
    if not best:
        return None
    _score, t, num, cat = best
    x = (cat[0]["name"] if cat else cols_first(t))
    y = [num[0]["name"]] if len(num) == 1 else [c["name"] for c in num[:2]]
    err = None
    for c in num:
        if re.search(r"(sem|sd|s\.e|std|error|ci)", c["name"], re.IGNORECASE):
            err = [c["name"]]
            break
    y = [c for c in y if c not in (err or [])]
    cspec = {"type": "bar" if len(y) == 1 else "grouped_bar",
             "data": {"file": t["path"], "sheet": t.get("sheet"), "x": x, "y": y}}
    if err:
        cspec["data"]["y_err"] = err[:len(y)]
    cspec["labels"] = {"values": len(y) == 1}
    cspec["source"] = {"file": t["file"], "ref": "%s!%s" % (t["file"], x)}
    return cspec


def cols_first(t):
    return t["columns"][0]["name"] if t.get("columns") else "x"
