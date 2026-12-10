"""ga-skill: deterministic graphical-abstract compiler.

Commands
    doctor      environment and font probe
    digest      inventory /input (files, PDF text, tables, numeric statements)
    init-spec   draft a valid figure spec from the digest
    validate    check a spec without rendering
    build       render SVG + PNG + PDF, run checks, write result.json
    auto        digest -> init-spec -> build in one call
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from ga_core import case as case_mod          # noqa: E402
from ga_core import checks as checks_mod      # noqa: E402
from ga_core import layout, mplout, report, spec as spec_mod, svgout  # noqa: E402
from ga_core.metrics import resolve_family, find_cjk_family, available_families  # noqa: E402
from ga_core.scene import Scene               # noqa: E402
from ga_core.util import (read_json, write_json, sha256_text, sha256_file,  # noqa: E402
                          ensure_dir, now_iso)

VERSION = report.VERSION


def _echo(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def _read_spec(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def _base_dir_for(spec, spec_path):
    for key in ("_base_dir", "input_dir"):
        if spec.get(key) and os.path.isdir(spec[key]):
            return spec[key]
    return os.path.dirname(os.path.abspath(spec_path))


def compose(spec_norm):
    fig = spec_norm["figure"]
    scene = Scene(fig["width_mm"], fig["height_mm"])
    comp = layout.Composer(scene, spec_norm)
    info = comp.build()
    info.update({"width_mm": scene.w, "height_mm": scene.h,
                 "fonts": comp.fonts, "style": comp.style})
    return scene, info


def _render_all(spec_norm, out_dir, dpi=None, formats=None, digest=None,
                no_repro=False, raw_spec=None, base_dir=None):
    fig = spec_norm["figure"]
    stem = fig.get("stem") or "graphical_abstract"
    dpi = int(dpi or fig.get("dpi") or 300)
    formats = [f.lower() for f in (formats or fig.get("formats") or ["svg", "png", "pdf"])]
    ensure_dir(out_dir)

    scene, info = compose(spec_norm)
    svg_text = svgout.render(scene, title=fig.get("title") or "",
                             subtitle=fig.get("subtitle") or "",
                             families=info["fonts"])
    paths = {
        "svg": os.path.join(out_dir, stem + ".svg"),
        "png": os.path.join(out_dir, stem + "_preview.png"),
        "pdf": os.path.join(out_dir, stem + ".pdf"),
    }
    with open(paths["svg"], "w", encoding="utf-8", newline="\n") as fh:
        fh.write(svg_text)
    render_info = {}
    try:
        render_info = mplout.render(scene, png_path=paths["png"] if "png" in formats else None,
                                    pdf_path=paths["pdf"] if "pdf" in formats else None,
                                    dpi=dpi, families=info["fonts"],
                                    metadata={"title": fig.get("title") or ""})
    except Exception as exc:  # missing backend, font stack, or writer error
        scene.note("export.backend_failed", "%s: %s" % (type(exc).__name__, exc))
        render_info = {"skipped": True, "error": "%s: %s" % (type(exc).__name__, exc)}
        paths.pop("png", None)
        paths.pop("pdf", None)
    if "png" not in formats:
        paths.pop("png", None)
    if "pdf" not in formats:
        paths.pop("pdf", None)

    rebuild_svg = None
    rebuild_hash = None
    if not no_repro and raw_spec is not None:
        again = spec_mod.normalize(copy.deepcopy(raw_spec), base_dir=base_dir)
        scene2, info2 = compose(again)
        rebuild_svg = svgout.render(scene2, title=fig.get("title") or "",
                                    subtitle=fig.get("subtitle") or "",
                                    families=info2["fonts"])
        rebuild_hash = sha256_text(rebuild_svg)
    svg_hash = sha256_text(svg_text)

    chk = checks_mod.run_checks(scene, spec_norm, paths, svg_text, rebuild_svg=rebuild_svg)
    return scene, info, svg_text, paths, render_info, chk, svg_hash, rebuild_hash, dpi


def cmd_build(args):
    spec_path = os.path.abspath(args.spec)
    raw = _read_spec(spec_path)
    raw.setdefault("_spec_path", spec_path)
    base_dir = _base_dir_for(raw, spec_path)
    spec_norm = spec_mod.normalize(copy.deepcopy(raw), base_dir=base_dir)
    spec_norm["_spec_path"] = spec_path

    digest = None
    if args.digest and os.path.exists(args.digest):
        digest = read_json(args.digest)
    elif args.case and os.path.exists(args.case):
        digest = case_mod.ingest(args.case, base_dir)

    # unresolved contract fields need the digest even when only --case is known
    out_dir = os.path.abspath(args.out)
    ensure_dir(out_dir)

    scene, info, svg_text, paths, render_info, chk, svg_hash, rebuild_hash, dpi = \
        _render_all(spec_norm, out_dir, dpi=args.dpi, formats=args.formats,
                    digest=digest, no_repro=args.no_repro, raw_spec=raw,
                    base_dir=base_dir)

    fig = spec_norm["figure"]
    stem = fig.get("stem") or "graphical_abstract"
    mapping_rows = report.elements_for_mapping(scene)

    # spec + digest copies live with the artefacts
    spec_copy = os.path.join(out_dir, stem + "_spec.json")
    write_json(spec_copy, {k: v for k, v in spec_norm.items() if not k.startswith("_")})
    artifacts = {"editable": paths.get("svg"), "preview": paths.get("png"),
                 "print": paths.get("pdf"), "spec": spec_copy}

    mapping_path = os.path.join(out_dir, "mapping.csv")
    report.write_mapping_csv(mapping_path, mapping_rows)
    artifacts["mapping"] = mapping_path

    caption_path = os.path.join(out_dir, "caption.txt")
    caption, caption_auto = report.write_caption(caption_path, spec_norm)
    artifacts["caption"] = caption_path

    checks_path = os.path.join(out_dir, "checks.json")
    write_json(checks_path, {"counts": chk["counts"], "all_pass": chk["all_pass"],
                             "items": chk["items"], "generated_at": now_iso()})
    artifacts["checks"] = checks_path

    preflight_path = os.path.join(out_dir, "preflight.json")
    report.write_preflight(preflight_path, chk, artifacts)

    prov_path = os.path.join(out_dir, "provenance.json")
    write_json(prov_path, {"case_id": spec_norm.get("case_id"),
                           "elements": scene.elements,
                           "events": scene.events,
                           "sources": (digest or {}).get("files", []),
                           "text_blocks": (digest or {}).get("text_blocks", [])[:20]})

    # contract aliases (explicit file names in output_contract)
    contract = (digest or {}).get("output_contract") if digest else None
    aliases = _contract_aliases(contract)
    made = []
    for name, kind in aliases:
        src = artifacts.get(kind)
        if not src:
            continue
        dst = os.path.join(out_dir, os.path.basename(name))
        if os.path.abspath(dst) != os.path.abspath(src):
            shutil.copyfile(src, dst)
            made.append(os.path.basename(dst))

    status, uncertainty, limitations, changes = _verdict(
        spec_norm, chk, digest, caption_auto, scene,
        validation_errors=spec_mod.validate(spec_norm)[0])
    result_path = os.path.join(out_dir, "result.json")
    artifacts["result"] = result_path
    doc = report.build_result(
        case_id=(digest or {}).get("case_id") or spec_norm.get("case_id") or "",
        spec=spec_norm, scene=scene, info=info, checks=chk, artifacts=artifacts,
        sources=_sources(digest, spec_norm), mapping_rows=mapping_rows,
        svg_hash=svg_hash, rebuild_hash=rebuild_hash,
        contract=contract, status=status, uncertainty=uncertainty, changes=changes,
        limitations=limitations, caption_auto=caption_auto)
    doc["exports"] = {"png": render_info, "formats": fig.get("formats")}
    doc["contract_files"] = made
    write_json(result_path, doc)

    readme = os.path.join(out_dir, "README_FIGURE.md")
    report.write_readme(readme, spec_norm, info, chk, artifacts, doc["sources"], uncertainty)

    summary = {"status": status, "out_dir": out_dir,
               "svg": paths.get("svg"), "png": paths.get("png"), "pdf": paths.get("pdf"),
               "checks": chk["counts"], "all_pass": chk["all_pass"],
               "blocking": chk["blocking_failures"],
               "result": result_path, "elements": len(scene.elements),
               "panels": len(scene.panels), "svg_sha256": svg_hash[:16],
               "identical_rebuild": (rebuild_hash == svg_hash) if rebuild_hash else None}
    _echo(summary)
    if args.strict and not chk["all_pass"]:
        return 2
    return 0


def _verdict(spec, chk, digest, caption_auto, scene, validation_errors=None):
    changes = [{"step": "layout", "action": e["kind"], "detail": e["detail"]}
               for e in scene.events][:40]
    uncertainty = list(spec.get("uncertainty") or [])
    limitations = []
    if spec.get("_auto"):
        limitations.append("Spec was auto-drafted from the digest; entities and statements "
                           "need review against the materials.")
    if caption_auto:
        limitations.append("caption.txt is generated from title/takeaway, not written by hand.")
    if chk["blocking_failures"]:
        limitations.append("Failed checks: " + ", ".join(chk["blocking_failures"]))
    if validation_errors:
        limitations.append("Spec validation errors: " + "; ".join(
            e.get("message", "") for e in validation_errors[:4]))
    degrading = {"edge.missing_node", "panel.empty", "chart.empty", "chart.no_series",
                 "export.backend_failed",
                 "layout.body_too_small", "layout.panel_too_small", "axis.log_fallback"}
    degraded = [e for e in scene.events if e["kind"] in degrading]
    status = "ok"
    if not chk["all_pass"] or spec.get("_auto") or validation_errors or degraded:
        status = "partial"
    if not os.path.exists((digest or {}).get("case_path") or "") and not digest:
        uncertainty.append("No case digest was provided to build; contract fields cannot be mapped.")
    for e in degraded[:5]:
        uncertainty.append("Layout degraded: %s (%s)" % (e["kind"], e["detail"]))
    return status, uncertainty, limitations, changes


def _sources(digest, spec):
    out = []
    for f in (digest or {}).get("files", []):
        out.append({"name": f.get("name"), "file": f.get("rel") or f.get("name"),
                    "sha256": f.get("sha256"), "pages": f.get("pages"),
                    "kind": f.get("kind"), "bytes": f.get("bytes")})
    if not out:
        for m in (spec.get("provenance") or {}).get("materials", []):
            out.append(m)
    return out


def _contract_aliases(contract):
    names = []
    def walk(obj):
        if isinstance(obj, dict):
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)
        elif isinstance(obj, str):
            for m in __import__("re").finditer(r"[\w./-]+\.(svg|png|pdf|json|csv|txt)", obj):
                ext = m.group(1)
                kind = {"svg": "editable", "png": "preview", "pdf": "print",
                        "csv": "mapping", "json": "checks", "txt": "caption"}[ext]
                names.append((os.path.basename(m.group(0)), kind))
    walk(contract)
    seen, out = set(), []
    for n, k in names:
        if n not in seen:
            seen.add(n)
            out.append((n, k))
    return out


def cmd_digest(args):
    d = case_mod.ingest(args.case, args.input, out_json=args.out, out_md=args.markdown)
    _echo({"case_id": d["case_id"], "files": len(d["files"]), "tables": len(d["tables"]),
           "text_blocks": len(d["text_blocks"]), "captions": len(d["captions"]),
           "chars": d["chars_extracted"], "out": args.out,
           "entities": [e["name"] for e in d["entity_candidates"][:10]]})
    return 0


def cmd_init_spec(args):
    digest = read_json(args.digest) or {}
    case = read_json(args.case) if args.case and os.path.exists(args.case) else {}
    formats = [f.strip() for f in args.formats.split(",")] if args.formats else None
    spec = spec_mod.auto_draft(digest, case, preset=args.preset, width_mm=args.width_mm,
                               height_mm=args.height_mm, formats=formats)
    if args.title:
        spec["figure"]["title"] = args.title
    spec["_base_dir"] = args.input
    write_json(args.out, spec)
    _echo({"spec": args.out, "panels": [{"id": p["id"], "type": p["type"],
                                         "title": p.get("title")} for p in spec["panels"]],
           "title": spec["figure"]["title"],
           "note": "auto draft: replace placeholder text, add sources"})
    return 0


def cmd_validate(args):
    raw = _read_spec(args.spec)
    base = _base_dir_for(raw, args.spec)
    spec = spec_mod.normalize(copy.deepcopy(raw), base_dir=base)
    errs, warns = spec_mod.validate(spec)
    _echo({"errors": errs, "warnings": warns,
           "panels": len(spec["panels"]), "ok": not errs})
    return 1 if errs else 0


def cmd_doctor(args):
    fam = resolve_family()
    cjk, cjk_path = find_cjk_family()
    info = {"version": VERSION, "python": sys.version.split()[0],
            "executable": sys.executable, "platform": sys.platform,
            "matplotlib": None, "numpy": None, "pandas": None,
            "font_default": fam, "cjk_font": {"family": cjk, "path": cjk_path},
            "fonts_available_sample": available_families(12),
            "pdftotext": shutil.which("pdftotext") is not None}
    for mod in ("matplotlib", "numpy", "pandas", "fitz", "openpyxl", "fontTools", "PIL"):
        try:
            m = __import__(mod)
            info[mod] = getattr(m, "__version__", "present")
        except Exception:
            info[mod] = None
    info["writable_cwd"] = os.access(os.getcwd(), os.W_OK)
    _echo(info)
    return 0 if info.get("matplotlib") else 1


def cmd_auto(args):
    ensure_dir(args.work)
    ensure_dir(args.out)
    digest_path = os.path.join(args.work, "digest.json")
    digest = case_mod.ingest(args.case, args.input, out_json=digest_path,
                             out_md=os.path.join(args.work, "digest.md"))
    spec = spec_mod.auto_draft(digest, read_json(args.case) if args.case else {})
    spec["_base_dir"] = args.input
    spec_path = os.path.join(args.work, "figure_spec.json")
    write_json(spec_path, spec)
    ns = argparse.Namespace(spec=spec_path, out=args.out, dpi=args.dpi, formats=None,
                            digest=digest_path, case=args.case, strict=False,
                            no_repro=False)
    return cmd_build(ns)


def main(argv=None):
    ap = argparse.ArgumentParser(description="deterministic graphical-abstract compiler")
    ap.add_argument("--version", action="version", version="ga-skill " + VERSION)
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("doctor")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("digest")
    p.add_argument("--input", default="/input")
    p.add_argument("--case", default="/input/case.json")
    p.add_argument("--out", default="digest.json")
    p.add_argument("--markdown", default="digest.md")
    p.set_defaults(func=cmd_digest)

    p = sub.add_parser("init-spec")
    p.add_argument("--digest", required=True)
    p.add_argument("--case", default=None)
    p.add_argument("--input", default="/input")
    p.add_argument("--out", required=True)
    p.add_argument("--preset", default=None)
    p.add_argument("--width-mm", type=float, default=None)
    p.add_argument("--height-mm", type=float, default=None)
    p.add_argument("--formats", default=None)
    p.add_argument("--title", default=None)
    p.set_defaults(func=cmd_init_spec)

    p = sub.add_parser("validate")
    p.add_argument("--spec", required=True)
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("build")
    p.add_argument("--spec", required=True)
    p.add_argument("--out", default="/app/output")
    p.add_argument("--digest", default=None)
    p.add_argument("--case", default=None)
    p.add_argument("--dpi", type=int, default=None)
    p.add_argument("--formats", default=None)
    p.add_argument("--strict", action="store_true")
    p.add_argument("--no-repro", action="store_true")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("auto")
    p.add_argument("--input", default="/input")
    p.add_argument("--case", default="/input/case.json")
    p.add_argument("--work", default="/app/work")
    p.add_argument("--out", default="/app/output")
    p.add_argument("--dpi", type=int, default=None)
    p.set_defaults(func=cmd_auto)

    args = ap.parse_args(argv)
    if not getattr(args, "cmd", None):
        ap.print_help()
        return 0
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
