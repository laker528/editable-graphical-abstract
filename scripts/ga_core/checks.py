"""Measured checks for the rendered figure.

A check never asserts what it did not measure.  Each item records what was
required, what was measured, and a ternary `pass` (True / False / None when the
tool needed to measure it is missing).
"""
from __future__ import annotations

import json
import os
import re
import struct
import subprocess
import tempfile

from . import colors
from .metrics import cjk_font, font_covers
from .util import has_cjk


# ---------------------------------------------------------------- utilities
def _png_info(path):
    """Return (width, height, dpi_x, dpi_y, color_type) from the PNG header."""
    with open(path, "rb") as fh:
        data = fh.read()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    w = h = None
    dpi = None
    color_type = None
    pos = 8
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        if ctype == b"IHDR":
            w, h, _bit, color_type = struct.unpack(">IIBB", body[:10])
        elif ctype == b"pHYs" and len(body) >= 9:
            px, py, unit = struct.unpack(">IIB", body[:9])
            if unit == 1:
                dpi = (px * 0.0254, py * 0.0254)
        pos += 12 + length
    return {"width": w, "height": h, "dpi": dpi, "color_type": color_type}


def _pdf_info(path):
    info = {"pages": None, "size_mm": None, "fonts_embedded": None, "text_chars": None,
            "engine": None}
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(path)
        info["pages"] = doc.page_count
        rect = doc[0].rect
        info["size_mm"] = [round(rect.width * 25.4 / 72.0, 2),
                           round(rect.height * 25.4 / 72.0, 2)]
        fonts = doc[0].get_fonts()
        info["fonts_embedded"] = bool(fonts) and all(f[3] not in ("", None) for f in fonts)
        info["font_names"] = sorted({f[3] for f in fonts if f[3]})
        text = "".join(doc[i].get_text() for i in range(doc.page_count))
        info["text_chars"] = len(text.strip())
        info["engine"] = "pymupdf"
        doc.close()
        return info
    except Exception:
        pass
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
        info["pages"] = raw.count(b"/Type /Page") - raw.count(b"/Type /Pages")
        info["fonts_embedded"] = b"/FontFile" in raw
        m = re.search(rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", raw)
        if m:
            x0, y0, x1, y1 = [float(v) for v in m.groups()]
            info["size_mm"] = [round((x1 - x0) * 25.4 / 72.0, 2),
                               round((y1 - y0) * 25.4 / 72.0, 2)]
        info["engine"] = "raw-scan"
    except Exception:
        return info
    try:
        out = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True,
                             timeout=30)
        info["text_chars"] = len(out.stdout.decode("utf-8", "ignore").strip())
        info["engine"] = "raw-scan+pdftotext"
    except Exception:
        pass
    return info


def _item(cid, required, measured, ok, detail=""):
    return {"id": cid, "required": required, "measured": measured,
            "pass": ok, "detail": detail}


# ------------------------------------------------------------------- checks
def run_checks(scene, spec, paths, svg_text, rebuild_svg=None):
    items = []
    style = (spec.get("style") or {})
    min_pt_limit = float(style.get("min_font_pt") or 5.0)

    texts = [it for it in scene.items if it["op"] == "text" and (it.get("text") or "").strip()]
    sizes = [float(it.get("size", 0)) for it in texts]
    items.append(_item("layout.min_font_size", ">= %.1f pt" % min_pt_limit,
                       ("%.2f pt" % min(sizes)) if sizes else "no text",
                       (min(sizes) >= min_pt_limit) if sizes else False))

    over = [e for e in scene.events if e["kind"] == "text.overflow"]
    items.append(_item("layout.text_overflow", "0 truncated labels",
                       "%d" % len(over), len(over) == 0,
                       "; ".join(e["detail"] for e in over[:3])))

    inside = True
    outside = []
    for rec in scene.elements:
        if rec["op"] in ("rect", "ellipse") and rec.get("box"):
            x, y, w, h = rec["box"]
            if x < -0.5 or y < -0.5 or x + w > scene.w + 0.5 or y + h > scene.h + 0.5:
                inside = False
                outside.append(rec["id"])
    items.append(_item("layout.elements_on_canvas", "all inside canvas",
                       "ok" if inside else "outside: %s" % outside[:3], inside))

    stray = [it["text"][:20] for it in texts
             if not (-0.1 <= it["x"] <= scene.w + 0.1 and -0.1 <= it["y"] <= scene.h + 0.1)]
    items.append(_item("layout.text_on_canvas", "every label inside the canvas",
                       "%d outside" % len(stray), not stray,
                       ", ".join(stray[:3])))

    cjk_texts = [it["text"] for it in texts if has_cjk(it["text"])]
    if cjk_texts:
        fam, path = cjk_font()
        if not path:
            items.append(_item("layout.glyph_coverage", "CJK font installed",
                               "none found", False,
                               "CJK labels will render as empty boxes; install Noto Sans CJK "
                               "or set style.font_family to an installed CJK face"))
        else:
            missing = set()
            for t in cjk_texts:
                for ch in t:
                    if has_cjk(ch) and not font_covers(path, ch):
                        missing.add(ch)
            items.append(_item("layout.glyph_coverage", "CJK glyphs present in the font",
                               "%d missing" % len(missing), not missing,
                               "".join(sorted(missing))[:60] + " (" + str(fam) + ")"))
    else:
        items.append(_item("layout.glyph_coverage", "CJK font installed",
                           "no CJK text", None))

    # ---- content coverage
    kind = ((spec.get("figure") or {}).get("kind") or "graphical_abstract").lower()
    roles = {p.get("role") for p in scene.panels if p.get("role")}
    titles = " ".join((p.get("title") or "") for p in scene.panels).lower()
    found = set(r for r in ("problem", "method", "result", "conclusion") if r in roles)
    keyword_map = {"problem": ("question", "problem", "background", "aim", "hypothesis"),
                   "method": ("method", "approach", "design", "workflow", "model"),
                   "result": ("result", "finding", "outcome", "data"),
                   "conclusion": ("conclusion", "take-home", "implication", "summary")}
    for role, words in keyword_map.items():
        if any(w in titles for w in words):
            found.add(role)
    ga_like = kind in ("graphical_abstract", "graphical-abstract", "abstract")
    missing = sorted({"problem", "method", "result", "conclusion"} - found)
    items.append(_item("content.four_elements", "problem, method, result, conclusion",
                       (",".join(sorted(found)) or "none") if ga_like
                       else "not applicable (figure.kind=%s)" % kind,
                       (len(found) >= 3) if ga_like else None,
                       "missing: %s" % ",".join(missing) if ga_like else ""))

    min_panels = 3 if ga_like else 1
    items.append(_item("content.panels", ">= %d panels" % min_panels,
                       "%d" % len(scene.panels), len(scene.panels) >= min_panels))

    empty = []
    for p in scene.panels:
        pid = p["id"]
        if not any(it.get("panel") == pid for it in scene.items if it["op"] != "rect"):
            empty.append(pid)
    items.append(_item("content.no_empty_panel", "every panel has content",
                       "empty: %s" % empty if empty else "none", not empty))

    title = ((spec.get("figure") or {}).get("title") or "").strip()
    items.append(_item("content.figure_title", "non-empty title", title or "missing",
                       bool(title)))

    # ---- provenance
    drawn = [e for e in scene.elements if e.get("kind") in ("node", "edge", "bar")]
    with_src = [e for e in drawn if (e.get("source") or {}).get("ref") or (e.get("source") or {}).get("file")]
    frac = (len(with_src) / float(len(drawn))) if drawn else 1.0
    items.append(_item("provenance.element_sources", "100% of nodes/edges/bars",
                       "%d/%d (%.0f%%)" % (len(with_src), len(drawn), frac * 100),
                       frac >= 0.9999 if drawn else True,
                       "unreferenced: %s" % [e["id"] for e in drawn if e not in with_src][:3]))

    evidence = (spec.get("evidence") or {}).get("values") or []
    ev_values = []
    for ev in evidence:
        try:
            ev_values.append(float(ev.get("value")))
        except (TypeError, ValueError):
            continue
    tagged = [it for it in texts if (it.get("meta") or {}).get("value") is not None]
    unmatched = []
    for it in tagged:
        v = float(it["meta"]["value"])
        if not any(abs(v - e) <= max(1e-6, abs(e) * 1e-6) for e in ev_values):
            unmatched.append((it["text"], v))
    items.append(_item("provenance.values_declared", "every printed value in evidence table",
                       "%d/%d" % (len(tagged) - len(unmatched), len(tagged)),
                       len(unmatched) == 0 and (bool(ev_values) or not tagged),
                       "undeclared: %s" % unmatched[:3]))

    # ---- content: entities, axes, series legend
    declared = [str(e.get("name")) for e in ((spec.get("evidence") or {}).get("entities") or [])
                if e.get("name")]
    if declared:
        haystack = " ".join(it["text"] for it in texts).lower()
        missing_ent = [n for n in declared if n.lower() not in haystack]
        items.append(_item("content.entities_drawn", "every declared entity appears in the figure",
                           "%d/%d" % (len(declared) - len(missing_ent), len(declared)),
                           not missing_ent, "missing: %s" % ", ".join(missing_ent[:4])))
    else:
        items.append(_item("content.entities_drawn", "every declared entity appears in the figure",
                           "no entities declared", None))

    charts = [p.get("chart") or {} for p in (spec.get("panels") or []) if p.get("chart")]
    unit_ok, unit_detail = True, []
    for c in charts:
        axes = c.get("axes") or {}
        series = c.get("series") or []
        has_numbers = any(v is not None for s in series for v in (s.get("values") or []))
        if not has_numbers:
            continue
        ylab = str(axes.get("ylabel") or "")
        unit = str(c.get("unit") or "")
        if not ylab:
            unit_ok = False
            unit_detail.append("missing ylabel")
        elif not ("(" in ylab or "%" in ylab or unit or "fold" in ylab.lower()):
            unit_ok = False
            unit_detail.append("ylabel without unit: %s" % ylab[:30])
    items.append(_item("content.axis_units", "numeric axes carry a label and a unit",
                       "ok" if unit_ok else "; ".join(unit_detail[:3]), unit_ok,
                       "" if unit_ok else "put the unit in axes.ylabel or chart.unit"))

    legend_labels = {str(i.get("label")) for i in
                     ((spec.get("legend") or {}).get("items") or [])}
    uncovered = []
    for c in charts:
        names = [str(s.get("name")) for s in (c.get("series") or []) if s.get("name")]
        if len(names) < 2:
            continue
        inner = {str(i.get("label")) for i in
                 ((c.get("legend") or {}).get("items") or [])}
        for n in names:
            if n not in legend_labels and n not in inner:
                uncovered.append(n)
    items.append(_item("content.series_legended", "every series is named in a legend",
                       "uncovered: %s" % uncovered[:4] if uncovered else "ok", not uncovered))

    # ---- colour (only fill-coded entries: relation glyphs are distinguished by shape)
    legend_items = (spec.get("legend") or {}).get("items") or []
    fill_items = [i for i in legend_items
                  if (i.get("glyph") or "swatch").lower() in ("swatch", "square", "circle")]
    pal = [colors.resolve_color(i.get("color") or "c%d" % (k + 1), spec.get("palette"))
           for k, i in enumerate(fill_items)]
    pal = [c for c in pal if c]
    if len(pal) >= 2:
        cvd = min(colors.delta_e(colors.simulate_cvd(a), colors.simulate_cvd(b))
                  for i, a in enumerate(pal) for b in pal[i + 1:])
        items.append(_item("color.cvd_distinct", "dE >= 10 under deuteranopia",
                           "%.1f" % cvd, cvd >= 10))
        lum = [colors.relative_luminance(c) for c in pal]
        spread = (max(lum) - min(lum))
        items.append(_item("color.grayscale_distinct", "luminance spread >= 0.05",
                           "%.2f" % spread, spread >= 0.05))
    else:
        items.append(_item("color.cvd_distinct", "dE >= 10 under deuteranopia",
                           "not applicable (no categorical legend)", None))
        items.append(_item("color.grayscale_distinct", "luminance spread >= 0.05",
                           "not applicable", None))

    panel_fill = style.get("panel_fill") or "#FBFCFE"
    worst = 21.0
    for it in texts:
        c = it.get("color") or "#111111"
        try:
            worst = min(worst, colors.contrast_ratio(c, panel_fill))
        except Exception:
            continue
    items.append(_item("color.text_contrast", ">= 3.0 : 1", "%.1f : 1" % worst, worst >= 3.0))

    # ---- SVG structure
    n_text = len(re.findall(r"<text\b", svg_text))
    items.append(_item("export.svg_text_editable", ">= 5 <text> elements",
                       "%d" % n_text, n_text >= 5))
    has_raster = "<image" in svg_text
    items.append(_item("export.svg_no_raster", "no embedded raster",
                       "raster present" if has_raster else "none", not has_raster))
    has_fo = "foreignObject" in svg_text
    items.append(_item("export.svg_no_foreignobject", "no foreignObject",
                       "present" if has_fo else "none", not has_fo))
    ids = re.findall(r'\sid="([^"]+)"', svg_text)
    dup = sorted({i for i in ids if ids.count(i) > 1})
    items.append(_item("export.svg_ids_unique", "unique ids", "%d ids" % len(ids),
                       not dup, "duplicates: %s" % dup[:3]))
    n_panel_groups = len(re.findall(r'<g id="panel-[^"]+" data-panel=', svg_text))
    items.append(_item("export.svg_panel_layers", "one group per panel",
                       "%d" % n_panel_groups, n_panel_groups == len(scene.panels)))

    # ---- raster / PDF
    formats = [str(f).lower() for f in ((spec.get("figure") or {}).get("formats") or
                                        ["svg", "png", "pdf"])]
    png = paths.get("png")
    if png and os.path.exists(png):
        info = _png_info(png) or {}
        dpi = info.get("dpi")
        want = float((spec.get("figure") or {}).get("dpi") or 300)
        dpi_ok = bool(dpi) and abs(dpi[0] - want) <= max(0.5, want * 0.01)
        items.append(_item("export.png_dpi", "%d dpi" % want,
                           ("%.0f dpi" % dpi[0]) if dpi else "unknown", dpi_ok))
        exp_w = int(round(scene.w / 25.4 * want))
        exp_h = int(round(scene.h / 25.4 * want))
        got_w, got_h = info.get("width") or 0, info.get("height") or 0
        ok = (abs(got_w - exp_w) <= 1 and abs(got_h - exp_h) <= 1)
        items.append(_item("export.png_pixel_size", "%dx%d px" % (exp_w, exp_h),
                           "%sx%s px" % (info.get("width"), info.get("height")), ok))
    else:
        note = "not requested" if "png" not in formats else "missing"
        items.append(_item("export.png_dpi", "PNG present", note, None if note == "not requested" else False))
        items.append(_item("export.png_pixel_size", "PNG present", note,
                           None if note == "not requested" else False))

    pdf = paths.get("pdf")
    if pdf and os.path.exists(pdf):
        info = _pdf_info(pdf)
        items.append(_item("export.pdf_single_page", "1 page",
                           str(info.get("pages")), info.get("pages") == 1))
        if info.get("size_mm"):
            ok = (abs(info["size_mm"][0] - scene.w) <= 0.6
                  and abs(info["size_mm"][1] - scene.h) <= 0.6)
            items.append(_item("export.pdf_page_size", "%.1fx%.1f mm" % (scene.w, scene.h),
                               "%sx%s mm" % tuple(info["size_mm"]), ok))
        else:
            items.append(_item("export.pdf_page_size", "matches canvas", "unmeasured", None))
        items.append(_item("export.pdf_fonts_embedded", "all fonts embedded",
                           "yes" if info.get("fonts_embedded") else "no/unknown",
                           bool(info.get("fonts_embedded")),
                           ", ".join(info.get("font_names") or [])))
        if info.get("text_chars") is None:
            items.append(_item("export.pdf_text_extractable", "> 20 characters", "unmeasured", None))
        else:
            items.append(_item("export.pdf_text_extractable", "> 20 characters",
                               "%d characters" % info["text_chars"], info["text_chars"] > 20))
    else:
        note = "not requested" if "pdf" not in formats else "missing"
        val = None if note == "not requested" else False
        for cid in ("export.pdf_single_page", "export.pdf_page_size",
                    "export.pdf_fonts_embedded", "export.pdf_text_extractable"):
            items.append(_item(cid, "PDF present", note, val))

    # ---- canvas limits / reproducibility
    items.append(_item("export.canvas_limit", "<= 210 x 297 mm",
                       "%.0f x %.0f mm" % (scene.w, scene.h),
                       scene.w <= 210.5 and scene.h <= 297.5))
    if rebuild_svg is not None:
        same = (rebuild_svg == svg_text)
        items.append(_item("reproducibility.svg_hash_stable", "identical SVG on rebuild",
                           "identical" if same else "differs", same))
    else:
        items.append(_item("reproducibility.svg_hash_stable", "identical SVG on rebuild",
                           "not run", None))

    counts = {"pass": sum(1 for i in items if i["pass"] is True),
              "fail": sum(1 for i in items if i["pass"] is False),
              "unverified": sum(1 for i in items if i["pass"] is None)}
    return {"items": items, "counts": counts,
            "all_pass": counts["fail"] == 0,
            "blocking_failures": [i["id"] for i in items if i["pass"] is False],
            "unverified": [i["id"] for i in items if i["pass"] is None]}
