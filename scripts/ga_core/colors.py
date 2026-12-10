"""Colour utilities: categorical palettes, contrast, colour-vision simulation.

The palettes are the Okabe-Ito and Tol bright sets, both designed for readers with
colour-vision deficiency.  Checks in ga_core.checks use the functions here to
measure, not assume, that encodings stay distinguishable in deuteranopia and in
greyscale print.
"""
from __future__ import annotations

import math

# Okabe & Ito (2008), colour universal design.
OKABE_ITO = {
    "orange": "#E69F00",
    "sky": "#56B4E9",
    "green": "#009E73",
    "yellow": "#F0E442",
    "blue": "#0072B2",
    "vermillion": "#D55E00",
    "purple": "#CC79A7",
    "grey": "#999999",
    "black": "#000000",
}

# Paul Tol bright (2012), ordered for maximum separation of neighbours.
TOL_BRIGHT = {
    "blue": "#4477AA",
    "cyan": "#66CCEE",
    "green": "#228833",
    "yellow": "#CCBB44",
    "red": "#EE6677",
    "purple": "#AA3377",
    "grey": "#BBBBBB",
}

PALETTES = {
    "okabe_ito": OKABE_ITO,
    "tol_bright": TOL_BRIGHT,
}

# Ordered cycle used when the spec names colours as c1..c8.
CYCLE = {
    "okabe_ito": ["blue", "vermillion", "green", "orange", "purple", "sky", "yellow", "grey"],
    "tol_bright": ["blue", "red", "green", "yellow", "purple", "cyan", "grey"],
}

# Sequential ramps, low -> high.  Chosen to keep luminance monotonic so the
# heat map still reads in greyscale.
RAMPS = {
    "blue": ["#F7FBFF", "#C6DBEF", "#6BAED6", "#2171B5", "#08306B"],
    "cividis": ["#00204D", "#3C4F8A", "#666970", "#94866A", "#C9B36A", "#FFEA46"],
    "magma": ["#000004", "#3B0F70", "#8C2981", "#DE4968", "#FE9F6D", "#FCFDBF"],
    "greys": ["#FFFFFF", "#D9D9D9", "#969696", "#525252", "#000000"],
    "rdbu": ["#053061", "#4393C3", "#D1E5F0", "#F7F7F7", "#FDDBC7", "#D6604D", "#67001F"],
}

CVD_MATRICES = {
    # Machado, Oliveira & Fernandes (2009), severity 1.0, linear RGB.
    "deuteranopia": [[0.367322, 0.860646, -0.227968],
                     [0.280085, 0.672501, 0.047413],
                     [-0.011820, 0.042940, 0.968881]],
    "protanopia": [[0.152286, 1.052583, -0.204868],
                   [0.114503, 0.786281, 0.099216],
                   [-0.003882, -0.048116, 1.051998]],
}


def hex_to_rgb(color):
    c = str(color).strip()
    if c.startswith("#"):
        c = c[1:]
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        raise ValueError("not a hex colour: %r" % (color,))
    return tuple(int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#" + "".join("%02X" % int(round(max(0.0, min(1.0, v)) * 255)) for v in rgb)


def resolve_color(name, palette="okabe_ito", index=None):
    """Accept '#rrggbb', 'c1'..'c8', a palette key, or 'none'."""
    if name is None:
        return None
    s = str(name).strip()
    if s.lower() in ("none", "null", ""):
        return None
    if s.startswith("#"):
        return s.upper()
    if s.lower().startswith("c") and s[1:].isdigit():
        i = int(s[1:]) - 1
        keys = CYCLE.get(palette, CYCLE["okabe_ito"])
        return PALETTES.get(palette, OKABE_ITO)[keys[i % len(keys)]]
    table = PALETTES.get(palette, OKABE_ITO)
    if s in table:
        return table[s]
    if s.lower() in table:
        return table[s.lower()]
    return s  # let the renderer try a CSS name


def _srgb_to_linear(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(v):
    v = max(0.0, min(1.0, v))
    return v * 12.92 if v <= 0.0031308 else 1.055 * (v ** (1 / 2.4)) - 0.055


def relative_luminance(color):
    r, g, b = hex_to_rgb(color)
    r, g, b = _srgb_to_linear(r), _srgb_to_linear(g), _srgb_to_linear(b)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg, bg):
    l1, l2 = relative_luminance(fg), relative_luminance(bg)
    if l1 < l2:
        l1, l2 = l2, l1
    return (l1 + 0.05) / (l2 + 0.05)


def simulate_cvd(color, kind="deuteranopia"):
    m = CVD_MATRICES[kind]
    rgb = [_srgb_to_linear(v) for v in hex_to_rgb(color)]
    out = [sum(m[i][j] * rgb[j] for j in range(3)) for i in range(3)]
    return rgb_to_hex([_linear_to_srgb(v) for v in out])


def luminance_contrast(c1, c2):
    """Contrast ratio of two fills, independent of text size."""
    return contrast_ratio(c1, c2)


def _lab(color):
    r, g, b = hex_to_rgb(color)
    r, g, b = _srgb_to_linear(r), _srgb_to_linear(g), _srgb_to_linear(b)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 1.00000
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(c1, c2):
    l1, a1, b1 = _lab(c1)
    l2, a2, b2 = _lab(c2)
    return math.sqrt((l1 - l2) ** 2 + (a1 - a2) ** 2 + (b1 - b2) ** 2)


def ramp_color(ramp, t, palette_name=None):
    anchors = RAMPS.get(ramp)
    if anchors is None:
        anchors = RAMPS["blue"]
    if t is None:
        t = 0.0
    t = max(0.0, min(1.0, float(t)))
    if len(anchors) == 1:
        return anchors[0]
    pos = t * (len(anchors) - 1)
    i = min(int(pos), len(anchors) - 2)
    frac = pos - i
    a, b = hex_to_rgb(anchors[i]), hex_to_rgb(anchors[i + 1])
    return rgb_to_hex([a[k] + (b[k] - a[k]) * frac for k in range(3)])


def readable_text_color(bg, candidates=("#111111", "#FFFFFF")):
    return max(candidates, key=lambda c: contrast_ratio(c, bg))


def mix(c1, c2, t=0.5):
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return rgb_to_hex([a[i] + (b[i] - a[i]) * t for i in range(3)])
