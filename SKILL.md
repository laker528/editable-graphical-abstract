---
name: editable-graphical-abstract
description: Turn research materials (paper PDF, figure captions, CSV/XLSX result tables, protocol text) into a single-page graphical abstract with an editable, layered SVG source, a 300 dpi PNG preview, a print PDF, and an element-to-source ledger. Use when a task asks for a graphical abstract, mechanism scheme, workflow figure, or data figure that must stay editable, reproducible from the same spec, and traceable to the exact sentence or data cell it came from. Handles entity/relation extraction into a declarative spec, colour-blind-safe encoding, overflow and font checks, and honest partial results when material is missing.
---

# Editable graphical abstracts

A graphical abstract only survives review if three things hold: every drawn entity,
arrow and number can be traced to the material; the same input produces the same
figure; and the delivered file is still editable. This skill enforces all three by
splitting the work:

* **you** (the agent) read the material and write one JSON *figure spec* — entities,
  relations, numbers, and a source reference for each;
* **the skill's code** turns that spec into geometry. Layout, line breaks, colour
  encoding and export are deterministic, so nothing drifts between runs.

It does not choose statistics, compute p values, digitise raster curves, or invent
missing measurements. Numbers in the figure come from the spec, and the spec's
numbers must come from the material.

## 0. Locate the skill and check the runtime

```bash
SKILL_DIR=/skills/weekly-skill
for d in /skills/weekly-skill /app/submission "$PWD" "$HOME/skills/weekly-skill"; do
  [ -f "$d/scripts/ga.py" ] && SKILL_DIR="$d" && break
done
python "$SKILL_DIR/scripts/ga.py" doctor     # use python3 if python is not on PATH
```

`doctor` prints the Python version, whether Matplotlib/NumPy/Pandas are importable,
the resolved default font, whether a CJK-capable font exists, and whether
`pdftotext` is on PATH. Run it once. If Matplotlib is missing, `python -m pip
install matplotlib` once; if that fails, report the dependency instead of shipping a
figure the checks cannot measure.

## 1. The run: three commands plus one edit

```bash
# 1) inventory /input: files, PDF text by page, table profiles, captions, numbers
python "$SKILL_DIR/scripts/ga.py" digest --input /input --case /input/case.json \
       --out /app/work/digest.json --markdown /app/work/digest.md

# 2) draft a valid spec from what is machine-readable
python "$SKILL_DIR/scripts/ga.py" init-spec --digest /app/work/digest.json \
       --case /input/case.json --input /input --out /app/work/figure_spec.json

# 3) EDIT /app/work/figure_spec.json  (this is where quality is decided, see §3-§5)

# 4) render, export, verify, report
python "$SKILL_DIR/scripts/ga.py" build --spec /app/work/figure_spec.json \
       --digest /app/work/digest.json --case /input/case.json --out /app/output
```

`build` prints a JSON summary: `status`, `checks`, blocking check ids, and the SVG
hash. Read that, fix the spec, run `build` again. Three or four builds fit easily in
a 900 s budget; each one takes about a second.

If the case is a plain table and you only need a first pass, `auto` does 1-2-4 in one
call:

```bash
python "$SKILL_DIR/scripts/ga.py" auto --input /input --case /input/case.json \
       --work /app/work --out /app/output
```

`auto` marks the spec as auto-drafted and the result `status: partial`. Use it only
when the budget is nearly gone; a reviewed spec is what earns the score.

## 2. Read the digest before writing anything

`digest.md` is written for reading, not for quoting. It lists:

| Section | What it gives you | How to use it |
|---|---|---|
| Files | every input file with kind, size, pages/rows | confirm which file is the source of truth |
| Tables | per column: unit, n, missing count, min/max, examples | pick `x`, `y`, `y_err` by exact column name |
| Captions | `Fig. N` / `Table N` lines from the PDF, with page | the fastest route to the paper's own claim |
| Numeric statements | phrase + value + unit found in free text | candidate value labels; verify the sentence |
| Existing vector figures | every `<text>` label and the viewBox of an input SVG | rebuild those labels, in that order, and cite the file |
| Entity candidates | frequent capitalised tokens | only a candidate list: confirm each name in the text |

Rules that prevent the usual failures:

* Never take a number from the candidate list into the figure without locating the
  sentence that states it. Put that sentence in `evidence.values[].source.quote`.
* If the case hands you an existing figure (SVG or a PDF figure page) and asks for an
  edit, keep its labels and their order: the digest lists them, and the spec should
  reproduce them with `source.ref` pointing at that file. A redraw that keeps every
  label and its geometry is a defensible edit; a redraw that renames entities is not.
* Keep entity spelling exactly as printed (`NLRP3`, `Nlrp3-/-`, `IL-1β`); do not
  "correct" capitalisation or hyphenation.
* A caption is evidence about the paper's claim; a methods paragraph is evidence
  about conditions. Do not put a methods detail into the conclusion panel.

## 3. The spec in one screen

```json
{
  "case_id": "case-01",
  "figure": {
    "kind": "graphical_abstract",
    "stem": "graphical_abstract",
    "canvas": {"preset": "double_column"},
    "dpi": 300,
    "formats": ["svg", "png", "pdf"],
    "title": "LPS priming licenses NLRP3 assembly and IL-1β release",
    "subtitle": "BMDMs, n = 3 independent experiments",
    "takeaway": "Caspase-1 inhibition uncouples assembly from secretion.",
    "caption": "Graphical abstract. ..."
  },
  "layout": {"template": "grid", "cols": 2},
  "palette": "okabe_ito",
  "panels": [
    {"id": "a", "title": "Priming", "role": "problem", "type": "diagram",
     "nodes": [
       {"id": "lps", "label": "LPS", "sublabel": "100 ng/mL, 4 h", "shape": "ellipse",
        "fill": "c1", "source": {"ref": "paper.pdf p1", "quote": "primed with 100 ng/mL LPS for 4 h"}},
       {"id": "nlrp3", "label": "NLRP3", "sublabel": "3.4-fold up", "shape": "roundrect",
        "fill": "c2", "source": {"ref": "paper.pdf p1", "quote": "increased NLRP3 protein 3.4-fold"}}
     ],
     "edges": [{"from": "lps", "to": "nlrp3", "kind": "activate",
                "source": {"ref": "paper.pdf p1"}}]},
    {"id": "b", "title": "Trigger", "role": "method", "type": "diagram", "nodes": [], "edges": []},
    {"id": "c", "title": "IL-1β release", "role": "result", "type": "chart",
     "chart": {"type": "bar", "data": {"file": "data/fig3b.csv", "x": "Genotype",
               "y": ["IL-1beta (pg/mL)"], "y_err": ["IL-1beta SEM (pg/mL)"]},
               "axes": {"xlabel": "Genotype", "ylabel": "IL-1β (pg/mL)"},
               "labels": {"values": true}}},
    {"id": "d", "title": "Conclusion", "role": "conclusion", "type": "text",
     "bullets": ["NLRP3 assembly links priming to mature IL-1β release."]}
  ],
  "legend": {"items": [
    {"label": "Stimulus", "glyph": "swatch", "color": "c1"},
    {"label": "Assembly", "glyph": "swatch", "color": "c2"},
    {"label": "Activation", "glyph": "activate", "color": "#333333"}]},
  "evidence": {"values": [{"label": "3.4-fold", "value": 3.4, "unit": "fold",
                           "source": {"file": "paper.pdf", "page": 1,
                                      "quote": "increased NLRP3 protein 3.4-fold"}}],
               "entities": [{"name": "NLRP3", "type": "protein", "source": {"ref": "paper.pdf p1"}}]},
  "uncertainty": ["Fig. 1b gives 12.4 to 86.2 pg/mL as a range; the 42.3 mean is from the table."]
}
```

Full field reference: `reference/spec-schema.md`.

## 4. What to decide, in order

1. **Kind.** `graphical_abstract` (four-part story), `chart` (redraw one data
   figure), or `diagram` (mechanism/workflow only). `kind` changes which content
   checks apply; a chart redraw is not penalised for lacking a conclusion panel.
2. **Canvas.** `single_column` 90×90, `double_column` 180×120, `nature_single`
   89×70, `nature_double` 183×120, `science_double` 183×110, `cell_double` 174×120,
   or explicit `{"width_mm": w, "height_mm": h}`. Anything above 210 mm wide is
   flagged.
3. **Panels.** Four panels in reading order: problem → method → result →
   conclusion. `role` drives both the background tint and the content check. Use
   `template: auto` (2×2 for four panels) unless the story is a single chain.
4. **Nodes.** One node per entity, `label` = the printed name, `sublabel` = dose,
   time, genotype or fold change that the material states. `shape` is semantic:
   `ellipse` ligand/ion, `roundrect` protein/complex/step, `hexagon` assembly,
   `diamond` decision, `cell` cell with nucleus, `membrane` barrier.
5. **Edges.** `kind` is the relation, and the arrowhead encodes it: `activate`
   (filled triangle), `inhibit` (bar), `transform` (dashed), `translocate`
   (dotted), `bind` (no head), `flow` (workflow step). Direction must match the
   material; if the material is ambiguous, say so in `uncertainty` instead of
   guessing a direction.
6. **Numbers.** Only values stated in the material or present in a data table. A
   bar drawn from a table inherits cell-level provenance automatically; a number
   typed into a label must also appear in `evidence.values` with its sentence.
7. **Legend.** One entry per encoded colour and per arrow type used. The checks
   measure colour-vision and greyscale separation of these entries.
8. **Uncertainty.** Anything you could not confirm: an estimated value, a caption
   you could not read, an entity whose name differs between text and figure.

## 5. Panel and chart types

| Need | `type` | Required fields |
|---|---|---|
| Mechanism, pathway, entities and arrows | `diagram` | `nodes[]`, `edges[]` |
| Numbers from a table or stated values | `chart` | `chart.type` + either `chart.data` or inline `categories`/`series` |
| A short claim, definition or list | `text` | `bullets[]` |

Chart types: `bar`, `grouped_bar` (several `y` columns), `line`, `scatter`,
`heatmap` (`matrix` + `rows` + `categories` + optional `ramp`). Data can come from
`data.file` + column names (`x`, `y`, `y_err`, `orient: wide|long`) or inline from
the spec. Units are read from the column header, e.g. `IL-6 (pg/mL)`; keep the unit
in the header or in `axes.ylabel`, not both.

## 6. What `build` writes

| File | Content |
|---|---|
| `<stem>.svg` | editable source: one group per panel, subgroups per z-class, real `<text>`, `data-ga-source` per element |
| `<stem>_preview.png` | raster at `figure.dpi`, physical size = canvas |
| `<stem>.pdf` | single page, Type-42 embedded fonts, text extractable |
| `<stem>_spec.json` | the normalised spec that produced the figure |
| `mapping.csv` | one row per element: id, panel, kind, label, value, unit, source file/page/row/column/quote |
| `checks.json` | every check with `required`, `measured`, `pass` |
| `preflight.json` | the same checks plus file hashes and `all_pass` |
| `provenance.json` | elements, layout events, source files, text blocks |
| `caption.txt` | the caption, or a generated one (flagged in `limitations`) |
| `README_FIGURE.md` | human-readable panel/source/check summary |
| `result.json` | `case_id`, `status`, contract fields, hashes, uncertainty, changes |

`result.json.outputs` and `contract` map every field named in the case's
`output_contract` to a produced file. If a required field cannot be mapped it is
`null` and listed in `contract_unresolved` — never fabricated.

## 7. Status and checks

`status` is written by the code, never by hand:

* `ok` — every blocking check passed, no degraded layout, spec not auto-drafted.
* `partial` — files exist but something is degraded: a failed check, a missing
  source, a dropped edge, an auto draft.
* `failed` — no figure could be produced.

Read `checks.json` for the reason. Each item is `required` / `measured` / `pass`;
`null` means the measurement was impossible in this runtime (for example PDF font
inspection without PyMuPDF and without `pdftotext`), which is reported rather than
counted as a pass. The full list with thresholds is in `reference/checks.md`.

## 8. When a build complains

| Symptom in `checks.json` | Cause | Fix in the spec |
|---|---|---|
| `layout.text_overflow` | a label is longer than its box | shorten `label`, move detail to `sublabel`, or widen the panel |
| `layout.min_font_size` | a node shrank below 5 pt | fewer nodes per panel, or shorter labels |
| `provenance.element_sources` | a node/edge/bar has no `source` | add `source.ref` = `"file p3"` or a quote |
| `provenance.values_declared` | a printed number is not in `evidence.values` | add the value with its source sentence, or remove the label |
| `content.four_elements` | no panel with role problem/method/result | set `role` on the panels you already have |
| `content.entities_drawn` | an entity is declared but never appears | add its name to a node, or drop it from `evidence.entities` |
| `content.axis_units` | a numeric axis has no label or no unit | set `axes.ylabel` to `"Quantity (unit)"`, or `chart.unit` |
| `content.series_legended` | a multi-series chart is not legended | add the series names to `legend.items` or `chart.legend` |
| `color.cvd_distinct` | two legend colours collapse in deuteranopia | use `c1`/`c2` (Okabe-Ito) or a different glyph per category |
| `color.text_contrast` | text colour too close to the panel fill | use `#111111` text on light fills, `#FFFFFF` on dark |
| `export.pdf_fonts_embedded` | PDF written by another tool | rebuild with this skill; do not post-process the PDF |
| `layout.glyph_coverage` | CJK text but no CJK font | install a CJK font, or set `style.font_family` to one that exists |
| `reproducibility.svg_hash_stable` | the spec changed between builds | rebuild from one saved spec file |

## 9. Determinism and cost

* Same spec → same SVG bytes. The build re-runs the layout and compares hashes, so
  `reproducibility.svg_hash_stable` is a measurement, not a promise.
* Do not rewrite the whole spec after a small correction. Change the field, rebuild.
* One build is ~1 s and a few hundred KB. The 900 s / 64-request budget is spent on
  reading the material, not on rendering.
* Keep `/app/work/figure_spec.json`: it is the only state, and it is what makes the
  figure reproducible by someone else.

## 10. Limits, stated up front

* Raster-only source figures are not digitised. Values must be stated in text or in
  a table; otherwise the panel is left out and the gap is reported.
* Statistics are not recomputed. Error bars are drawn from the error column you
  point at; significance marks must be given explicitly.
* The skill draws what the spec says. If the spec reverses an arrow, the figure
  will be wrong even though every check passes — the content checks measure
  completeness and provenance, not scientific truth.
* Fonts available at run time decide how a font-family request resolves; the
  resolved family is recorded in `result.json.environment` and in the PDF font list.
