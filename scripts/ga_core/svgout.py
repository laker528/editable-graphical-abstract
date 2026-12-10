"""Editable SVG writer.

Design rules that keep the file usable in Illustrator / Inkscape / Affinity:

* geometry in millimetres, `viewBox` equal to the physical size, so 1 user unit = 1 mm;
* one group per panel, one subgroup per z-class inside it, stable ids;
* every label is a real <text> element (no outlines, no foreignObject, no <image>);
* arrowheads are polygons, not markers, so they survive "release to layers";
* each drawn element carries data-ga-* attributes for provenance.
"""
from __future__ import annotations

from .util import xml_escape

DASH_PATTERNS = {
    "solid": None,
    "dash": "2.2 1.2",
    "dot": "0.5 1.0",
    "dashdot": "2.2 1.0 0.5 1.0",
}

Z_ORDER = ["background", "panel", "connector", "shape", "chart",
           "annotation", "text", "header", "footer"]


def num(v):
    s = "%.4f" % float(v)
    s = s.rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def _font_stack(families):
    fams = [f for f in (families or []) if f] or ["DejaVu Sans", "Arial", "sans-serif"]
    out = []
    for fam in fams:
        if fam.lower() in ("sans-serif", "serif", "monospace"):
            out.append(fam)
        elif " " in fam:
            out.append("'%s'" % fam)
        else:
            out.append(fam)
    if not any(f.lower() == "sans-serif" for f in out):
        out.append("sans-serif")
    return ", ".join(out)


def _attrs(item, families):
    bits = ['id="%s"' % item["id"]]
    if item.get("label"):
        bits.append('data-ga-label="%s"' % xml_escape(str(item["label"])[:80]))
    src = (item.get("el") or {}).get("source")
    if src:
        ref = src.get("ref") or src.get("file") or ""
        if ref:
            bits.append('data-ga-source="%s"' % xml_escape(str(ref)[:160]))
    meta = item.get("meta") or {}
    if meta.get("value") is not None:
        bits.append('data-ga-value="%s"' % num(meta["value"]))
        if meta.get("source_ref"):
            bits.append('data-ga-evidence="%s"' % xml_escape(str(meta["source_ref"])[:160]))
    return " ".join(bits)


def _paint(item):
    fill = item.get("fill")
    stroke = item.get("stroke")
    sw = item.get("sw", 0.25)
    dash = DASH_PATTERNS.get(item.get("dash") or "solid")
    bits = ['fill="%s"' % (fill if fill else "none")]
    bits.append('stroke="%s"' % (stroke if stroke else "none"))
    if stroke:
        bits.append('stroke-width="%s"' % num(sw))
        if dash:
            bits.append('stroke-dasharray="%s"' % dash.replace(" ", ","))
    if item.get("opacity") not in (None, 1.0):
        bits.append('opacity="%s"' % num(item["opacity"]))
    return " ".join(bits)


def _emit_item(item, families, indent):
    pad = " " * indent
    op = item["op"]
    common = _attrs(item, families)
    if op == "rect":
        rx = item.get("rx") or 0
        rxs = ' rx="%s" ry="%s"' % (num(rx), num(rx)) if rx else ""
        return ['%s<rect %s x="%s" y="%s" width="%s" height="%s"%s %s/>' % (
            pad, common, num(item["x"]), num(item["y"]), num(item["w"]),
            num(item["h"]), rxs, _paint(item))]
    if op == "ellipse":
        return ['%s<ellipse %s cx="%s" cy="%s" rx="%s" ry="%s" %s/>' % (
            pad, common, num(item["cx"]), num(item["cy"]),
            num(item["rx"]), num(item["ry"]), _paint(item))]
    if op == "polygon":
        pts = " ".join("%s,%s" % (num(p[0]), num(p[1])) for p in item["points"])
        return ['%s<polygon %s points="%s" %s/>' % (pad, common, pts, _paint(item))]
    if op == "line":
        dash = DASH_PATTERNS.get(item.get("dash") or "solid")
        extra = ' stroke-dasharray="%s"' % dash.replace(" ", ",") if dash else ""
        cap = item.get("cap") or "butt"
        return ['%s<line %s x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s" stroke-linecap="%s"%s/>' % (
            pad, common, num(item["x1"]), num(item["y1"]), num(item["x2"]),
            num(item["y2"]), item.get("stroke") or "#333333",
            num(item.get("sw", 0.35)), cap, extra)]
    if op == "path":
        return ['%s<path %s d="%s" %s/>' % (pad, common, item["d"], _paint(item))]
    if op == "bezier":
        p0, c1, c2, p3 = item["p0"], item["c1"], item["c2"], item["p3"]
        d = "M %s %s C %s %s %s %s %s %s" % tuple(
            num(v) for v in (p0[0], p0[1], c1[0], c1[1], c2[0], c2[1], p3[0], p3[1]))
        return ['%s<path %s d="%s" %s/>' % (pad, common, d, _paint(item))]
    if op == "text":
        size = item.get("size", 7.0)
        anchor = {"start": "start", "middle": "middle", "end": "end"}.get(
            item.get("anchor"), "start")
        fam = item.get("family")
        weight = item.get("weight") or "normal"
        style_bits = ['font-family="%s"' % _font_stack(fam or families),
                      'font-size="%s"' % num(float(size) * 25.4 / 72.0),
                      'text-anchor="%s"' % anchor]
        if weight != "normal":
            style_bits.append('font-weight="%s"' % weight)
        transform = ""
        if item.get("rotate"):
            transform = ' transform="rotate(%s %s %s)"' % (
                num(-float(item["rotate"])), num(item["x"]), num(item["y"]))
        return ['%s<text %s x="%s" y="%s" %s xml:space="preserve"%s>%s</text>' % (
            pad, common, num(item["x"]), num(item["y"]), " ".join(style_bits),
            transform, xml_escape(item["text"]))]
    return []


def _emit_group(gid, label, items, families, indent, extra=""):
    lines = ['%s<g id="%s"%s>' % (" " * indent, gid, extra)]
    for item in items:
        lines.extend(_emit_item(item, families, indent + 2))
    lines.append("%s</g>" % (" " * indent))
    return lines


def render(scene, title="", subtitle="", families=None, generator="ga-skill"):
    families = families or ["DejaVu Sans", "Arial", "sans-serif"]
    items = scene.items
    panel_ids = [p["id"] for p in scene.panels]
    lines = ['<?xml version="1.0" encoding="UTF-8"?>']
    lines.append(
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'width="%smm" height="%smm" viewBox="0 0 %s %s" version="1.1">' % (
            num(scene.w), num(scene.h), num(scene.w), num(scene.h)))
    lines.append("  <title>%s</title>" % xml_escape(title or "graphical abstract"))
    desc = (subtitle or "").strip()
    lines.append("  <desc>%s</desc>" % xml_escape(desc[:2000]))
    lines.append('  <metadata>generator=%s; units=mm; viewBox=1mm; panels=%s</metadata>'
                 % (xml_escape(generator), xml_escape(",".join(panel_ids))))

    fig_level = [it for it in items if not it.get("panel")]
    by_panel = {}
    for it in items:
        if it.get("panel"):
            by_panel.setdefault(it["panel"], []).append(it)

    # figure-level background first
    def zrank(it):
        try:
            return Z_ORDER.index(it["layer"])
        except ValueError:
            return len(Z_ORDER)

    bg = [it for it in fig_level if it["layer"] in ("background", "panel")]
    if bg:
        lines.extend(_emit_group("fig-background", "background", bg, families, 2))

    for pid in panel_ids:
        pitems = sorted(by_panel.get(pid, []), key=zrank)
        if not pitems:
            continue
        lines.append('  <g id="panel-%s" data-panel="%s">' % (pid, pid))
        current, bucket = None, []
        for it in pitems:
            if it["layer"] != current:
                if bucket:
                    lines.extend(_emit_group("panel-%s-%s" % (pid, current), current,
                                             bucket, families, 4))
                current, bucket = it["layer"], [it]
            else:
                bucket.append(it)
        if bucket:
            lines.extend(_emit_group("panel-%s-%s" % (pid, current), current,
                                     bucket, families, 4))
        lines.append("  </g>")

    rest = sorted([it for it in fig_level if it["layer"] not in ("background", "panel")],
                  key=zrank)
    if rest:
        current, bucket = None, []
        for it in rest:
            if it["layer"] != current:
                if bucket:
                    lines.extend(_emit_group("fig-%s" % current, current, bucket, families, 2))
                current, bucket = it["layer"], [it]
            else:
                bucket.append(it)
        if bucket:
            lines.extend(_emit_group("fig-%s" % current, current, bucket, families, 2))

    lines.append("</svg>")
    return "\n".join(lines) + "\n"
