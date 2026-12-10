# EXAMPLE: a stimulus licenses an assembly that releases a cytokine

Canvas 180 x 120 mm at 300 dpi. Editable source: `demo_graphical_abstract.svg`; preview: `demo_graphical_abstract_preview.png`; print: `demo_graphical_abstract.pdf`.

## Panels
- **a**  — role: problem
- **b**  — role: method
- **c**  — role: result
- **d**  — role: conclusion

## How to edit

Open the SVG in Illustrator/Inkscape: each panel is a group `panel-<id>`, with subgroups per z-class (`shape`, `connector`, `text`). Every label is a `<text>` node; `data-ga-source` on each element points at the source file.

## Sources
- `figure_spec.json` sha256 `bf0370ed4dca1d59`
- `notes.md` sha256 `e1ebeb8b306489dc`

## Checks
Pass 29, fail 0, unverified 1.
- `layout.min_font_size` PASS — required >= 5.0 pt, measured 5.00 pt
- `layout.text_overflow` PASS — required 0 truncated labels, measured 0
- `layout.elements_on_canvas` PASS — required all inside canvas, measured ok
- `layout.text_on_canvas` PASS — required every label inside the canvas, measured 0 outside
- `layout.glyph_coverage` N/A  — required CJK font installed, measured no CJK text
- `content.four_elements` PASS — required problem, method, result, conclusion, measured conclusion,method,problem,result
- `content.panels` PASS — required >= 3 panels, measured 4
- `content.no_empty_panel` PASS — required every panel has content, measured none
- `content.figure_title` PASS — required non-empty title, measured EXAMPLE: a stimulus licenses an assembly that releases a cytokine
- `provenance.element_sources` PASS — required 100% of nodes/edges/bars, measured 7/7 (100%)
- `provenance.values_declared` PASS — required every printed value in evidence table, measured 2/2
- `content.entities_drawn` PASS — required every declared entity appears in the figure, measured 2/2
- `content.axis_units` PASS — required numeric axes carry a label and a unit, measured ok
- `content.series_legended` PASS — required every series is named in a legend, measured ok
- `color.cvd_distinct` PASS — required dE >= 10 under deuteranopia, measured 55.4
- `color.grayscale_distinct` PASS — required luminance spread >= 0.05, measured 0.10
- `color.text_contrast` PASS — required >= 3.0 : 1, measured 5.1 : 1
- `export.svg_text_editable` PASS — required >= 5 <text> elements, measured 37
- `export.svg_no_raster` PASS — required no embedded raster, measured none
- `export.svg_no_foreignobject` PASS — required no foreignObject, measured none
- `export.svg_ids_unique` PASS — required unique ids, measured 97 ids
- `export.svg_panel_layers` PASS — required one group per panel, measured 4
- `export.png_dpi` PASS — required 300 dpi, measured 300 dpi
- `export.png_pixel_size` PASS — required 2126x1417 px, measured 2125x1417 px
- `export.pdf_single_page` PASS — required 1 page, measured 1
- `export.pdf_page_size` PASS — required 180.0x120.0 mm, measured 180.0x120.0 mm
- `export.pdf_fonts_embedded` PASS — required all fonts embedded, measured yes
- `export.pdf_text_extractable` PASS — required > 20 characters, measured 726 characters
- `export.canvas_limit` PASS — required <= 210 x 297 mm, measured 180 x 120 mm
- `reproducibility.svg_hash_stable` PASS — required identical SVG on rebuild, measured identical

## Uncertainty
- EXAMPLE: every number here is synthetic.

