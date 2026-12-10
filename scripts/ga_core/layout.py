"""Composition and layout: page frame, panels, schematic diagrams, legends.

Everything is deterministic: identical specs give identical coordinates, so the
rendered SVG can be hashed and compared across runs.
"""
from __future__ import annotations

import math

from . import colors, chart
from .metrics import (text_width_mm, fit_text, line_height_mm, wrap_text,
                      resolve_family, cjk_font, font_covers)
from .util import clamp, fmt_num, has_cjk

MM = 1.0

CANVAS_PRESETS = {
    "single_column": (90.0, 90.0),
    "double_column": (180.0, 120.0),
    "square": (180.0, 180.0),
    "wide": (240.0, 120.0),
    "poster": (300.0, 200.0),
    # journal widths (mm), height chosen for a 1.4-1.6 : 1 abstract
    "nature_single": (89.0, 70.0),
    "nature_double": (183.0, 120.0),
    "science_double": (183.0, 110.0),
    "cell_double": (174.0, 120.0),
    "a4_landscape": (277.0, 190.0),
}

DEFAULT_STYLE = {
    "font_family": ["DejaVu Sans", "Arial", "Liberation Sans"],
    "base_pt": 7.0,
    "tick_pt": 5.6,
    "label_pt": 6.4,
    "title_pt": 11.0,
    "subtitle_pt": 7.2,
    "panel_letter_pt": 9.5,
    "panel_title_pt": 7.2,
    "node_pt": 6.6,
    "sublabel_pt": 5.6,
    "footnote_pt": 5.0,
    "takeaway_pt": 7.4,
    "line_mm": 0.25,
    "corner_mm": 1.5,
    "panel_fill": "#FBFCFE",
    "panel_stroke": "#C9D2DA",
    "text_color": "#111111",
    "muted_color": "#555555",
    "margin_mm": 4.0,
    "gap_mm": 3.0,
}

ROLE_COLORS = {
    "problem": "#E8EEF6",
    "method": "#EAF3EC",
    "result": "#FDF2E6",
    "conclusion": "#F3EAF4",
    "context": "#EDF1F4",
}


class Composer:
    def __init__(self, scene, spec, evidence=None):
        self.s = scene
        self.spec = spec
        self.style = dict(DEFAULT_STYLE)
        self.style.update(spec.get("style") or {})
        fams = self.style.get("font_family") or DEFAULT_STYLE["font_family"]
        resolved = resolve_family(fams)["family"]
        self.fonts = [resolved] + [f for f in fams if f != resolved]
        self.cjk_family, self.cjk_path = cjk_font()
        if self.cjk_family and self.cjk_family not in self.fonts:
            self.fonts = self.fonts + [self.cjk_family]
        self.palette = spec.get("palette") or "okabe_ito"
        self.body = [0, 0, scene.w, scene.h]
        self.info = {"panels": {}, "overflows": [], "nodes": 0, "edges": 0,
                     "charts": [], "warnings": []}

    # ------------------------------------------------------------- helpers
    def t(self, x, y, text, size=None, anchor="start", color=None, weight="normal",
          rotate=0, layer="text", el=None, label=None, meta=None):
        fams = self.fonts
        if self.cjk_family and has_cjk(text):
            fams = [self.cjk_family] + [f for f in self.fonts if f != self.cjk_family]
        return self.s.text(x, y, text, size=size or self.style["base_pt"],
                           color=color or self.style["text_color"], anchor=anchor,
                           weight=weight, family=fams, rotate=rotate,
                           layer=layer, el=el, label=label, meta=meta)

    def _fit(self, text, w, h, size, weight="normal", min_pt=5.0):
        res = fit_text(text, w, h, size, min_pt=min_pt, families=self.fonts,
                       weight=weight, leading=1.2)
        if res["overflow"]:
            self.info["overflows"].append({"text": text[:40], "box_mm": [round(w, 2), round(h, 2)],
                                           "size_pt": res["size_pt"]})
            self.s.note("text.overflow", "truncated/last-resort fit: %s" % text[:60])
        return res

    def _draw_fitted(self, box, text, size, weight="normal", anchor="middle",
                     color=None, min_pt=5.0, valign="center", layer="text", el=None,
                     label=None, max_lines=4):
        x, y, w, h = box
        res = self._fit(text, w, h, size, weight=weight, min_pt=min_pt)
        lines = res["lines"][:max_lines]
        if not lines:
            return res
        lh = line_height_mm(res["size_pt"], 1.2)
        block = len(lines) * lh
        if valign == "center":
            top = y + (h - block) / 2 + res["size_pt"] * 0.353 * 0.78
        elif valign == "top":
            top = y + res["size_pt"] * 0.353 * 0.78
        else:
            top = y + h - block + res["size_pt"] * 0.353 * 0.78
        cx = x + w / 2 if anchor == "middle" else (x if anchor == "start" else x + w)
        for i, line in enumerate(lines):
            self.t(cx, top + i * lh, line, size=res["size_pt"], anchor=anchor,
                   color=color, weight=weight, layer=layer, el=el if i == 0 else None,
                   label=label if i == 0 else None)
        return res

    # --------------------------------------------------------------- page
    def build(self):
        spec = self.spec
        s = self.s
        st = self.style
        margin = float(st["margin_mm"])
        fig = spec.get("figure") or {}
        s.rect(0, 0, s.w, s.h, fill="#FFFFFF", stroke=None, layer="background")

        top = margin
        title = (fig.get("title") or "").strip()
        subtitle = (fig.get("subtitle") or "").strip()
        avail = s.w - 2 * margin
        if title:
            size = float(st["title_pt"])
            res = self._fit(title, avail, 12.0, size, weight="bold", min_pt=8.0)
            lines = res["lines"][:3] or [title]
            lh = line_height_mm(res["size_pt"], 1.18)
            for i, line in enumerate(lines):
                self.t(s.w / 2, top + res["size_pt"] * 0.353 + i * lh, line,
                       size=res["size_pt"], anchor="middle", weight="bold", layer="header")
            top += len(lines) * lh + 1.2
        if subtitle:
            res_s = self._fit(subtitle, avail, 8.0, st["subtitle_pt"], min_pt=5.4)
            lh_s = line_height_mm(res_s["size_pt"], 1.2)
            for i, line in enumerate(res_s["lines"][:2]):
                self.t(s.w / 2, top + res_s["size_pt"] * 0.353 + i * lh_s, line,
                       size=res_s["size_pt"], anchor="middle",
                       color=st["muted_color"], layer="header")
            top += len(res_s["lines"][:2]) * lh_s + 1.0
        if title or subtitle:
            s.line(margin, top + 0.8, s.w - margin, top + 0.8, stroke="#E3E8EC", sw=0.3,
                   layer="header")
            top += 2.2

        # footer blocks, measured from the bottom
        bottom = s.h - margin
        footer = []
        legend = spec.get("legend") or {}
        if legend.get("items"):
            legend_h = self._legend_height(legend["items"], s.w - 2 * margin)
            footer.append(("legend", legend_h))
            bottom -= legend_h
        takeaway = (fig.get("takeaway") or "").strip()
        if takeaway:
            footer.append(("takeaway", 9.5))
            bottom -= 9.5
        foot_notes = self._footnote_lines(s.w - 2 * margin)
        if foot_notes:
            fh = len(foot_notes) * line_height_mm(st["footnote_pt"]) + 1.0
            footer.append(("footnotes", fh))
            bottom -= fh

        self.body = [margin, top, s.w - margin, bottom]
        if self.body[3] - self.body[1] < 20:
            self.s.note("layout.body_too_small", "header and footer leave < 20 mm for panels")
            self.body = [margin, top, s.w - margin, s.h - margin]

        self._panels(self.body)

        y = bottom
        if any(k == "takeaway" for k, _ in footer):
            self._takeaway(y, takeaway)
            y += 9.5
        if any(k == "legend" for k, _ in footer):
            self._legend(y, legend["items"])
            y += self._legend_height(legend["items"], s.w - 2 * margin)
        if foot_notes:
            for i, line in enumerate(foot_notes):
                self.t(margin, y + (i + 1) * line_height_mm(st["footnote_pt"]) - 0.6,
                       line, size=st["footnote_pt"], color=st["muted_color"], layer="footer")
        return self.info

    def _footnote_lines(self, width=None):
        fig = self.spec.get("figure") or {}
        raw = []
        for item in (self.spec.get("annotations") or []):
            if item.get("type") == "condition" and item.get("footer", True):
                raw.append("Conditions: " + str(item.get("text") or ""))
        note = (fig.get("caption") or "").strip()
        if note:
            raw.append(note)
        src = (self.spec.get("provenance") or {}).get("source_line")
        if src:
            raw.append(src)
        raw = [ln for ln in raw if ln]
        if not raw:
            return []
        if width is None:
            return raw
        out = []
        for ln in raw:
            out.extend(wrap_text(ln, width, float(self.style["footnote_pt"]),
                                 self.fonts) or [ln])
        return out

    # ------------------------------------------------------------- panels
    def _panels(self, body):
        spec = self.spec
        panels = spec.get("panels") or []
        if not panels:
            self.s.note("layout.no_panels", "spec has no panels")
            return
        x0, y0, x1, y1 = body
        gap = float(self.style["gap_mm"])
        layout = spec.get("layout") or {}
        template = layout.get("template") or "auto"
        n = len(panels)
        boxes = []
        if template == "custom" or all(p.get("box") for p in panels):
            for p in panels:
                bx = p.get("box") or [0, 0, 1, 1]
                boxes.append([x0 + bx[0] * (x1 - x0), y0 + bx[1] * (y1 - y0),
                              (bx[2]) * (x1 - x0), (bx[3]) * (y1 - y0)])
        elif template == "row" or (template == "auto" and n <= 3):
            w = (x1 - x0 - gap * (n - 1)) / n
            boxes = [[x0 + i * (w + gap), y0, w, y1 - y0] for i in range(n)]
        elif template == "top_bottom":
            top_h = (y1 - y0) * 0.52 - gap / 2
            bot_h = (y1 - y0) - top_h - gap
            boxes = [[x0, y0, x1 - x0, top_h]]
            w = (x1 - x0 - gap * (n - 2)) / max(1, n - 1)
            for i in range(n - 1):
                boxes.append([x0 + i * (w + gap), y0 + top_h + gap, w, bot_h])
        elif template == "main_left":
            lw = (x1 - x0) * 0.56 - gap / 2
            rw = (x1 - x0) - lw - gap
            boxes = [[x0, y0, lw, y1 - y0]]
            m = n - 1
            h = (y1 - y0 - gap * (m - 1)) / max(1, m)
            for i in range(m):
                boxes.append([x0 + lw + gap, y0 + i * (h + gap), rw, h])
        else:
            cols = int(layout.get("cols") or (2 if n > 1 else 1))
            rows = int(math.ceil(n / float(cols)))
            w = (x1 - x0 - gap * (cols - 1)) / cols
            h = (y1 - y0 - gap * (rows - 1)) / rows
            for i, p in enumerate(panels):
                r, c = divmod(i, cols)
                boxes.append([x0 + c * (w + gap), y0 + r * (h + gap), w, h])

        for p, box in zip(panels, boxes):
            self._panel(p, box)

    def _panel(self, p, box):
        s, st = self.s, self.style
        pid = str(p.get("id") or "a")
        x, y, w, h = box
        role = (p.get("role") or "").lower()
        kind = ((self.spec.get("figure") or {}).get("kind") or "graphical_abstract").lower()
        if kind == "chart" and not p.get("background"):
            fill, stroke = "#FFFFFF", "#E3E7EA"
        else:
            fill = p.get("background") or ROLE_COLORS.get(role, st["panel_fill"])
            stroke = p.get("border") or st["panel_stroke"]
        s.register_panel(pid, box=[round(v, 3) for v in box], role=role,
                         title=p.get("title") or "")
        s.panel(pid)
        s.rect(x, y, w, h, fill=fill, stroke=stroke, sw=0.3, rx=st["corner_mm"],
               layer="panel", label="panel " + pid)

        pad = 2.6
        cy = y + pad
        header_h = 0.0
        title = (p.get("title") or "").strip()
        if p.get("letter", True) or title:
            letter = pid.upper() if p.get("letter", True) else ""
            size_l = float(st["panel_letter_pt"])
            size_t = float(st["panel_title_pt"])
            base = cy + size_l * 0.353
            cx = x + pad
            if letter:
                self.t(cx, base, letter, size=size_l, weight="bold", color="#0072B2",
                       layer="annotation", label="panel letter")
                cx += text_width_mm(letter, size_l, self.fonts, "bold") + 1.6
            if title:
                avail = x + w - pad - cx
                res = self._fit(title, avail, size_t * 0.353 * 1.6, size_t,
                                weight="bold", min_pt=5.6)
                line = res["lines"][0] if res["lines"] else title
                self.t(cx, base, line, size=res["size_pt"], weight="bold", layer="annotation")
            header_h = size_l * 0.353 + 2.2
        content = [x + pad, y + pad + header_h, w - 2 * pad, h - 2 * pad - header_h]
        self.info["panels"][pid] = {"box": [round(v, 3) for v in box],
                                    "content": [round(v, 3) for v in content],
                                    "role": role}

        ptype = p.get("type") or ("chart" if p.get("chart") else "diagram")
        if ptype == "chart":
            self._chart_panel(p, content, pid)
        elif ptype == "text":
            self._text_panel(p, content)
        else:
            self._diagram_panel(p, content, pid)
        self._panel_annotations(p, box, pid, p.get("annotations") or [], local=True)
        self._panel_annotations(p, box, pid, self.spec.get("annotations") or [], local=False)

    def _panel_annotations(self, p, box, pid, annotations, local=False):
        x, y, w, h = box
        for ann in annotations:
            if not isinstance(ann, dict):
                continue
            if local:
                if ann.get("panel") not in (None, pid):
                    continue
            elif ann.get("panel") != pid:
                continue
            kind = ann.get("type")
            if kind == "condition" and ann.get("footer", True):
                continue
            if kind == "scalebar":
                length = float(ann.get("length_mm") or 10)
                length = min(length, w * 0.45)
                bx = x + 3.0
                by = y + h - 4.2
                self.s.line(bx, by, bx + length, by, stroke="#111111", sw=0.5,
                            layer="annotation", cap="butt")
                self.s.line(bx, by - 1.0, bx, by + 1.0, stroke="#111111", sw=0.4,
                            layer="annotation")
                self.s.line(bx + length, by - 1.0, bx + length, by + 1.0,
                            stroke="#111111", sw=0.4, layer="annotation")
                self.t(bx + length / 2, by - 1.6, ann.get("text") or "",
                       size=5.4, anchor="middle", layer="annotation")
            elif kind == "condition":
                label = str(ann.get("text") or "")
                tw = text_width_mm(label, 5.2, self.fonts) + 2.4
                cx = x + w - tw - 2.0
                cy = y + 2.0
                self.s.rect(cx, cy, tw, 3.6, fill="#FFFFFF", stroke="#CCD4DA", sw=0.25,
                            rx=1.2, layer="annotation")
                self.t(cx + tw / 2, cy + 2.6, label, size=5.2, anchor="middle",
                       color=self.style["muted_color"], layer="annotation")
            elif kind == "note":
                self._draw_fitted([x + 2.6, y + h - 6.2, w - 5.2, 5.4],
                                  ann.get("text") or "", 5.2, anchor="start",
                                  color=self.style["muted_color"], valign="bottom")

    # ------------------------------------------------------------ diagram
    def _diagram_panel(self, p, content, pid):
        nodes = p.get("nodes") or []
        edges = p.get("edges") or []
        if not nodes:
            self.s.note("panel.empty", "panel %s has no nodes" % pid)
            self._placeholder(content, "no content")
            return
        placed = self._place_nodes(nodes, edges, content)
        for node in nodes:
            self._draw_node(node, placed[str(node.get("id"))])
        for edge in edges:
            self._draw_edge(edge, placed, content)
        for note in (p.get("captions") or []):
            self._draw_fitted([content[0], content[1] + content[3] - 5.0, content[2], 4.8],
                              note, 5.2, anchor="start", color=self.style["muted_color"],
                              valign="bottom")

    def _placeholder(self, content, text):
        x, y, w, h = content
        self.s.rect(x, y, w, h, fill="#FFFFFF", stroke="#DDDDDD", sw=0.25, rx=1.0,
                    dash="dash", layer="shape")
        self._draw_fitted([x + 2, y + h / 2 - 3, w - 4, 6], text, 6.0,
                          color=self.style["muted_color"])

    def _min_node_w(self, node):
        size = float(node.get("size_pt") or self.style["node_pt"])
        label = str(node.get("label") or "")
        words = label.split() + str(node.get("sublabel") or "").split()
        longest = max([text_width_mm(w, size * 0.92, self.fonts) for w in words] or [0])
        return max(16.0, longest + 5.0)

    def _place_nodes(self, nodes, edges, content):
        x, y, w, h = content
        out = {}
        ids = [str(n.get("id")) for n in nodes]
        explicit = all(n.get("pos") for n in nodes)
        if explicit:
            for n in nodes:
                fx, fy = n["pos"]
                nw, nh = (n.get("size") or [26, 11])[:2]
                nw, nh = min(float(nw), w), min(float(nh), h)
                out[str(n.get("id"))] = [x + fx * w - nw / 2, y + fy * h - nh / 2, nw, nh]
            return out

        # layered layout from the directed edges
        depth = {i: 0 for i in ids}
        links = [(str(e.get("from")), str(e.get("to"))) for e in edges
                 if str(e.get("from")) in depth and str(e.get("to")) in depth]
        for _ in range(len(ids)):
            changed = False
            for a, b in links:
                if depth[b] < depth[a] + 1 and depth[a] + 1 < len(ids):
                    depth[b] = depth[a] + 1
                    changed = True
            if not changed:
                break
        levels = {}
        for i in ids:
            levels.setdefault(depth[i], []).append(i)
        ncols = len(levels)
        max_rows = max(len(v) for v in levels.values())
        need_w = max([self._min_node_w(n) for n in nodes] or [20.0])

        # horizontal chain when every column can host its label
        if (ncols <= 4 and len(ids) <= 6 and (w / ncols) * 0.92 >= need_w
                and (len(ids) <= 3 or (w / ncols) >= 24.0)):
            cw = w / ncols
            ch_row = h / max_rows
            nw = min(cw * 0.9, 42)
            nh = min(ch_row * 0.72, 16, h * 0.6)
            for col, members in levels.items():
                total = len(members) * nh + (len(members) - 1) * 3.0
                start = y + (h - total) / 2
                for k, i in enumerate(members):
                    out[i] = [x + col * cw + (cw - nw) / 2, start + k * (nh + 3.0), nw, nh]
            return out

        # vertical chain: one node per row, ordered by depth then spec order
        order = sorted(ids, key=lambda i: (depth[i], ids.index(i)))
        gap = 3.0
        spans = [abs(depth[t] - depth[f]) for f, t in links]
        lane = 0.80 if any(s >= 2 for s in spans) else 0.92
        nw = min(w * lane, max(need_w, 24.0))
        nh = (h - gap * (len(order) - 1)) / len(order)
        if nh >= 9.0:
            nh = min(nh, 18.0)
            total = len(order) * nh + gap * (len(order) - 1)
            start = y + (h - total) / 2
            for k, i in enumerate(order):
                out[i] = [x + (w - nw) / 2, start + k * (nh + gap), nw, nh]
            return out

        # dense grid fallback: two columns with serpentine reading order when possible
        cols = 2 if 3 <= len(ids) <= 6 and w < 110 else int(math.ceil(math.sqrt(len(ids))))
        rows = int(math.ceil(len(ids) / float(cols)))
        cw, ch = w / cols, h / rows
        nw = min(cw * 0.88, 46.0)
        nh = min(ch * 0.72, 20)
        for k, i in enumerate(order):
            r = k // cols
            c = (k % cols) if r % 2 == 0 else (cols - 1 - (k % cols))
            out[i] = [x + c * cw + (cw - nw) / 2, y + r * ch + (ch - nh) / 2, nw, nh]
        return out

    def _draw_node(self, node, box):
        s, st = self.s, self.style
        nid = str(node.get("id"))
        x, y, w, h = box
        shape = (node.get("shape") or "roundrect").lower()
        fill = colors.resolve_color(node.get("fill") or "#FFFFFF", self.palette)
        stroke = node.get("stroke") or "#333333"
        sw = float(node.get("sw") or 0.3)
        dash = node.get("dash")
        src = node.get("source")
        el = {"kind": "node", "label": node.get("label") or nid, "source": src,
              "shape": shape, "box": [round(v, 3) for v in box]}
        label = node.get("label") or ""
        sub = node.get("sublabel") or ""
        cx, cy = x + w / 2, y + h / 2
        if shape == "ellipse":
            s.ellipse(cx, cy, w / 2, h / 2, fill=fill, stroke=stroke, sw=sw, dash=dash,
                      layer="shape", el=el, label=label)
        elif shape == "hexagon":
            pts = [(x + h * 0.28, y), (x + w - h * 0.28, y), (x + w, cy),
                   (x + w - h * 0.28, y + h), (x + h * 0.28, y + h), (x, cy)]
            s.polygon(pts, fill=fill, stroke=stroke, sw=sw, dash=dash, layer="shape",
                      el=el, label=label)
        elif shape == "diamond":
            pts = [(cx, y), (x + w, cy), (cx, y + h), (x, cy)]
            s.polygon(pts, fill=fill, stroke=stroke, sw=sw, dash=dash, layer="shape",
                      el=el, label=label)
        elif shape == "cell":
            s.ellipse(cx, cy, w / 2, h / 2, fill=fill, stroke=stroke, sw=sw + 0.15,
                      layer="shape", el=el, label=label)
            s.ellipse(cx - w * 0.08, cy - h * 0.04, w * 0.17, h * 0.2,
                      fill=colors.mix(fill or "#FFFFFF", "#8899AA", 0.35),
                      stroke=stroke, sw=sw * 0.8, layer="shape")
        elif shape == "membrane":
            s.rect(x, y, w, h, fill=fill, stroke=stroke, sw=sw + 0.35, rx=0,
                   layer="shape", el=el, label=label)
            s.line(x, cy, x + w, cy, stroke=stroke, sw=sw, dash="dash", layer="shape")
        else:
            rx = float(node.get("rx") if node.get("rx") is not None else st["corner_mm"])
            s.rect(x, y, w, h, fill=fill, stroke=stroke, sw=sw, rx=rx, dash=dash,
                   layer="shape", el=el, label=label)

        has_text = bool(label or sub)
        if not has_text:
            return
        inner_pad = 1.6 if shape not in ("ellipse", "cell") else w * 0.16
        tw = w - 2 * inner_pad
        size = float(node.get("size_pt") or self.style["node_pt"])
        if sub:
            res_l = self._fit(label, tw, h * 0.55, size, weight="bold", min_pt=5.0)
            lh = line_height_mm(res_l["size_pt"], 1.2)
            res_s = self._fit(sub, tw, h * 0.4, self.style["sublabel_pt"], min_pt=5.0)
            block = min(len(res_l["lines"]), 2) * lh + min(len(res_s["lines"]), 2) * line_height_mm(res_s["size_pt"], 1.15)
            top = cy - block / 2 + res_l["size_pt"] * 0.353 * 0.8
            for i, line in enumerate(res_l["lines"][:2]):
                self.t(cx, top + i * lh, line, size=res_l["size_pt"], anchor="middle",
                       weight="bold", color=node.get("text_color"))
            top2 = top + min(len(res_l["lines"]), 2) * lh
            for i, line in enumerate(res_s["lines"][:2]):
                self.t(cx, top2 + i * line_height_mm(res_s["size_pt"], 1.15), line,
                       size=res_s["size_pt"], anchor="middle",
                       color=node.get("text_color") or self.style["muted_color"])
        else:
            res = self._fit(label, tw, h * 0.86, size, weight=node.get("weight") or "normal",
                            min_pt=5.0)
            lh = line_height_mm(res["size_pt"], 1.2)
            block = len(res["lines"]) * lh
            top = cy - block / 2 + res["size_pt"] * 0.353 * 0.8
            for i, line in enumerate(res["lines"]):
                self.t(cx, top + i * lh, line, size=res["size_pt"], anchor="middle",
                       weight=node.get("weight") or "normal", color=node.get("text_color"))

    def _draw_edge(self, edge, placed, content):
        s = self.s
        a = placed.get(str(edge.get("from")))
        b = placed.get(str(edge.get("to")))
        if not a or not b:
            s.note("edge.missing_node", "edge %s..%s skipped" % (edge.get("from"), edge.get("to")))
            return
        kind = (edge.get("kind") or "activate").lower()
        color = edge.get("color") or "#333333"
        sw = float(edge.get("sw") or 0.42)
        dash = {"transform": "dash", "translocate": "dot"}.get(kind)
        route = edge.get("route") or "auto"
        p1, p2 = self._anchors(a, b)
        el = {"kind": "edge", "label": edge.get("label") or kind,
              "source": edge.get("source"), "relation": kind,
              "from": edge.get("from"), "to": edge.get("to")}
        blocked = self._blocked(p1, p2, placed, a, b)

        if route == "curve" and not blocked:
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            dist = math.hypot(dx, dy) or 1.0
            ux, uy = dx / dist, dy / dist
            end = (p2[0] - ux * 2.16, p2[1] - uy * 2.16)
            nx, ny = -uy, ux
            bow = 0.16 * dist
            c1 = (p1[0] + dx * 0.25 + nx * bow, p1[1] + dy * 0.25 + ny * bow)
            c2 = (end[0] - dx * 0.25 + nx * bow, end[1] - dy * 0.25 + ny * bow)
            s.add("bezier", layer="connector", el=el, p0=p1, c1=c1, c2=c2, p3=end,
                  fill=None, stroke=color, sw=sw, dash=dash, label=edge.get("label"))
            mid = ((p1[0] + 2 * c1[0] + 2 * c2[0] + end[0]) / 6,
                   (p1[1] + 2 * c1[1] + 2 * c2[1] + end[1]) / 6)
            ux, uy = end[0] - c2[0], end[1] - c2[1]
            norm = math.hypot(ux, uy) or 1.0
            ux, uy = ux / norm, uy / norm
            self._draw_head(kind, p2, ux, uy, color, sw, head=2.4)
            if edge.get("label"):
                self._edge_label(mid, str(edge["label"]), color, (ux, uy))
            self.info["edges"] += 1
            return

        pts = [p1, p2]
        if blocked:
            detour = self._detour(a, b, content)
            if detour:
                pts = detour
        # stop the last segment short so the head does not sit on the border
        dx, dy = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
        dist = math.hypot(dx, dy) or 1.0
        ux, uy = dx / dist, dy / dist
        head = 2.4 if kind in ("activate", "inhibit", "transform", "translocate", "flow") else 0.0
        pts[-1] = (pts[-1][0] - ux * head * 0.9, pts[-1][1] - uy * head * 0.9)
        for i in range(len(pts) - 1):
            s.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], stroke=color,
                   sw=sw, dash=dash, layer="connector",
                   el=el if i == 0 else None, label=edge.get("label") if i == 0 else None)
        self._draw_head(kind, p2, ux, uy, color, sw, head=head)
        mid = pts[len(pts) // 2] if len(pts) > 2 else (
            (pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)
        if edge.get("label"):
            self._edge_label(mid, str(edge["label"]), color, (ux, uy))
        self.info["edges"] += 1

    def _draw_head(self, kind, tip_point, ux, uy, color, sw, head=2.4):
        s = self.s
        if kind == "inhibit":
            nx, ny = -uy, ux
            half = 1.6
            tipx, tipy = tip_point[0] - ux * 0.4, tip_point[1] - uy * 0.4
            s.line(tipx - nx * half, tipy - ny * half, tipx + nx * half, tipy + ny * half,
                   stroke=color, sw=sw + 0.15, layer="connector")
        elif head:
            nx, ny = -uy, ux
            tip = (tip_point[0] - ux * 0.2, tip_point[1] - uy * 0.2)
            base = (tip[0] - ux * head, tip[1] - uy * head)
            pts = [tip, (base[0] + nx * head * 0.42, base[1] + ny * head * 0.42),
                   (base[0] - nx * head * 0.42, base[1] - ny * head * 0.42)]
            s.polygon(pts, fill=color, stroke=color, sw=0.1, layer="connector")

    @staticmethod
    def _seg_hits(p1, p2, box, shrink=0.6):
        x, y, w, h = box
        x0, y0, x1, y1 = x + shrink, y + shrink, x + w - shrink, y + h - shrink
        # Liang-Barsky clipping test
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        t0, t1 = 0.0, 1.0
        for p, q in ((-dx, p1[0] - x0), (dx, x1 - p1[0]),
                     (-dy, p1[1] - y0), (dy, y1 - p1[1])):
            if abs(p) < 1e-9:
                if q < 0:
                    return False
            else:
                r = q / p
                if p < 0:
                    if r > t1:
                        return False
                    if r > t0:
                        t0 = r
                else:
                    if r < t0:
                        return False
                    if r < t1:
                        t1 = r
        return t0 <= t1

    def _blocked(self, p1, p2, placed, a, b):
        for nid, box in placed.items():
            if box is a or box is b:
                continue
            if self._seg_hits(p1, p2, box):
                return True
        return False

    def _detour(self, a, b, content):
        ax, ay, aw, ah = a
        bx, by, bw, bh = b
        cx, cy, cw, ch = content
        acy, bcy = ay + ah / 2, by + bh / 2
        right_edge = max(ax + aw, bx + bw)
        left_edge = min(ax, bx)
        room_right = (cx + cw) - right_edge
        room_left = left_edge - cx
        if room_right >= 4.0 or room_right >= room_left:
            lane_x = cx + cw - min(2.5, room_right / 2)
            return [(ax + aw, acy), (lane_x, acy), (lane_x, bcy), (bx + bw, bcy)]
        lane_x = cx + min(2.5, max(room_left, 0) / 2)
        return [(ax, acy), (lane_x, acy), (lane_x, bcy), (bx, bcy)]

    def _anchors(self, a, b):
        ax, ay, aw, ah = a
        bx, by, bw, bh = b
        acx, acy = ax + aw / 2, ay + ah / 2
        bcx, bcy = bx + bw / 2, by + bh / 2
        dx, dy = bcx - acx, bcy - acy
        if abs(dx) >= abs(dy):
            p1 = (ax + aw if dx > 0 else ax, acy)
            p2 = (bx if dx > 0 else bx + bw, bcy)
        else:
            p1 = (acx, ay + ah if dy > 0 else ay)
            p2 = (bcx, by if dy > 0 else by + bh)
        return p1, p2

    def _edge_label(self, pos, text, color, direction):
        size = 5.2
        tw = text_width_mm(text, size, self.fonts)
        ux, uy = direction
        ox, oy = -uy * 1.8, ux * 1.8
        x = pos[0] + (ox if abs(ux) < 0.5 else 0)
        y = pos[1] + (oy if abs(ux) < 0.5 else -1.2)
        self.s.rect(x - tw / 2 - 0.5, y - size * 0.353, tw + 1.0, size * 0.353 * 1.45,
                    fill="#FFFFFF", stroke=None, opacity=0.92, layer="annotation")
        self.t(x, y, text, size=size, anchor="middle", color=color, layer="annotation")

    # -------------------------------------------------------------- chart
    def _chart_panel(self, p, content, pid):
        cspec = dict(p.get("chart") or {})
        cspec.setdefault("id", pid)
        # a figure-wide legend already names these series: do not draw it twice
        fig_labels = {str(i.get("label")) for i in
                      ((self.spec.get("legend") or {}).get("items") or [])}
        names = {str(s.get("name")) for s in (cspec.get("series") or []) if s.get("name")}
        if names and fig_labels and names.issubset(fig_labels):
            cspec.setdefault("legend", {})["show"] = False
        x, y, w, h = content
        res = chart.draw(self.s, [x, y, w, h], cspec, self.palette, self.fonts)
        self.info["charts"].append({"panel": pid, "result": res})
        if not res.get("ok"):
            self._placeholder(content, "chart unavailable: %s" % res.get("reason"))

    def _text_panel(self, p, content):
        x, y, w, h = content
        bullets = p.get("bullets") or []
        if not bullets and p.get("text"):
            bullets = [p.get("text")]
        size = float(p.get("size_pt") or 6.6)
        lh = line_height_mm(size, 1.28)
        blocks = [wrap_text("\u2022 " + str(b), w, size, self.fonts) for b in bullets]
        total = sum(len(b) for b in blocks) * lh
        cy = y + max(0.0, (h - total) / 2) + size * 0.353 * 0.8
        for lines in blocks:
            for line in lines:
                if cy + lh > y + h + 0.5:
                    self.s.note("text.overflow", "bullet list exceeded panel %s" % (p.get("id")))
                    return
                self.t(x, cy, line, size=size, anchor="start", layer="text")
                cy += lh

    # ------------------------------------------------------------- legend
    def _legend_height(self, items, width):
        size = float(self.style["base_pt"])
        row_w, rows = 0.0, 1
        for it in items:
            w = self._legend_item_width(it, size)
            if row_w + w > width and row_w > 0:
                rows += 1
                row_w = 0.0
            row_w += w + 3.0
        return rows * 4.6 + 1.4

    def _legend_item_width(self, item, size):
        label = str(item.get("label") or "")
        return text_width_mm(label, size, self.fonts) + 8.5

    def _legend(self, y, items):
        size = float(self.style["base_pt"])
        x0 = float(self.style["margin_mm"])
        width = self.s.w - 2 * x0
        x = x0
        row = 0
        base = y + 4.0
        for it in items:
            w = self._legend_item_width(it, size)
            if x + w > x0 + width and x > x0:
                row += 1
                x = x0
                base = y + 4.0 + row * 4.6
            glyph = (it.get("glyph") or "swatch").lower()
            color = colors.resolve_color(it.get("color") or "c1", self.palette)
            gx, gy = x, base - 1.3
            if glyph == "swatch":
                self.s.rect(gx, gy - 0.9, 3.0, 3.0, fill=color, stroke=None, layer="annotation")
            elif glyph == "activate":
                self.s.line(gx, base - 0.6, gx + 4.2, base - 0.6, stroke=color, sw=0.45,
                            layer="annotation")
                self.s.polygon([(gx + 5.0, base - 0.6), (gx + 3.9, base - 1.1),
                                (gx + 3.9, base - 0.1)], fill=color, stroke=None,
                               layer="annotation")
            elif glyph == "inhibit":
                self.s.line(gx, base - 0.6, gx + 4.4, base - 0.6, stroke=color, sw=0.45,
                            layer="annotation")
                self.s.line(gx + 4.4, base - 2.0, gx + 4.4, base + 0.8, stroke=color,
                            sw=0.6, layer="annotation")
            elif glyph == "dash":
                self.s.line(gx, base - 0.6, gx + 5.0, base - 0.6, stroke=color, sw=0.45,
                            dash="dash", layer="annotation")
            elif glyph in ("plus", "minus", "circle"):
                if glyph == "circle":
                    self.s.ellipse(gx + 1.5, base - 0.6, 1.3, 1.3, fill=color, stroke=None,
                                   layer="annotation")
                else:
                    self.s.line(gx, base - 0.6, gx + 3.0, base - 0.6, stroke=color, sw=0.7,
                                layer="annotation")
                    if glyph == "plus":
                        self.s.line(gx + 1.5, base - 2.1, gx + 1.5, base + 0.9,
                                    stroke=color, sw=0.7, layer="annotation")
            else:
                self.s.rect(gx, gy - 0.9, 3.0, 3.0, fill=color, stroke=None, layer="annotation")
            self.t(x + 6.2, base, str(it.get("label") or ""), size=size, anchor="start",
                   layer="annotation")
            x += w + 3.0

    # ----------------------------------------------------------- takeaway
    def _takeaway(self, y, text):
        st = self.style
        x0 = float(st["margin_mm"])
        w = self.s.w - 2 * x0
        self.s.rect(x0, y + 0.6, w, 8.2, fill="#EEF4FA", stroke="#9FB6C9", sw=0.3, rx=1.2,
                    layer="annotation")
        size = float(st["takeaway_pt"])
        tw = text_width_mm("Take-home: " + text, size, self.fonts, "bold")
        label = "Take-home: " if tw < w - 6 else ""
        self._draw_fitted([x0 + 2.2, y + 1.8, w - 4.4, 5.8], label + text, size,
                          weight="bold", anchor="middle", color="#123B5C", min_pt=5.6)
