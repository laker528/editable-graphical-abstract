# Checks — what is measured, with what threshold

`build` runs the checks below on the actual files it wrote and records
`required` / `measured` / `pass` for each. `pass: null` means the measurement was
not possible in this runtime (missing library or tool); it is reported as
unverified rather than counted as a pass.

`all_pass` is true only when no item is `false`. Blocking failures are listed in
`result.json.checks.blocking_failures` and in the `build` summary.

## Layout

| id | required | how it is measured | usual cause of failure |
|---|---|---|---|
| `layout.min_font_size` | ≥ `style.min_font_pt` (5.0 pt) | minimum `font-size` over every non-empty text primitive in the scene | too many nodes in a narrow panel; the fit loop bottomed out at 5 pt |
| `layout.text_overflow` | 0 | count of `text.overflow` events emitted by the fit routine (string truncated after shrinking and wrapping) | a label longer than its box |
| `layout.elements_on_canvas` | all inside | each node/bar box compared with the canvas rectangle | explicit `pos`/`size` outside `[0,1]` |
| `layout.text_on_canvas` | all inside | text anchor coordinates against the canvas | rotated labels near the edge, explicit `box` |
| `layout.glyph_coverage` | all CJK glyphs present | every CJK character in the rendered text is looked up in the resolved font's cmap with fontTools | no CJK font installed |

## Content

| id | required | how it is measured |
|---|---|---|
| `content.four_elements` | problem, method, result, conclusion (≥ 3) | panel `role` values plus panel-title keywords; only for `figure.kind = graphical_abstract` |
| `content.panels` | ≥ 3 panels (≥ 1 for `chart`/`diagram`) | panel registry |
| `content.no_empty_panel` | every panel has content | at least one non-background primitive attributed to the panel |
| `content.figure_title` | non-empty title | `figure.title` |
| `content.entities_drawn` | every declared entity appears | case-insensitive substring search of each `evidence.entities[].name` in the rendered text; `null` when no entities are declared |
| `content.axis_units` | numeric axes carry a label and a unit | every chart with numeric series must have `axes.ylabel`, and the label must contain a unit marker (`(…)`, `%`, `fold`) or `chart.unit` |
| `content.series_legended` | every series named | for charts with ≥ 2 series, each series name must appear in the figure legend or the in-panel legend |

## Provenance

| id | required | how it is measured |
|---|---|---|
| `provenance.element_sources` | 100 % of nodes, edges, bars | each element record's `source.ref` or `source.file` |
| `provenance.values_declared` | every printed number declared | value labels carry `data-ga-value`; each is matched (relative tolerance 1e-6) against `evidence.values[].value` |

## Colour

| id | required | how it is measured |
|---|---|---|
| `color.cvd_distinct` | ΔE ≥ 10 under deuteranopia | Machado 2009 matrix applied in linear RGB, then CIE76 ΔE between all fill-coded legend entries (swatch/circle); arrow and bar glyphs are excluded because shape, not hue, carries their meaning |
| `color.grayscale_distinct` | luminance spread ≥ 0.05 | WCAG relative luminance of the legend colours |
| `color.text_contrast` | ≥ 3.0 : 1 | WCAG contrast of every text colour against the panel fill |

`color.cvd_distinct` and `color.grayscale_distinct` are `null` (not applicable) when
the figure has fewer than two fill-coded legend entries.

## Export

| id | required | how it is measured |
|---|---|---|
| `export.svg_text_editable` | ≥ 5 `<text>` elements | count of `<text>` in the SVG |
| `export.svg_no_raster` | no `<image>` | substring scan |
| `export.svg_no_foreignobject` | no `foreignObject` | substring scan (it breaks in Illustrator) |
| `export.svg_ids_unique` | unique ids | duplicate scan over `id="…"` |
| `export.svg_panel_layers` | one group per panel | `<g id="panel-x" data-panel=…>` count equals panel count |
| `export.png_dpi` | `figure.dpi` ± 1 % | `pHYs` chunk of the PNG |
| `export.png_pixel_size` | `mm/25.4 × dpi` ± 1 px | IHDR width/height |
| `export.pdf_single_page` | 1 | PyMuPDF page count, or `/Type /Page` scan |
| `export.pdf_page_size` | canvas ± 0.6 mm | page rect / MediaBox |
| `export.pdf_fonts_embedded` | all fonts embedded | PyMuPDF font list, or `/FontFile` scan |
| `export.pdf_text_extractable` | > 20 characters | PyMuPDF text, or `pdftotext` |
| `export.canvas_limit` | ≤ 210 × 297 mm | canvas size |

## Reproducibility

| id | required | how it is measured |
|---|---|---|
| `reproducibility.svg_hash_stable` | identical SVG on rebuild | the build renders the same saved spec a second time in memory and compares SHA-256 of the two SVG byte streams |

## Reading a failure

```bash
python - <<'PY'
import json
c = json.load(open("/app/output/checks.json"))
for i in c["items"]:
    if i["pass"] is not True:
        print(i["id"], "|", i["required"], "|", i["measured"], "|", i["detail"])
PY
```

Fix the spec and rebuild; do not edit the JSON reports.
