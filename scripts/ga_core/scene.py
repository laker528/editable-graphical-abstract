"""Backend-neutral drawing list.

Layout code only ever calls the methods here.  `svgout` and `mplout` walk the
same list, so geometry cannot drift between the editable source and the
bitmap/PDF export.  All coordinates are millimetres with the origin at the
top-left and y growing downwards.
"""
from __future__ import annotations

from .util import slugify


class Scene:
    def __init__(self, width_mm, height_mm, style=None):
        self.w = float(width_mm)
        self.h = float(height_mm)
        self.style = style or {}
        self.items = []          # drawing primitives, in paint order
        self.elements = []       # provenance-bearing records
        self.events = []         # layout adjustments / degradations
        self.panels = []         # panel registry
        self._seq = 0
        self._current_panel = None
        self._ids = set()

    # ---------------------------------------------------------------- ids
    def new_id(self, kind="el", label="", panel=None):
        self._seq += 1
        pid = panel if panel is not None else self._current_panel
        stem = "ga-%s-%03d-%s" % (pid or "fig", self._seq, slugify(label or kind, 16))
        base, n = stem, 1
        while stem in self._ids:
            n += 1
            stem = "%s-%d" % (base, n)
        self._ids.add(stem)
        return stem

    def panel(self, pid):
        self._current_panel = pid

    def register_panel(self, pid, **info):
        info.setdefault("id", pid)
        self.panels.append(info)
        self._current_panel = pid

    # ---------------------------------------------------------------- core
    def add(self, op, layer="shape", el=None, **kw):
        item = {"op": op, "layer": layer, "panel": self._current_panel}
        item.update(kw)
        if el is not None:
            item["el"] = el
        item_id = kw.get("id")
        if item_id is None:
            item_id = self.new_id(op, kw.get("label") or kw.get("text") or op)
            item["id"] = item_id
        self.items.append(item)
        if el is not None:
            rec = {"id": item["id"], "panel": self._current_panel, "op": op}
            rec.update(el)
            self.elements.append(rec)
        return item

    def note(self, kind, detail, element=None):
        self.events.append({"kind": kind, "detail": detail, "element": element})

    # ------------------------------------------------------------ shapes
    def rect(self, x, y, w, h, fill="#FFFFFF", stroke=None, sw=0.25,
             rx=0.0, dash=None, opacity=1.0, layer="shape", el=None, label=None):
        return self.add("rect", layer=layer, el=el, x=x, y=y, w=w, h=h, rx=rx,
                        fill=fill, stroke=stroke, sw=sw, dash=dash,
                        opacity=opacity, label=label)

    def ellipse(self, cx, cy, rx, ry, fill="#FFFFFF", stroke=None, sw=0.25,
                dash=None, opacity=1.0, layer="shape", el=None, label=None):
        return self.add("ellipse", layer=layer, el=el, cx=cx, cy=cy, rx=rx, ry=ry,
                        fill=fill, stroke=stroke, sw=sw, dash=dash,
                        opacity=opacity, label=label)

    def polygon(self, points, fill="#FFFFFF", stroke=None, sw=0.25,
                dash=None, opacity=1.0, layer="shape", el=None, label=None):
        return self.add("polygon", layer=layer, el=el, points=list(points),
                        fill=fill, stroke=stroke, sw=sw, dash=dash,
                        opacity=opacity, label=label)

    def line(self, x1, y1, x2, y2, stroke="#333333", sw=0.35, dash=None,
             cap="butt", layer="connector", el=None, label=None, arrow=None):
        return self.add("line", layer=layer, el=el, x1=x1, y1=y1, x2=x2, y2=y2,
                        stroke=stroke, sw=sw, dash=dash, cap=cap,
                        arrow=arrow, label=label)

    def path(self, d, fill=None, stroke="#333333", sw=0.35, dash=None,
             layer="connector", el=None, label=None):
        return self.add("path", layer=layer, el=el, d=d, fill=fill,
                        stroke=stroke, sw=sw, dash=dash, label=label)

    def text(self, x, y, text, size=7.0, color="#111111", anchor="start",
             weight="normal", family=None, rotate=0.0, layer="text",
             el=None, label=None, meta=None, line_height=1.22, opacity=1.0):
        return self.add("text", layer=layer, el=el, x=x, y=y, text=text,
                        size=size, color=color, anchor=anchor, weight=weight,
                        family=family, rotate=rotate, label=label or text,
                        meta=meta or {}, line_height=line_height,
                        opacity=opacity)

    def value_label(self, x, y, text, value, source_ref, size=6.0,
                    color="#111111", anchor="middle"):
        """A numeric label whose value must be traceable to the evidence table."""
        return self.text(x, y, text, size=size, color=color, anchor=anchor,
                         layer="text", meta={"value": value,
                                             "source_ref": source_ref},
                         label="value:" + str(text))

    # ------------------------------------------------------------- groups
    def layers_in_order(self):
        order = ["background", "panel", "connector", "shape", "chart",
                 "annotation", "text", "header", "footer"]
        seen = []
        for item in self.items:
            root = item["layer"].split("/")[0]
            if root not in seen:
                seen.append(root)
        extra = [ly for ly in seen if ly not in order]
        return order + sorted(extra)

    def bbox(self):
        return [0.0, 0.0, self.w, self.h]
