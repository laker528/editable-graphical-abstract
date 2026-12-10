# Figure spec — field reference (v1.0)

The spec is the only state of the figure. `build` normalises it (defaults, ids,
chart data binding), renders it, and writes `<stem>_spec.json` next to the output so
the exact input stays with the artefacts.

Coordinates are millimetres at the page level. Node `pos` and panel `box` are
**fractions** of their container, which keeps a spec valid when the canvas changes.

---

## Top level

| Field | Type | Default | Notes |
|---|---|---|---|
| `spec_version` | string | `"1.0"` | |
| `case_id` | string | from the case | copied into `result.json` |
| `figure` | object | — | see below |
| `style` | object | see `layout-and-style.md` | typography and palette knobs |
| `palette` | string | `okabe_ito` | `okabe_ito` or `tol_bright` |
| `layout` | object | `{"template": "auto"}` | panel placement |
| `panels` | array | `[]` | 1–6 panels, ids `a`, `b`, … |
| `legend` | object | `{"items": []}` | figure-level legend strip |
| `annotations` | array | `[]` | conditions, scale bar, notes (figure or panel level) |
| `evidence` | object | `{"values": [], "entities": []}` | provenance table |
| `provenance` | object | `{}` | `materials[]`, `source_line` |
| `uncertainty` | array of strings | `[]` | copied into `result.json.uncertainty` |
| `notes` | string | `""` | free text for the author, never rendered |

## `figure`

| Field | Type | Default | Notes |
|---|---|---|---|
| `kind` | `graphical_abstract` \| `chart` \| `diagram` | `graphical_abstract` | selects which content checks apply |
| `stem` | string | `graphical_abstract` | output file stem |
| `canvas` | object | `{"preset": "double_column"}` | `preset` **or** `width_mm`+`height_mm` |
| `width_mm`, `height_mm` | number | from preset | used when `canvas` has no preset |
| `dpi` | int | `300` | PNG resolution; 600 for line art |
| `formats` | array | `["svg","png","pdf"]` | SVG is always written |
| `title` | string | `""` | the claim, not the topic; wraps to ≤ 3 lines |
| `subtitle` | string | `""` | model, n, condition |
| `takeaway` | string | `""` | bottom banner, one sentence |
| `caption` | string | `""` | figure caption; also used as the footer line |

Canvas presets: `single_column` 90×90, `double_column` 180×120, `square` 180×180,
`wide` 240×120, `poster` 300×200, `nature_single` 89×70, `nature_double` 183×120,
`science_double` 183×110, `cell_double` 174×120, `a4_landscape` 277×190.

## `layout`

| Field | Values | Notes |
|---|---|---|
| `template` | `auto` \| `row` \| `grid` \| `main_left` \| `top_bottom` \| `custom` | `auto` = 2×2 for four panels, row for ≤ 3 |
| `cols` | int | columns for `grid` |
| `gap_mm` | number | default 3 |
| `margin_mm` | number | default 4 |

`custom` (or any panel with `box`) places panels by fraction: `"box": [x, y, w, h]`
with all values in `[0,1]` relative to the body area.

## `panels[]`

| Field | Type | Notes |
|---|---|---|
| `id` | string | `a`…`f`; also the panel letter |
| `title` | string | short panel heading, one line |
| `role` | `problem` \| `method` \| `result` \| `conclusion` \| `context` | tints the panel and feeds the content check |
| `type` | `diagram` \| `chart` \| `text` | |
| `letter` | bool | default `true`; `false` hides the letter |
| `background`, `border` | colour | override the role tint |
| `box` | `[x,y,w,h]` | fractions, optional |
| `nodes`, `edges` | arrays | for `diagram` |
| `chart` | object | for `chart` |
| `bullets` | array of strings | for `text` |
| `annotations` | array | panel-level annotations |
| `captions` | array | small notes at the bottom of the panel |

## `nodes[]`

| Field | Type | Notes |
|---|---|---|
| `id` | string | unique inside the panel; edges use it |
| `label` | string | printed name, exactly as in the source |
| `sublabel` | string | dose/time/genotype/fold change |
| `shape` | `roundrect` \| `ellipse` \| `hexagon` \| `diamond` \| `cell` \| `membrane` \| `protein` \| `device` \| `band` \| `text` | `protein`/`device`/`band` render as `roundrect` |
| `pos` | `[fx, fy]` | centre, fractions of the panel content box |
| `size` | `[w_mm, h_mm]` | only with `pos` |
| `fill` | `c1`…`c8`, `#RRGGBB`, palette name | `c1` = first palette colour |
| `stroke` | colour | default `#333333` |
| `dash` | `solid` \| `dash` \| `dot` | |
| `size_pt` | number | label size, default 6.6 |
| `source` | object | `{"ref": "paper.pdf p1", "quote": "…"}` |

Without `pos`, placement is automatic: horizontal chain when each column can host
its label, vertical chain when the panel is narrow, 2×2 serpentine grid when there
are four or more nodes in a small panel. Direction follows the edges' topological
depth.

## `edges[]`

| Field | Type | Notes |
|---|---|---|
| `from`, `to` | node id | a label is accepted and resolved to the id |
| `kind` | `activate` \| `inhibit` \| `transform` \| `translocate` \| `bind` \| `flow` | selects the arrowhead/line style |
| `label` | string | short relation label, drawn at the midpoint |
| `route` | `auto` \| `straight` \| `curve` | `curve` bows the line |
| `color`, `sw` | colour, mm | override |
| `source` | object | |

## `chart`

| Field | Type | Notes |
|---|---|---|
| `type` | `bar` \| `grouped_bar` \| `line` \| `scatter` \| `heatmap` | |
| `data.file` | string | path relative to the input directory |
| `data.sheet` | string | XLSX sheet name |
| `data.x` | string | category or x column |
| `data.y` | array | one numeric column per series |
| `data.y_err` | array or object | aligned with `y`, or `{series_col: err_col}` |
| `data.orient` | `wide` \| `long` | long needs `series` + `value` |
| `categories` | array | inline categories (when not using `data`) |
| `series` | array | `{"name", "values", "err", "color", "source"}` |
| `matrix`, `rows` | array | heatmap values and row names |
| `ramp` | `blue` \| `cividis` \| `magma` \| `greys` \| `rdbu` | heatmap scale |
| `unit` | string | appended to value labels and the colour bar |
| `axes` | object | `xlabel`, `ylabel`, `ylim`, `log`, `grid` |
| `labels.values` | bool | print value labels (each one becomes a provenance record) |
| `legend.show` | bool | suppressed automatically when the figure legend already names the series |

Column headers of the form `IL-6 (pg/mL)` yield series name `IL-6`, unit `pg/mL`
and axis label `IL-6 (pg/mL)`. `SEM`/`SD`/`CI` columns are used as error bars only
when named in `y_err`; they are never computed.

## `legend.items[]`

`{"label": str, "glyph": "swatch"|"activate"|"inhibit"|"dash"|"plus"|"minus"|"circle", "color": "c1"}`

## `annotations[]`

| `type` | Fields | Where |
|---|---|---|
| `condition` | `text`, `footer` (default true) | footer line, or a pill in the panel when `footer: false` |
| `scalebar` | `text`, `length_mm`, `panel` | drawn inside the panel |
| `note` | `text`, `panel` | small note at the panel bottom |

## `evidence`

```json
{"values": [{"label": "42.3 pg/mL", "value": 42.3, "unit": "pg/mL",
             "source": {"file": "paper.pdf", "page": 3, "quote": "…", "row": 4, "column": "C"}}],
 "entities": [{"name": "NLRP3", "type": "protein", "source": {"ref": "paper.pdf p3"}}]}
```

Every numeric label printed from `series`/`matrix` is registered automatically with
cell-level provenance. Numbers typed into `label`/`sublabel`/`bullets` must be
declared here, otherwise `provenance.values_declared` reports them.

## `provenance`

```json
{"materials": [{"file": "paper.pdf", "sha256": "…", "pages": 6}],
 "source_line": "Sources: paper.pdf p1-p3; data/fig3b.csv"}
```

`source_line` is printed as the last footer line — use it to state where the figure
came from, in one line.
