"""Deterministic text metrics.

Every width used by the layout comes from one function, so the SVG and the
Matplotlib export break lines identically.  When Matplotlib is unavailable a
conservative per-character table takes over and the caller is told that the
measurement is approximate (`metrics.source`).
"""
from __future__ import annotations

import os
import functools
import logging

from .util import has_cjk, MM_PER_PT

_FONT_CACHE = {}
_CJK_CACHE = {}
_WIDTH_CACHE = {}

DEFAULT_FAMILIES = ["DejaVu Sans", "Arial", "Liberation Sans"]
CJK_FAMILIES = ["Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC",
                "Microsoft YaHei", "SimHei", "PingFang SC", "WenQuanYi Zen Hei",
                "AR PL UMing CN"]

# Fallback advance widths, in em, for a humanist sans face.
_NARROW = set("iljtfrI.,:;'!|()[]{} ")
_WIDE = set("mwMW@%")
_UPPER = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


def _mpl():
    try:
        logging.getLogger('matplotlib.font_manager').setLevel(logging.ERROR)
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib import font_manager
        from matplotlib.textpath import TextPath
        return font_manager, TextPath
    except Exception:
        return None


def _fallback_width_em(text):
    total = 0.0
    for ch in str(text):
        if has_cjk(ch):
            total += 1.0
        elif ch in _NARROW:
            total += 0.30
        elif ch in _WIDE:
            total += 0.86
        elif ch in _UPPER:
            total += 0.66
        elif ch.isdigit():
            total += 0.56
        else:
            total += 0.54
    return total


def resolve_family(families=None, weight="normal"):
    """Pick the first installed family; record the resolved file for provenance."""
    families = list(families or DEFAULT_FAMILIES)
    key = (tuple(families), weight)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    info = {"requested": families, "family": families[0], "path": None,
            "source": "fallback-table"}
    mods = _mpl()
    if mods:
        font_manager, _ = mods
        try:
            from matplotlib.font_manager import FontProperties
            for fam in families:
                path = font_manager.findfont(FontProperties(family=fam, weight=weight),
                                             fallback_to_default=False)
                if path and os.path.exists(path):
                    info.update({"family": fam, "path": path, "source": "matplotlib"})
                    break
            else:
                path = font_manager.findfont(FontProperties(family=families, weight=weight))
                info.update({"family": os.path.basename(path), "path": path,
                             "source": "matplotlib-fallback"})
        except Exception:
            pass
    _FONT_CACHE[key] = info
    return info


def font_covers(path, sample="\u4e2d"):
    if not path or not os.path.exists(path):
        return False
    key = (path, sample)
    if key in _CJK_CACHE:
        return _CJK_CACHE[key]
    ok = False
    try:
        from fontTools.ttLib import TTFont
        with TTFont(path, fontNumber=0, lazy=True) as font:
            cmap = font.getBestCmap() or {}
            ok = all(ord(ch) in cmap for ch in sample)
    except Exception:
        ok = False
    _CJK_CACHE[key] = ok
    return ok


def find_cjk_family(preferred=None):
    """Return (family, path) of an installed font that renders CJK text."""
    families = list(preferred or []) + CJK_FAMILIES
    mods = _mpl()
    if not mods:
        return None, None
    font_manager, _ = mods
    try:
        def _bad(path, name=""):
            s = (str(path) + " " + str(name)).lower().replace(" ", "")
            return "lastresort" in s

        for fam in families:
            try:
                path = font_manager.findfont(family=fam, fallback_to_default=False)
            except Exception:
                continue
            if path and os.path.exists(path) and not _bad(path, fam) and font_covers(path):
                return fam, path
        for entry in font_manager.fontManager.ttflist:
            if _bad(entry.fname, entry.name):
                continue
            if font_covers(entry.fname):
                return entry.name, entry.fname
    except Exception:
        pass
    return None, None


def cjk_font(preferred=None):
    """Cached (family, path) for CJK text, or (None, None)."""
    key = tuple(preferred or [])
    if key in _CJK_CACHE:
        return _CJK_CACHE[key]
    fam, path = find_cjk_family(list(preferred or []))
    _CJK_CACHE[key] = (fam, path)
    return fam, path


def text_width_mm(text, size_pt, families=None, weight="normal"):
    text = "" if text is None else str(text)
    if not text:
        return 0.0
    fam = resolve_family(families, weight)
    path = fam["path"]
    if has_cjk(text):
        _fam, cjk_path = cjk_font()
        if cjk_path:
            path = cjk_path
            fam = {"family": _fam, "path": cjk_path, "requested": families,
                   "source": "cjk"}
    key = (path, fam["family"], weight, round(float(size_pt), 3), text)
    if key in _WIDTH_CACHE:
        return _WIDTH_CACHE[key]
    width_pt = None
    mods = _mpl()
    if mods and fam.get("path"):
        _, TextPath = mods
        try:
            from matplotlib.font_manager import FontProperties
            prop = FontProperties(fname=fam["path"], weight=weight)
            tp = TextPath((0, 0), text, size=float(size_pt), prop=prop)
            width_pt = float(tp.get_extents().width)
        except Exception:
            width_pt = None
    if width_pt is None:
        width_pt = _fallback_width_em(text) * float(size_pt)
    width_mm = width_pt * MM_PER_PT
    _WIDTH_CACHE[key] = width_mm
    return width_mm


def line_height_mm(size_pt, leading=1.22):
    return size_pt * MM_PER_PT * leading


def wrap_text(text, width_mm, size_pt, families=None, weight="normal", max_lines=None):
    """Greedy wrap on spaces; CJK breaks between characters."""
    text = str(text or "").strip()
    if not text:
        return []
    tokens = []
    buf = ""
    for ch in text:
        if has_cjk(ch):
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(ch)
        elif ch == " ":
            if buf:
                tokens.append(buf)
            tokens.append(" ")
            buf = ""
        else:
            buf += ch
    if buf:
        tokens.append(buf)

    lines, cur = [], ""
    for tok in tokens:
        cand = cur + tok
        if cur and text_width_mm(cand.strip(), size_pt, families, weight) > width_mm:
            lines.append(cur.strip())
            cur = "" if tok == " " else tok
        else:
            cur = cand
        if max_lines and len(lines) >= max_lines:
            break
    if cur.strip():
        lines.append(cur.strip())
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
    return lines


def fit_text(text, box_w_mm, box_h_mm, size_pt, min_pt=5.5, families=None,
             weight="normal", leading=1.22, max_lines=None):
    """Shrink until the wrapped text fits, then truncate with an ellipsis.

    Returns dict(lines, size_pt, overflow, truncated, width_mm, height_mm).
    """
    text = str(text or "").strip()
    if not text:
        return {"lines": [], "size_pt": size_pt, "overflow": False,
                "truncated": False, "width_mm": 0.0, "height_mm": 0.0}
    size = float(size_pt)
    while size >= min_pt:
        lines = wrap_text(text, box_w_mm, size, families, weight, max_lines)
        if lines:
            widest = max(text_width_mm(ln, size, families, weight) for ln in lines)
            needed = len(lines) * line_height_mm(size, leading)
            if widest <= box_w_mm + 1e-6 and needed <= box_h_mm + 1e-6:
                return {"lines": lines, "size_pt": size, "overflow": False,
                        "truncated": False, "width_mm": widest, "height_mm": needed}
        size -= 0.25
    # Last resort: minimum size, clip the tail.
    size = float(min_pt)
    lines = wrap_text(text, box_w_mm, size, families, weight, max_lines)
    height = line_height_mm(size, leading)
    capacity = max(1, int(box_h_mm // height + 1e-6))
    if len(lines) > capacity:
        lines = lines[:capacity]
    if lines:
        last = lines[-1]
        while last and text_width_mm(last + "\u2026", size, families, weight) > box_w_mm:
            last = last[:-1]
        if last != lines[-1]:
            lines[-1] = (last.rstrip() + "\u2026") if last else "\u2026"
    widest = max([text_width_mm(ln, size, families, weight) for ln in lines] or [0.0])
    return {"lines": lines, "size_pt": size, "overflow": True,
            "truncated": True, "width_mm": widest,
            "height_mm": len(lines) * height}


def available_families(limit=40):
    mods = _mpl()
    if not mods:
        return []
    font_manager, _ = mods
    try:
        names = sorted({e.name for e in font_manager.fontManager.ttflist})
        return names[:limit]
    except Exception:
        return []
