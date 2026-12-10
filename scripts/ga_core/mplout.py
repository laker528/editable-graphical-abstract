"""Matplotlib export backend (PNG preview + print PDF).

The same Scene is replayed here, so every coordinate equals the SVG.  Text stays
text: PDF uses Type-42 (TrueType) embedding, which keeps labels editable in
Illustrator and keeps `pdftotext` able to read them.
"""
from __future__ import annotations

import os

MM_PER_PT = 25.4 / 72.0


def _mpl_modules():
    import matplotlib
    matplotlib.use("Agg")
    matplotlib.rcParams["pdf.fonttype"] = 42
    matplotlib.rcParams["ps.fonttype"] = 42
    matplotlib.rcParams["svg.fonttype"] = "none"
    matplotlib.rcParams["savefig.facecolor"] = "white"
    import matplotlib.pyplot as plt
    from matplotlib.patches import Ellipse, FancyBboxPatch, Polygon, Rectangle
    from matplotlib.path import Path
    from matplotlib.patches import PathPatch
    return matplotlib, plt, (Ellipse, FancyBboxPatch, Polygon, Rectangle, Path, PathPatch)


def _lw(sw_mm):
    return max(0.05, float(sw_mm) / MM_PER_PT)


def _dashes(dash):
    table = {
        "dash": (2.2, 1.2),
        "dot": (0.5, 1.0),
        "dashdot": (2.2, 1.0, 0.5, 1.0),
    }
    seq = table.get(dash)
    if not seq:
        return None
    return tuple(v / MM_PER_PT for v in seq)


def render(scene, png_path=None, pdf_path=None, dpi=300, families=None,
           metadata=None):
    matplotlib, plt, patches = _mpl_modules()
    Ellipse, FancyBboxPatch, Polygon, Rectangle, Path, PathPatch = patches
    families = families or ["DejaVu Sans", "Arial", "sans-serif"]

    fig = plt.figure(figsize=(scene.w / 25.4, scene.h / 25.4), dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, scene.w)
    ax.set_ylim(scene.h, 0)
    ax.set_aspect("equal", adjustable="box")
    ax.set_axis_off()
    fig.patch.set_facecolor("white")

    for item in scene.items:
        op = item["op"]
        alpha = item.get("opacity", 1.0)
        if op == "rect":
            rx = item.get("rx") or 0
            if rx > 0:
                r = min(rx, item["w"] / 2.0, item["h"] / 2.0)
                patch = FancyBboxPatch(
                    (item["x"] + r, item["y"] + r),
                    max(item["w"] - 2 * r, 1e-6), max(item["h"] - 2 * r, 1e-6),
                    boxstyle="round,pad=%f,rounding_size=%f" % (r, r),
                    linewidth=_lw(item.get("sw", 0.25)) if item.get("stroke") else 0,
                    edgecolor=item.get("stroke") or "none",
                    facecolor=item.get("fill") or "none", alpha=alpha)
            else:
                patch = Rectangle(
                    (item["x"], item["y"]), item["w"], item["h"],
                    linewidth=_lw(item.get("sw", 0.25)) if item.get("stroke") else 0,
                    edgecolor=item.get("stroke") or "none",
                    facecolor=item.get("fill") or "none", alpha=alpha)
            if item.get("dash"):
                patch.set_linestyle((0, _dashes(item["dash"])))
            ax.add_patch(patch)
        elif op == "ellipse":
            patch = Ellipse((item["cx"], item["cy"]), 2 * item["rx"], 2 * item["ry"],
                            linewidth=_lw(item.get("sw", 0.25)) if item.get("stroke") else 0,
                            edgecolor=item.get("stroke") or "none",
                            facecolor=item.get("fill") or "none", alpha=alpha)
            if item.get("dash"):
                patch.set_linestyle((0, _dashes(item["dash"])))
            ax.add_patch(patch)
        elif op == "polygon":
            patch = Polygon(item["points"], closed=True,
                            linewidth=_lw(item.get("sw", 0.25)) if item.get("stroke") else 0,
                            edgecolor=item.get("stroke") or "none",
                            facecolor=item.get("fill") or "none", alpha=alpha,
                            joinstyle="miter")
            ax.add_patch(patch)
        elif op == "line":
            xs = [item["x1"], item["x2"]]
            ys = [item["y1"], item["y2"]]
            ln, = ax.plot(xs, ys, color=item.get("stroke") or "#333333",
                          linewidth=_lw(item.get("sw", 0.35)), alpha=alpha,
                          solid_capstyle=item.get("cap") or "butt", zorder=2)
            if item.get("dash"):
                ln.set_linestyle((0, _dashes(item["dash"])))
        elif op == "bezier":
            p0, c1, c2, p3 = item["p0"], item["c1"], item["c2"], item["p3"]
            path = Path([p0, c1, c2, p3],
                        [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4])
            patch = PathPatch(path, fill=False,
                              edgecolor=item.get("stroke") or "#333333",
                              linewidth=_lw(item.get("sw", 0.35)), alpha=alpha)
            if item.get("dash"):
                patch.set_linestyle((0, _dashes(item["dash"])))
            ax.add_patch(patch)
        elif op == "text":
            ha = {"start": "left", "middle": "center", "end": "right"}.get(
                item.get("anchor"), "left")
            ax.text(item["x"], item["y"], item["text"],
                    fontsize=item.get("size", 7.0),
                    color=item.get("color") or "#111111",
                    ha=ha, va="baseline", rotation=item.get("rotate", 0),
                    rotation_mode="anchor",
                    fontfamily=item.get("family") or families,
                    fontweight=item.get("weight") or "normal",
                    alpha=alpha, clip_on=False, zorder=5)

    info = {"size_px": [int(round(scene.w / 25.4 * dpi)),
                        int(round(scene.h / 25.4 * dpi))],
            "dpi": dpi}
    if png_path:
        fig.savefig(png_path, dpi=dpi, facecolor="white",
                    metadata={"Software": "ga-skill", "Title": (metadata or {}).get("title", "")})
        info["png"] = png_path
    if pdf_path:
        fig.savefig(pdf_path, format="pdf", facecolor="white")
        info["pdf"] = pdf_path
    plt.close(fig)
    return info
