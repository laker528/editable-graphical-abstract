"""Vector chart primitives drawn into a Scene (no raster fallback).

Supported: grouped bar, line, scatter, heatmap.  Every numeric label added here
is registered as a value label carrying its value and source reference, which is
what the traceability check later reads back.
"""
from __future__ import annotations

import math

from . import colors
from .metrics import text_width_mm, line_height_mm
from .util import fmt_num, clamp

TICK_PT = 5.6
LABEL_PT = 6.4
VALUE_PT = 5.4
LEGEND_PT = 5.8

AXIS_COLOR = "#333333"
GRID_COLOR = "#DDDDDD"
TEXT_COLOR = "#111111"


def nice_ticks(lo, hi, target=5):
    if hi < lo:
        lo, hi = hi, lo
    span = hi - lo
    if span <= 0:
        span = abs(hi) if hi else 1.0
        lo, hi = min(0.0, hi), max(0.0, hi + span)
        span = hi - lo
    raw = span / max(1, target)
    mag = 10 ** math.floor(math.log10(raw))
    for mult in (1, 2, 2.5, 5, 10):
        step = mult * mag
        if span / step <= target + 0.5:
            break
    start = math.ceil((lo - 1e-9) / step) * step
    ticks = []
    v = start
    while v <= hi + 1e-9:
        ticks.append(round(v, 10))
        v += step
    return ticks


def _fmt_tick(v):
    av = abs(v)
    if av >= 10000 or (av and av < 0.01):
        return ("%.1e" % v).replace("e+0", "e").replace("e-0", "e-")
    return fmt_num(v, 2 if av < 10 else (1 if av < 100 else 0))


class Plot:
    def __init__(self, scene, box, cspec, palette="okabe_ito", font=None):
        self.s = scene
        self.x, self.y, self.w, self.h = box
        self.c = cspec
        self.palette = palette
        self.font = font
        axes = cspec.get("axes") or {}
        self.axes = axes
        self.notes = []

    # ---------------------------------------------------------------- axis
    def layout_box(self):
        show_legend = bool((self.c.get("legend") or {}).get("show"))
        right = 3.0
        if self.c.get("type") == "heatmap":
            right = 17.0
        elif show_legend:
            right = max(3.0, self.w * 0.22)
        left = 13.0 if self.axes.get("ylabel") else 8.0
        bottom = 9.0 if self.axes.get("xlabel") else 7.0
        top = 3.0
        px0 = self.x + left
        py0 = self.y + self.h - bottom
        px1 = self.x + self.w - right
        py1 = self.y + top
        return px0, py1, px1, py0

    def _scale(self, values):
        lo, hi = min(values), max(values)
        if self.axes.get("ylim"):
            return float(self.axes["ylim"][0]), float(self.axes["ylim"][1])
        want_zero = (self.c.get("type") in (None, "bar", "grouped_bar")) and lo >= 0
        if hi == lo:
            hi = lo + (abs(lo) * 0.15 or 1.0)
        pad = (hi - lo) * 0.08
        lo = lo - pad if lo < 0 else (0.0 if want_zero else lo - pad)
        hi = hi + pad
        return lo, hi

    # ---------------------------------------------------------------- draw
    def draw(self):
        ctype = self.c.get("type") or "bar"
        if ctype == "heatmap":
            return self._heatmap()
        cats = [str(v) for v in (self.c.get("categories") or [])]
        series = self.c.get("series") or []
        if not series and self.c.get("values"):
            series = [{"name": self.c.get("name") or self.axes.get("ylabel") or "",
                       "values": self.c.get("values")}]
        if not series:
            self.s.note("chart.empty", "panel has no series", element=self.c.get("id"))
            return {"ok": False, "reason": "no series"}
        flat = []
        for s in series:
            vals = [float(v) for v in s.get("values") or [] if v is not None]
            flat.extend(vals)
            errs = [abs(float(e)) for e in (s.get("err") or []) if e is not None]
            if errs and vals:
                flat.append(max(vals) + max(errs))
                flat.append(min(vals) - max(errs))
        if not flat:
            self.s.note("chart.empty", "series contain no numbers", element=self.c.get("id"))
            return {"ok": False, "reason": "no numbers"}

        x0, y0_top, x1, y1_bottom = self.layout_box()
        if x1 - x0 < 12 or y1_bottom - y0_top < 8:
            self.s.note("layout.panel_too_small", "chart area below 12x8 mm", element=self.c.get("id"))
            return {"ok": False, "reason": "panel too small"}

        lo, hi = self._scale(flat)
        log = bool(self.axes.get("log"))
        if log and min(flat) <= 0:
            self.s.note("axis.log_fallback", "log axis asked for but data contain <= 0; drew linear",
                        element=self.c.get("id"))
            log = False
        if log:
            lo = max(lo, min(flat) * 0.5)
            hi = hi * 1.2
            f = lambda v: (math.log10(max(v, lo)) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))
        else:
            f = lambda v: (v - lo) / (hi - lo) if hi > lo else 0.5
        self.f = f

        def sy(v):
            return y1_bottom - f(v) * (y1_bottom - y0_top)

        ticks = nice_ticks(lo, hi, 5)
        if log:
            ticks = [10 ** e for e in range(int(math.floor(math.log10(lo))), int(math.ceil(math.log10(hi))) + 1)]
            ticks = [t for t in ticks if lo * 0.999 <= t <= hi * 1.001]
        # grid + y ticks
        if self.axes.get("grid", True):
            for t in ticks:
                yy = sy(t)
                self.s.line(x0, yy, x1, yy, stroke=GRID_COLOR, sw=0.15, layer="chart")
        for t in ticks:
            yy = sy(t)
            self.s.line(x0 - 0.8, yy, x0, yy, stroke=AXIS_COLOR, sw=0.25, layer="chart")
            self.s.text(x0 - 1.4, yy + TICK_PT * 0.353 * 0.35, _fmt_tick(t), size=TICK_PT,
                        anchor="end", color=TEXT_COLOR, layer="chart")
        # frame
        self.s.line(x0, y0_top, x0, y1_bottom, stroke=AXIS_COLOR, sw=0.3, layer="chart")
        self.s.line(x0, y1_bottom, x1, y1_bottom, stroke=AXIS_COLOR, sw=0.3, layer="chart")

        if self.axes.get("ylabel"):
            self.s.text(x0 - 9.2, (y0_top + y1_bottom) / 2,
                        self.axes["ylabel"], size=LABEL_PT, anchor="middle",
                        rotate=90, layer="chart")

        if ctype == "bar":
            out = self._bars(cats, series, x0, x1, y1_bottom, sy)
        elif ctype == "line":
            out = self._lines(cats, series, x0, x1, sy, markers=True)
        elif ctype == "scatter":
            out = self._lines(cats, series, x0, x1, sy, markers=True, lines=False)
        else:
            out = self._bars(cats, series, x0, x1, y1_bottom, sy)

        if self.axes.get("xlabel"):
            self.s.text((x0 + x1) / 2, y1_bottom + 7.4, self.axes["xlabel"],
                        size=LABEL_PT, anchor="middle", layer="chart")
        if (self.c.get("legend") or {}).get("show") and len(series) > 1:
            self._legend(series, x1, y0_top)
        return out

    # ---------------------------------------------------------------- bars
    def _bars(self, cats, series, x0, x1, baseline, sy):
        n = max(1, len(cats) or len(series[0].get("values") or []))
        if not cats:
            cats = [str(i + 1) for i in range(n)]
        slot = (x1 - x0) / n
        ns = max(1, len(series))
        group_w = slot * 0.74
        bar_w = group_w / ns
        labels = []
        label_max_w = 0.0
        for i, cat in enumerate(cats):
            cx = x0 + slot * (i + 0.5)
            for j, s in enumerate(series):
                vals = s.get("values") or []
                if i >= len(vals) or vals[i] is None:
                    continue
                v = float(vals[i])
                bx = cx - group_w / 2 + bar_w * j
                top = sy(v)
                ytop, ybot = min(top, baseline), max(top, baseline)
                color = colors.resolve_color(s.get("color") or ("c%d" % (j + 1)), self.palette)
                self.s.rect(bx, ytop, max(bar_w - 0.25, 0.4), max(ybot - ytop, 0.15),
                            fill=color, stroke=None, layer="chart",
                            el={"kind": "bar", "label": "%s / %s" % (cat, s.get("name", "")),
                                "value": v, "source": s.get("source")})
                err = (s.get("err") or [None] * len(vals))
                top_err = None
                if i < len(err) and err[i] is not None:
                    e = abs(float(err[i]))
                    yang = v + e
                    ye1, ye2 = sy(yang), sy(min(v - e, v - e))
                    xm = bx + (bar_w - 0.25) / 2
                    self.s.line(xm, ye1, xm, ye2, stroke="#222222", sw=0.3, layer="chart")
                    self.s.line(xm - 1.0, ye1, xm + 1.0, ye1, stroke="#222222", sw=0.3, layer="chart")
                    self.s.line(xm - 1.0, ye2, xm + 1.0, ye2, stroke="#222222", sw=0.3, layer="chart")
                    top_err = ye1
                if (self.c.get("labels") or {}).get("values", False):
                    txt = fmt_num(v)
                    tw = text_width_mm(txt, VALUE_PT, self.font)
                    if tw <= max(bar_w * 0.98, 3.0):
                        anchor_y = top_err if (top_err is not None and v >= 0) else ytop
                        ytxt = anchor_y - 0.9 if v >= 0 else ybot + VALUE_PT * 0.353 + 0.6
                        self.s.value_label(bx + (bar_w - 0.25) / 2, ytxt, txt, v,
                                           (s.get("source") or {}).get("ref", ""),
                                           size=VALUE_PT)
                        labels.append(txt)
                        label_max_w = max(label_max_w, tw)
                    else:
                        self.s.note("label.skipped_value", "value label wider than bar: %s" % txt,
                                    element=self.c.get("id"))
        # category labels, rotate when needed
        max_cat = max([text_width_mm(c, TICK_PT, self.font) for c in cats] or [0])
        rotate = 0
        if max_cat > slot * 0.92:
            rotate = 35 if max_cat < slot * 1.6 else 55
            if max_cat > slot * 2.4:
                rotate = 90
        for i, cat in enumerate(cats):
            cx = x0 + slot * (i + 0.5)
            if rotate:
                self.s.text(cx, baseline + 2.0, cat, size=TICK_PT, anchor="end",
                            rotate=rotate, layer="chart")
            else:
                for k, line in enumerate(self._wrap_cat(cat, slot)):
                    self.s.text(cx, baseline + 2.0 + k * line_height_mm(TICK_PT), line,
                                size=TICK_PT, anchor="middle", layer="chart")
        return {"ok": True, "value_labels": len(labels), "categories": len(cats),
                "series": len(series), "x_rotate": rotate}

    def _wrap_cat(self, cat, width):
        if text_width_mm(cat, TICK_PT, self.font) <= width * 0.95 or " " not in cat:
            return [cat]
        words, lines, cur = cat.split(" "), [], ""
        for w in words:
            cand = (cur + " " + w).strip()
            if text_width_mm(cand, TICK_PT, self.font) <= width * 0.95:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines[:2]

    # --------------------------------------------------------------- lines
    def _lines(self, cats, series, x0, x1, sy, markers=True, lines=True):
        n = max(len(cats), max([len(s.get("values") or []) for s in series] or [0]), 1)
        xs = [x0 + (x1 - x0) * (i + 0.5) / n for i in range(n)]
        count = 0
        for j, s in enumerate(series):
            vals = s.get("values") or []
            color = colors.resolve_color(s.get("color") or ("c%d" % (j + 1)), self.palette)
            pts = [(xs[i], sy(float(v))) for i, v in enumerate(vals)
                   if i < n and v is not None]
            if lines and len(pts) > 1:
                d = "M " + " L ".join("%.4f %.4f" % p for p in pts)
                self.s.path(d, fill=None, stroke=color, sw=0.45, layer="chart")
            if markers:
                for i, (px, py) in enumerate(pts):
                    self.s.ellipse(px, py, 0.9, 0.9, fill=color, stroke="#FFFFFF", sw=0.2,
                                   layer="chart")
                    v = float(vals[i])
                    if (self.c.get("labels") or {}).get("values", False):
                        self.s.value_label(px, py - 1.6, fmt_num(v), v,
                                           (s.get("source") or {}).get("ref", ""),
                                           size=VALUE_PT)
                        count += 1
            for i, v in enumerate(vals):
                if i >= len(vals) or v is None:
                    continue
                err = (s.get("err") or [None] * len(vals))
                if i < len(err) and err[i] is not None:
                    e = abs(float(err[i]))
                    px, py = xs[i], sy(float(v))
                    self.s.line(px, sy(float(v) + e), px, sy(max(float(v) - e, 0)),
                                stroke=color, sw=0.3, layer="chart")
        if cats:
            slot = (x1 - x0) / n
            rotate = 0
            max_cat = max([text_width_mm(c, TICK_PT, self.font) for c in cats] or [0])
            if max_cat > slot * 0.92:
                rotate = 35
            base_y = self.y + self.h - (9.0 if self.axes.get("xlabel") else 7.0) + 2.0
            for i, cat in enumerate(cats):
                if rotate:
                    self.s.text(xs[i], base_y, cat, size=TICK_PT,
                                anchor="end", rotate=rotate, layer="chart")
                else:
                    self.s.text(xs[i], base_y, cat, size=TICK_PT,
                                anchor="middle", layer="chart")
        return {"ok": True, "value_labels": count, "categories": len(cats),
                "series": len(series)}

    # ------------------------------------------------------------- heatmap
    def _heatmap(self):
        matrix = self.c.get("matrix") or []
        if not matrix:
            self.s.note("chart.empty", "heatmap without matrix", element=self.c.get("id"))
            return {"ok": False, "reason": "no matrix"}
        nr, nc = len(matrix), len(matrix[0])
        x0, yt, x1, yb = self.layout_box()
        cbar_w = 3.2
        grid_w = (x1 - x0) - cbar_w - 3.0
        cell_w, cell_h = grid_w / nc, (yb - yt) / nr
        flat = [float(v) for row in matrix for v in row if v is not None]
        lo, hi = min(flat), max(flat)
        ramp = self.c.get("ramp") or "blue"
        for r in range(nr):
            for c in range(nc):
                v = matrix[r][c]
                t = 0.0 if hi == lo else (float(v) - lo) / (hi - lo)
                fill = colors.ramp_color(ramp, t)
                self.s.rect(x0 + c * cell_w, yt + r * cell_h, cell_w, cell_h,
                            fill=fill, stroke="#FFFFFF", sw=0.25, layer="chart",
                            el={"kind": "heatmap_cell", "label": "%d,%d" % (r, c),
                                "value": v, "source": self.c.get("source")})
                if (self.c.get("labels") or {}).get("values") and cell_w > 6 and cell_h > 4:
                    self.s.value_label(x0 + (c + 0.5) * cell_w, yt + (r + 0.5) * cell_h + 1.0,
                                       fmt_num(v), v, "", size=5.0,
                                       color=colors.readable_text_color(fill))
        rows = [str(v) for v in (self.c.get("rows") or range(nr))]
        cols = [str(v) for v in (self.c.get("categories") or range(nc))]
        for r, name in enumerate(rows[:nr]):
            self.s.text(x0 - 1.2, yt + (r + 0.5) * cell_h + 1.0, name, size=TICK_PT,
                        anchor="end", layer="chart")
        rotate = 0
        if max([text_width_mm(c, TICK_PT, self.font) for c in cols] or [0]) > cell_w * 0.9:
            rotate = 45
        for c, name in enumerate(cols[:nc]):
            if rotate:
                self.s.text(x0 + (c + 0.5) * cell_w, yb + 2.0, name, size=TICK_PT,
                            anchor="end", rotate=rotate, layer="chart")
            else:
                self.s.text(x0 + (c + 0.5) * cell_w, yb + 2.0, name, size=TICK_PT,
                            anchor="middle", layer="chart")
        # colour bar with 5 ticks
        bx = x1 - cbar_w
        steps = 24
        for k in range(steps):
            t = 1 - k / (steps - 1.0)
            self.s.rect(bx, yt + (yb - yt) * k / steps, cbar_w, (yb - yt) / steps + 0.02,
                        fill=colors.ramp_color(ramp, t), stroke=None, layer="chart")
        for k in range(5):
            t = k / 4.0
            v = lo + (hi - lo) * t
            self.s.text(bx + cbar_w + 0.8, yb - t * (yb - yt) + 1.2, _fmt_tick(v),
                        size=5.0, anchor="start", layer="chart")
        unit = (self.c.get("unit") or "").strip()
        if unit:
            self.s.text(bx + cbar_w / 2, yt - 1.4, unit, size=5.2, anchor="middle", layer="chart")
        return {"ok": True, "rows": nr, "cols": nc, "value_labels": int(
            (self.c.get("labels") or {}).get("values", False)) * nr * nc}

    # -------------------------------------------------------------- legend
    def _legend(self, series, x1, y0):
        y = y0 + 2.0
        for j, s in enumerate(series):
            color = colors.resolve_color(s.get("color") or ("c%d" % (j + 1)), self.palette)
            self.s.rect(x1 + 1.0, y - 1.6, 2.4, 2.4, fill=color, stroke=None, layer="annotation")
            self.s.text(x1 + 4.2, y + 0.4, str(s.get("name") or "series %d" % (j + 1))[:28],
                        size=LEGEND_PT, anchor="start", layer="annotation")
            y += 4.0


def draw(scene, box, cspec, palette="okabe_ito", font=None):
    return Plot(scene, box, cspec, palette, font).draw()
