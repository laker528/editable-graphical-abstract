# Evidence rules

The figure is a claim about the material. Every element in it must be answerable
with "where does this come from". This page fixes what counts as an answer.

## Three kinds of statement, three kinds of evidence

| In the figure | Evidence you must give | Example |
|---|---|---|
| Entity or relation (a node, an arrow) | `source.ref` with file and page, plus `quote` when the relation is not obvious | `{"ref": "paper.pdf p3", "quote": "ATP triggers caspase-1 dependent IL-1beta secretion"}` |
| Number printed from a table | automatic: the renderer records file, sheet, row, column letter and value | `mapping.csv` row for the bar |
| Number typed into a label | an entry in `evidence.values` with the sentence that states it | `{"label": "86.2 pg/mL", "value": 86.2, "source": {"page": 3, "quote": "from 12.4 to 86.2 pg/mL"}}` |

A figure element without any of these is exactly what
`provenance.element_sources` reports.

## Writing a quote that survives review

* Copy the clause that contains the claim, not a fragment: `"reduced it to 21.7
  pg/mL"` is checkable; `"reduced"` is not.
* Keep the original spelling of entities and units. If the paper writes `IL-1beta`
  in the text and `IL-1β` in the figure, use the figure's form on the figure and
  quote the text verbatim.
* One quote may support several elements (two nodes on the same pathway). One
  element must not cite two different pages unless you say which part comes from
  where.

## What belongs on the figure and what belongs in the caption

| On the figure | In the caption / footer |
|---|---|
| entities, their names and short state labels | full experimental conditions |
| direction of a relation | statistical test, definition of error bars |
| the central number(s), with unit | n, replicates, exclusion rules |
| genotype / dose / time as a sublabel | caveats and non-significant trends |

If a number is important but its condition is too long to print, print the number
and put the condition in `figure.caption` — do not silently drop the condition.

## Missing and ambiguous material

| Situation | What the skill does | What you must do |
|---|---|---|
| A value exists only as a bar height in a raster figure | nothing: no digitisation | omit that panel, or state the range in text and mark it `uncertainty` |
| Two sources disagree on a number | draws what the spec says | choose one, record the other in `uncertainty` with both sources |
| Entity name differs between text and figure | draws the label you give | put both spellings in `evidence.entities[].name` if the figure needs the alias |
| Relation direction is unclear | draws the arrow you specify | say so in `uncertainty`; never reverse an arrow to make a nicer story |
| A required number is missing from the material | leaves the label off and records a layout event | do not invent a placeholder value; report the gap in `result.json` |

## Provenance files

| File | Read it when |
|---|---|
| `mapping.csv` | you need one row per element: id, label, value, unit, file, page, row, column, quote |
| `provenance.json` | you need the full element records, layout events, source hashes and extracted text |
| `<stem>.svg` | you need to see the link in the file itself: each element carries `data-ga-source`, value labels also carry `data-ga-value` and `data-ga-evidence` |
| `result.json` | you need the machine-readable summary: `sources`, `evidence`, `uncertainty`, `changes`, `limitations`, hashes |

## Honesty rules the code enforces

1. `status` is derived from measurements; it cannot be set in the spec.
2. A check that cannot be measured is `null`, never `true`.
3. `contract_unresolved` lists required outputs that no artifact satisfies; they stay
   `null` in `result.json`.
4. `limitations` names every degradation: auto-drafted spec, generated caption,
   dropped edge, missing data file.
5. Numbers are matched against `evidence.values` by value, not by label, so
   relabelling a number does not make it traceable.
