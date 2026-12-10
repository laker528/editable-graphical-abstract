# Layout, typography and encoding rules

Everything here is executed by `ga_core.layout` and `ga_core.chart`. The numbers are
the ones the code uses, not aspirations.

## Page frame

| Element | Geometry | Type |
|---|---|---|
| Outer margin | 4 mm | — |
| Title | centred, baseline at margin + 3.9 mm | 11 pt bold, wraps to ≤ 3 lines, ≥ 8 pt |
| Subtitle | centred under the title | 7.2 pt, muted `#555555` |
| Header rule | 0.3 mm `#E3E8EC` under the header | — |
| Body | between header and footer blocks | panels live here |
| Take-home banner | 8.2 mm tall, `#EEF4FA`, `#9FB6C9` border | 7.4 pt bold, `#123B5C` |
| Legend strip | 4.6 mm per row, wraps at the margin | 7 pt |
| Footer notes | 5 pt `#555555`, one line per wrapped row | conditions, caption, sources |

Panel gap 3 mm; panel padding 2.6 mm; panel corner radius 1.5 mm; panel border 0.3 mm
`#C9D2DA`.

Role tints (light enough for `#111111` text at ≥ 7:1):

| role | fill |
|---|---|
| problem | `#E8EEF6` |
| method | `#EAF3EC` |
| result | `#FDF2E6` |
| conclusion | `#F3EAF4` |
| context | `#EDF1F4` |

## Panel templates

| template | Use | Geometry |
|---|---|---|
| `auto` | default | 2×2 for four panels, one row for ≤ 3 |
| `row` | linear story, ≤ 3 panels | equal widths |
| `grid` + `cols` | 4–6 panels | equal cells, row-major |
| `main_left` | one dominant mechanism + supporting panels | 56 % left column |
| `top_bottom` | wide overview + three details | 52 % top band |
| `custom` | irregular | `box` fractions per panel |

## Panel header

Letter `A` at 9.5 pt bold `#0072B2`, then the title at 7.2 pt bold `#111111` on the
same baseline. Content starts 5–6 mm below the panel top.

## Type scale

| Role | Size | Weight |
|---|---|---|
| Title | 11 pt | bold |
| Subtitle | 7.2 pt | regular, muted |
| Panel letter | 9.5 pt | bold, accent |
| Panel title | 7.2 pt | bold |
| Node label | 6.6 pt | regular (bold when a sublabel is present) |
| Node sublabel | 5.6 pt | regular, muted |
| Axis label | 6.4 pt | regular |
| Tick / category | 5.6 pt | regular |
| Value label | 5.4 pt | regular |
| Legend | 7 pt | regular |
| Footer | 5 pt | regular |

Minimum rendered size is 5 pt (`style.min_font_pt`). Text is measured with the
resolved font; if a string does not fit, the size steps down by 0.25 pt, then the
string is wrapped, then truncated with `…` and recorded as a layout event.

## Node geometry

| Situation | Rule |
|---|---|
| Horizontal chain | used when `panel_width / levels ≥ max(22 mm, longest word + 5 mm)` |
| Vertical chain | used when the panel is narrow; one node per row, 3 mm gaps, ≥ 9 mm per row |
| Dense fallback | 2 columns, serpentine order (row 1 left→right, row 2 right→left) |
| Node height | 60–72 % of the row, capped at 16–20 mm |
| Text inset | 1.6 mm for boxes, 16 % of width for ellipses |

Edges attach at the rectangle side facing the target and stop 2.2 mm short of the
border so the head sits outside the shape. Arrowheads: filled triangle 2.4 mm long,
inhibition bar 3.2 mm across, dashed for `transform`, dotted for `translocate`.

## Chart geometry

Plot box: left 13 mm when a y-axis label exists (8 mm otherwise), bottom 9 mm with
an x-axis label (7 mm without), right 3 mm (17 mm for the heat-map colour bar,
22 % when the in-panel legend is on), top 3 mm. Ticks use a 1/2/2.5/5 ×10ⁿ step
targeting five intervals. Bars fill 74 % of a category slot, split evenly between
series; error bars are drawn only when an error column is given.

## Colour

Two categorical palettes: `okabe_ito` (blue, vermillion, green, orange, purple, sky,
yellow, grey) and `tol_bright`. `c1`…`c8` index the palette, so switching palette
re-colours the whole figure without touching the spec.

Sequential ramps (`blue`, `cividis`, `magma`, `greys`, `rdbu`) are monotone in
luminance so a heat map still reads in greyscale.

Measured, not assumed:

* categorical separation under deuteranopia: ΔE(Lab) ≥ 10 between legend entries;
* greyscale: luminance spread ≥ 0.05 across legend entries, and every category also
  carries a text label or a distinct glyph, so hue is never the only cue;
* text contrast: ≥ 3:1 against the panel fill (regular text on light tints measures
  5–7:1; use `#FFFFFF` only on dark fills, which measure > 4.5:1).
