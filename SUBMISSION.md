# Submission — editable graphical abstracts (skill)

Challenge: `graphical-abstract-7030fff2` · *Creating Editable Graphical Abstracts*

## What is submitted

A self-contained skill, `editable-graphical-abstract`, that compiles research
materials into one page of figure: an editable layered SVG, a 300 dpi PNG preview,
a print PDF, an element-to-source ledger, and a measured self-check report.

```
SKILL.md                     agent-facing procedure, failure table, limits
README.md                    usage, method, verified runs, maintenance
reference/spec-schema.md     every spec field
reference/layout-and-style.md geometry, type scale, colour rules
reference/checks.md          30 checks with thresholds and measurement method
reference/evidence-rules.md  what counts as evidence, what goes to the caption
reference/failure-modes.md   observed behaviour for awkward inputs
scripts/ga.py                CLI: doctor | digest | init-spec | validate | build | auto
scripts/ga_core/*.py         ingestion, spec, scene, SVG, Matplotlib, charts,
                             layout, checks, reporting
templates/*.json             four-panel abstract, mechanism, chart, workflow
tests/selftest.py            eight adversarial specs, run end to end
examples/demo/               one complete call, input → spec → output (labelled EXAMPLE)
```

The division of labour is deliberate: the agent reads the material and writes a
declarative spec (entities, relations, numbers, each with a source); the code owns
geometry, text fitting, colour encoding, export and verification. That is what makes
two runs of the same spec byte-identical and what keeps a wrong arrow from being
hidden by a nice layout.

## How the platform will use it

The evaluator installs the skill and runs the official harness on the three fixed
cases. Per case the skill is called as:

```bash
python "$SKILL_DIR/scripts/ga.py" digest  --input /input --case /input/case.json \
       --out /app/work/digest.json --markdown /app/work/digest.md
python "$SKILL_DIR/scripts/ga.py" init-spec --digest /app/work/digest.json \
       --case /input/case.json --input /input --out /app/work/figure_spec.json
# the agent edits /app/work/figure_spec.json
python "$SKILL_DIR/scripts/ga.py" build --spec /app/work/figure_spec.json \
       --digest /app/work/digest.json --case /input/case.json --out /app/output
```

`result.json` carries `case_id`, a status derived from measurements, every field
named in the case's `output_contract`, artifact hashes, sources, uncertainty,
change records and limitations.

## What was verified locally

Three synthetic archetypes were built to exercise the three input shapes the task
describes (paper PDF with captions, result table, protocol text):

| Archetype | Output | Status | Checks |
|---|---|---|---|
| mechanism from PDF text | 4-panel abstract, 180×130 mm | ok | 29 pass, 0 fail, 1 n/a |
| grouped bar from CSV with SEM | single data panel, 90×75 mm | ok | 27 pass, 0 fail, 3 n/a |
| four-step workflow from protocol text | 4-panel abstract, 180×120 mm | partial (auto-drafted spec) | 26 pass, 0 fail, 4 n/a |

Measured on those runs: SVG 9–19 KB with 15–41 real `<text>` nodes and one group per
panel; PNG 2125×1535 px at 300 dpi read back from the `pHYs` chunk (90×75 mm figure:
1062×885 px); PDF one page at exactly the canvas size with embedded Type-42 fonts and
236–678 extractable characters; a second build of the same spec produces an identical
SVG SHA-256. The "n/a" checks are the ones that do not apply to the figure at hand
(CJK coverage when there is no CJK text, colour-vision checks when there is no
categorical legend).

`tests/selftest.py` adds eight adversarial specs — CJK labels, missing data file,
empty panel, 55×45 mm canvas, over-long labels, negative bars, heat map, dangling
edge — and asserts that each one builds, stays deterministic, and reports at least
15 passing checks. Current result: all eight build; the six with degraded input carry
`status: partial` and name the degradation.

## What is not claimed

* The three official fixed cases were not available to this submission. No result
  here is a platform score, and none of the numbers above come from a platform run.
* The example in `examples/demo/` uses synthetic materials and says so in its title,
  subtitle, caption and `uncertainty`.
* The skill does not digitise raster figures, compute statistics, or judge whether a
  pathway is biologically true; those limits are stated in `SKILL.md` §10 and
  `reference/failure-modes.md`, and the checks are designed so that an unmeasurable
  property is reported as unverified rather than passed.

## Reproducing the local runs

```bash
python tests/selftest.py --keep
python scripts/ga.py build --spec examples/demo/figure_spec.json \
       --case examples/demo/case/case.json --out /tmp/demo_out
```

Python ≥ 3.8 with Matplotlib; PyMuPDF, openpyxl, fontTools and Pillow are used when
present and skipped with a recorded note when not.
