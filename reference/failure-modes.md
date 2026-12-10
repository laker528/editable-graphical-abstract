# Failure modes, observed behaviours, and limits

Every row below was produced by `tests/selftest.py` on this code base (see the
`--keep` output). "Observed" is what the current build does, not what it should do
in principle.

## Layout and text

| Input | Observed | Status | What to change |
|---|---|---|---|
| 5 nodes in a 42 mm-wide panel | horizontal chain rejected, vertical stack, labels wrap to 2 lines | ok | none |
| 4 steps in a 32 mm-tall panel | 2×2 serpentine grid instead of a 4-row stack (rows would be 5.8 mm) | ok | make the panel taller or split the workflow |
| label longer than the box at 5 pt | truncated with `…`, `text.overflow` event | partial | shorten the label or drop the sub-label |
| 55 × 45 mm canvas with 3 panels | fits, but two labels are truncated | partial | use a larger canvas |
| `pos` outside `[0,1]` | element drawn outside the canvas | partial | fix `pos`/`size` |
| CJK text, CJK font installed | rendered in the CJK face; width measured with that face | ok | — |
| CJK text, no CJK font | boxes in the raster; `layout.glyph_coverage` fails with an install hint | partial | install a CJK font or set `style.font_family` |

## Data

| Input | Observed | Status |
|---|---|---|
| `chart.data.file` missing | chart replaced by a dashed placeholder labelled "chart unavailable"; the spec error is repeated in `limitations` | partial |
| `chart.data.x` column not in the table | the table is read, the column is not found, series list is empty → same placeholder | partial |
| `y_err` column shorter than `y` | error bars drawn where values exist, missing ones skipped; no invented errors | ok |
| negative values in a bar chart | baseline at zero, bars extend downward, value labels placed below | ok |
| `axes.log: true` with a value ≤ 0 | linear axis drawn and `axis.log_fallback` recorded | partial |
| no table in the case | the result panel falls back to a text placeholder; the rest of the abstract still builds | partial |
| value label wider than its bar | label skipped, `label.skipped_value` event; the bar itself is still drawn | ok |

## Graph and provenance

| Input | Observed | Status |
|---|---|---|
| edge whose `to` is not a node id | edge dropped, `edge.missing_node` event, listed in `uncertainty` | partial |
| duplicate node id | second occurrence renamed `id-2`, note added to `spec._notes` | ok |
| node without `source` | drawn, but `provenance.element_sources` fails and names the element | partial |
| printed number not in `evidence.values` | `provenance.values_declared` fails and prints the value | partial |

## Export

| Situation | Observed |
|---|---|
| PyMuPDF absent, `pdftotext` absent | page count and `/FontFile` still measured from the raw PDF; `export.pdf_text_extractable` is `null` |
| Matplotlib absent | build stops before writing a PNG/PDF and reports the missing dependency; no silent raster fallback |
| font family not installed | first installed family in the list is used; the resolved name is recorded in `result.json.environment` and in the PDF font list |
| canvas > 210 mm wide | `export.canvas_limit` fails (journals reject it) |
| second run of the same spec | identical SVG SHA-256; `reproducibility.svg_hash_stable` passes |

## What the skill refuses to do

* digitise values from a raster figure, or infer a value from a bar height;
* compute p values, error bars or fold changes;
* invent an entity, a relation direction, a condition or a number to fill a panel;
* claim a check it could not measure;
* produce a "pretty" raster when an editable vector was requested.

## Known limitations of this version

* Automatic node placement optimises for chains and small trees; for more than six
  nodes with cross-links, set `pos` explicitly.
* A panel holds one content type (`diagram`, `chart` or `text`); a diagram next to a
  small inset chart needs two panels.
* Heat maps are drawn on a linear scale; log colour scaling is not implemented.
* The SVG keeps text as `<text>`; a viewer without the named font will substitute a
  local face, which changes letter widths. The PDF embeds the font, so use the PDF
  for print and the SVG for editing.
* Values are matched to evidence by numeric value; two different quantities with the
  same number (e.g. two "3" values) both validate against one evidence row. The
  `mapping.csv` quote is what disambiguates them for a reader.
