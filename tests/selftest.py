"""Self-test: build a set of deliberately awkward specs and assert invariants.

Run:  python tests/selftest.py [--keep]

Checks exercised: missing data file, empty diagram, CJK labels, tiny canvas,
long labels, negative bars, heat map, bad edge reference, single-panel chart.
No external fixtures are required; specs are written to a temporary directory.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GA = os.path.join(ROOT, "scripts", "ga.py")
PY = sys.executable


def base_spec(**kw):
    spec = {
        "spec_version": "1.0",
        "case_id": kw.get("case_id", "selftest"),
        "figure": {"stem": "t", "canvas": {"width_mm": kw.get("w", 120), "height_mm": kw.get("h", 90)},
                   "dpi": 200, "formats": ["svg", "png", "pdf"], "title": kw.get("title", "Self test")},
        "panels": kw.get("panels", []),
        "legend": {"items": kw.get("legend", [])},
    }
    return spec


def run(spec, workdir, name):
    spec_path = os.path.join(workdir, name + ".json")
    with open(spec_path, "w", encoding="utf-8") as fh:
        json.dump(spec, fh, ensure_ascii=False, indent=2)
    out = os.path.join(workdir, name + "_out")
    proc = subprocess.run([PY, GA, "build", "--spec", spec_path, "--out", out],
                          capture_output=True, text=True, encoding="utf-8")
    ok = proc.returncode in (0, 2)
    payload = None
    if ok:
        try:
            payload = json.loads(proc.stdout)
        except Exception:
            payload = None
    return {"name": name, "ok": ok, "rc": proc.returncode, "payload": payload,
            "stdout": proc.stdout, "stderr": proc.stderr, "out": out}


def cases():
    out = []

    two_nodes = [
        {"id": "x", "label": "LPS", "shape": "ellipse", "fill": "c1", "source": {"ref": "a.pdf p1"}},
        {"id": "y", "label": "NF-kB", "shape": "roundrect", "fill": "c2", "source": {"ref": "a.pdf p1"}},
    ]
    edges = [{"from": "x", "to": "y", "kind": "activate", "source": {"ref": "a.pdf p1"}}]

    out.append(("cjk", base_spec(
        title="中文机制图：LPS 诱导 NLRP3 炎症小体活化",
        panels=[{"id": "a", "title": "问题", "role": "problem", "type": "diagram",
                 "nodes": [{"id": "x", "label": "脂多糖 LPS", "sublabel": "100 ng/mL",
                            "shape": "ellipse", "fill": "c1"},
                           {"id": "y", "label": "NLRP3 炎症小体", "shape": "roundrect", "fill": "c2"}],
                 "edges": [{"from": "x", "to": "y", "kind": "activate"}]},
                {"id": "b", "title": "结果", "role": "result", "type": "chart",
                 "chart": {"type": "bar", "categories": ["野生型", "敲除"],
                           "series": [{"name": "IL-1β", "values": [42.3, 11.8]}],
                           "axes": {"ylabel": "IL-1β (pg/mL)"}, "labels": {"values": True}}},
                {"id": "c", "title": "结论", "role": "conclusion", "type": "text",
                 "bullets": ["炎症小体活化促进 IL-1β 释放。"]}])))

    out.append(("missing_data", base_spec(
        panels=[{"id": "a", "title": "Result", "role": "result", "type": "chart",
                 "chart": {"type": "bar", "data": {"file": "nope.csv", "x": "g", "y": ["v"]}}},
                {"id": "b", "title": "Method", "role": "method", "type": "text",
                 "bullets": ["text"]},
                {"id": "c", "title": "Conclusion", "role": "conclusion", "type": "text",
                 "bullets": ["text"]}])))

    out.append(("empty_panel", base_spec(
        panels=[{"id": "a", "title": "Empty", "role": "problem", "type": "diagram", "nodes": []},
                {"id": "b", "title": "Chart", "role": "result", "type": "chart",
                 "chart": {"type": "bar", "categories": ["A"], "series": [{"name": "s", "values": [1]}]}}])))

    out.append(("tiny", base_spec(w=55, h=45, panels=[
        {"id": "a", "title": "A", "role": "problem", "type": "diagram", "nodes": two_nodes, "edges": edges},
        {"id": "b", "title": "B", "role": "result", "type": "text", "bullets": ["one"]},
        {"id": "c", "title": "C", "role": "conclusion", "type": "text", "bullets": ["two"]}])))

    out.append(("long_labels", base_spec(panels=[
        {"id": "a", "title": "A very long panel title that must be shortened without losing meaning",
         "role": "problem", "type": "diagram",
         "nodes": [{"id": "x", "label": "Nuclear factor kappa-light-chain-enhancer of activated B cells",
                    "sublabel": "a very long sub-label that will not fit", "shape": "roundrect"}],
         "edges": []},
        {"id": "b", "title": "B", "role": "result", "type": "text",
         "bullets": ["A sentence long enough to need wrapping inside a narrow panel."]},
        {"id": "c", "title": "C", "role": "conclusion", "type": "text", "bullets": ["ok"]}])))

    out.append(("negative", base_spec(panels=[
        {"id": "a", "title": "log2FC", "role": "result", "type": "chart",
         "chart": {"type": "bar", "categories": ["WT", "KO", "Rescue"],
                   "series": [{"name": "log2FC", "values": [1.8, -2.4, 0.3]}],
                   "axes": {"ylabel": "log2 fold change"}, "labels": {"values": True}}},
        {"id": "b", "title": "Method", "role": "method", "type": "text", "bullets": ["x"]},
        {"id": "c", "title": "Conclusion", "role": "conclusion", "type": "text", "bullets": ["y"]}])))

    out.append(("heatmap", base_spec(panels=[
        {"id": "a", "title": "Markers", "role": "result", "type": "chart",
         "chart": {"type": "heatmap", "rows": ["CD4", "CD8", "Mono"],
                   "categories": ["T1", "T2", "T3"],
                   "matrix": [[1.2, 3.4, 0.4], [0.2, 0.1, 2.8], [5.1, 0.9, 0.3]],
                   "ramp": "cividis", "unit": "z-score", "labels": {"values": False}}},
        {"id": "b", "title": "Method", "role": "method", "type": "text", "bullets": ["x"]},
        {"id": "c", "title": "Conclusion", "role": "conclusion", "type": "text", "bullets": ["y"]}])))

    out.append(("bad_edge", base_spec(panels=[
        {"id": "a", "title": "A", "role": "problem", "type": "diagram", "nodes": two_nodes,
         "edges": [{"from": "x", "to": "zzz", "kind": "activate"}]},
        {"id": "b", "title": "B", "role": "result", "type": "text", "bullets": ["x"]},
        {"id": "c", "title": "C", "role": "conclusion", "type": "text", "bullets": ["y"]}])))

    return out


def main():
    keep = "--keep" in sys.argv
    workdir = tempfile.mkdtemp(prefix="ga-selftest-")
    results = []
    for name, spec in cases():
        results.append(run(spec, workdir, name))

    failures = []
    for r in results:
        p = r["payload"] or {}
        line = "%-14s rc=%s status=%-8s checks=%s" % (
            r["name"], r["rc"], p.get("status"), (p.get("checks") or {}))
        print(line)
        if not r["ok"] or not p:
            failures.append((r["name"], "build failed", r["stderr"][-600:]))
            continue
        if not os.path.exists(p.get("svg") or ""):
            failures.append((r["name"], "no svg", ""))
        if "png" in (p.get("exports", {}).get("formats") or ["png"]) and not os.path.exists(p.get("png") or ""):
            failures.append((r["name"], "no png", ""))
        if p.get("identical_rebuild") is not True:
            failures.append((r["name"], "not reproducible", ""))
        if (p.get("checks") or {}).get("pass", 0) < 15:
            failures.append((r["name"], "too few checks passed", str(p.get("checks"))))

    print()
    if failures:
        print("FAILURES:")
        for f in failures:
            print(" -", f[0], "|", f[1], "|", f[2][:400])
    else:
        print("all %d cases built, deterministic and check-bearing" % len(results))
    if not keep:
        shutil.rmtree(workdir, ignore_errors=True)
    else:
        print("kept:", workdir)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
