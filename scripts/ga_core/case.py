"""Read whatever the case actually contains.

The platform does not publish the case schema, so this module never assumes
field names.  It inventories every file under the input directory, extracts
page-anchored text, table profiles and numeric statements, and keeps the
provenance needed to cite a figure element back to `file.pdf p3`.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import zipfile

from .util import (clean_text, sha256_file, split_label_unit, numbers_in,
                   short_path, write_json, has_cjk)

TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".log", ".json"}
TABLE_EXT = {".csv", ".tsv", ".xlsx", ".xls", ".jsonl"}
PDF_EXT = {".pdf"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".gif"}
DOC_EXT = {".docx"}

MAX_PAGE_CHARS = 6000
MAX_PAGES = 40
SKIP_DIRS = {"output", "out", "results", "work", "figures_out", "__pycache__",
             "node_modules", ".git", "assets_out"}


def _read_text_file(path):
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            with open(path, "r", encoding=enc) as fh:
                return fh.read()
        except (UnicodeDecodeError, LookupError):
            continue
    return ""


# ------------------------------------------------------------------- PDF
def _pdf_text(path):
    pages = []
    try:
        import fitz
        doc = fitz.open(path)
        for i in range(min(doc.page_count, MAX_PAGES)):
            t = doc[i].get_text("text") or ""
            pages.append({"page": i + 1, "text": t[:MAX_PAGE_CHARS]})
        n = doc.page_count
        doc.close()
        return pages, n, "pymupdf"
    except Exception:
        pass
    try:
        import subprocess
        info = subprocess.run(["pdfinfo", path], capture_output=True, timeout=30)
        m = re.search(rb"Pages:\s+(\d+)", info.stdout)
        n = int(m.group(1)) if m else 1
        for i in range(1, min(n, MAX_PAGES) + 1):
            out = subprocess.run(["pdftotext", "-layout", "-f", str(i), "-l", str(i), path, "-"],
                                 capture_output=True, timeout=60)
            pages.append({"page": i, "text": out.stdout.decode("utf-8", "ignore")[:MAX_PAGE_CHARS]})
        return pages, n, "pdftotext"
    except Exception:
        return [], 0, "unavailable"


CAPTION_RE = re.compile(
    r"((?:Fig(?:ure)?\.?|Scheme|Table)\s*[\dA-Z]+[a-z]?)\s*[.:|\u2014-]?\s*([^\n]{25,400})",
    re.IGNORECASE)


def _captions(pages):
    out = []
    for p in pages:
        for m in CAPTION_RE.finditer(p["text"]):
            out.append({"label": m.group(1).strip(), "caption": clean_text(m.group(2))[:400],
                        "page": p["page"]})
    return out[:40]


# ----------------------------------------------------------------- tables
def _profile_rows(header, rows):
    cols = []
    for j, name in enumerate(header):
        vals = [r[j] for r in rows if j < len(r)]
        nums = []
        empty = 0
        for v in vals:
            if v in (None, "", "NA", "na", "NaN", "-"):
                empty += 1
                continue
            try:
                nums.append(float(str(v).replace(",", "")))
            except ValueError:
                pass
        label, unit = split_label_unit(str(name))
        col = {"name": str(name), "label": label, "unit": unit, "n": len(vals),
               "missing": empty, "numeric": bool(nums) and len(nums) >= max(1, len(vals) // 2)}
        if col["numeric"] and nums:
            col.update({"min": round(min(nums), 6), "max": round(max(nums), 6),
                        "mean": round(sum(nums) / len(nums), 6), "n_numeric": len(nums)})
        else:
            uniq = []
            for v in vals:
                s = str(v)
                if s not in uniq and s not in ("", "NA", "na"):
                    uniq.append(s)
                if len(uniq) >= 8:
                    break
            col["examples"] = uniq
        cols.append(col)
    return cols


def _csv_table(path):
    text = _read_text_file(path)
    if not text.strip():
        return None
    try:
        dialect = csv.Sniffer().sniff(text[:4000], delimiters=",;\t")
        delim = dialect.delimiter
    except Exception:
        delim = "\t" if path.lower().endswith(".tsv") else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if not rows:
        return None
    header = [clean_text(c) for c in rows[0]]
    body = rows[1:]
    cols = _profile_rows(header, body)
    return {"header": header, "rows": body, "columns": cols, "n_rows": len(body)}


def _xlsx_table(path):
    try:
        import openpyxl
    except Exception:
        return None
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception:
        return None
    out = []
    for ws in wb.worksheets:
        rows = []
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i > 4000:
                break
            if row and any(v is not None and str(v).strip() for v in row):
                rows.append(["" if v is None else v for v in row])
        if len(rows) < 2:
            continue
        header = [clean_text(c) for c in rows[0]]
        body = rows[1:]
        out.append({"sheet": ws.title, "header": header, "rows": body,
                    "columns": _profile_rows(header, body), "n_rows": len(body)})
    wb.close()
    return out or None


def _json_table(path):
    obj = None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            obj = json.load(fh)
    except Exception:
        return None
    if isinstance(obj, dict):
        for key in ("data", "rows", "records", "table"):
            if isinstance(obj.get(key), list):
                obj = obj[key]
                break
    if not (isinstance(obj, list) and obj and isinstance(obj[0], dict)):
        return None
    header = list(obj[0].keys())
    rows = [[rec.get(h, "") for h in header] for rec in obj]
    return {"header": header, "rows": rows, "columns": _profile_rows(header, rows),
            "n_rows": len(rows)}


def load_table(path, sheet=None):
    if not path or not os.path.exists(path):
        return None
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in (".csv", ".tsv"):
            return _csv_table(path)
        if ext in (".xlsx", ".xls"):
            sheets = _xlsx_table(path)
            if not sheets:
                return None
            if sheet:
                for s in sheets:
                    if str(s.get("sheet")) == str(sheet):
                        return s
            return sheets[0]
        if ext in (".json", ".jsonl"):
            return _json_table(path)
    except Exception:
        return None
    return None


# ---------------------------------------------------------------- helpers
def _docx_text(path):
    try:
        with zipfile.ZipFile(path) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", "ignore")
        xml = re.sub(r"</w:p>", "\n", xml)
        return clean_text(re.sub(r"<[^>]+>", "", xml))[:20000]
    except Exception:
        return ""


ENT_RE = re.compile(r"\b[A-Z][A-Za-z0-9]{1,6}(?:[-/][A-Za-z0-9]{1,5})?\b")
STOP = {"The", "This", "These", "Figure", "Table", "Fig", "We", "Our", "In", "With",
        "However", "Here", "There", "Then", "Both", "Each", "Using", "From", "After",
        "Before", "All", "For", "And", "But", "Not", "Was", "Were", "Are", "Is", "It",
        "RNA", "DNA", "PCR", "SD", "SEM", "NS", "WT", "KO", "USA", "EU", "PDF", "CSV"}


def _entities(text, limit=24):
    counts = {}
    for m in ENT_RE.finditer(text):
        tok = m.group(0)
        if tok in STOP or len(tok) < 3:
            continue
        counts[tok] = counts.get(tok, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [{"name": k, "mentions": v} for k, v in ranked[:limit] if v >= 2]


NUM_STMT = re.compile(
    r"([A-Za-z\u4e00-\u9fa5][^.;\n]{0,60}?)\s*(?:=|was|were|reached|increased to|decreased to|of)?\s*"
    r"(\d+(?:\.\d+)?)\s*(%|pg/mL|ng/mL|mg/mL|µg/mL|μg/mL|mg/kg|µM|μM|nM|mM|fold|h|min|s|mm|µm|μm|cells)"
)


def _numeric_statements(text, limit=40):
    out = []
    for m in NUM_STMT.finditer(text):
        phrase = clean_text(m.group(1))[-80:]
        out.append({"phrase": phrase, "value": float(m.group(2)), "unit": m.group(3)})
        if len(out) >= limit:
            break
    return out


def _walk(input_dir):
    files = []
    for root, dirs, names in os.walk(input_dir):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS and not d.startswith(".")]
        for name in names:
            if name.startswith("."):
                continue
            path = os.path.join(root, name)
            if os.path.islink(path):
                continue
            files.append(path)
    return sorted(files)


def _collect_refs(obj, out, depth=0):
    if depth > 8:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str) and re.search(r"\.(pdf|csv|tsv|xlsx?|docx|txt|md|png|jpe?g|tiff?)$",
                                                v, re.IGNORECASE):
                out.add(v)
            else:
                _collect_refs(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            _collect_refs(v, out, depth + 1)


def find_task_text(case, input_dir):
    for key in ("task", "task_md", "instruction", "instructions", "prompt", "brief",
                "description", "workorder", "request"):
        v = case.get(key) if isinstance(case, dict) else None
        if isinstance(v, str) and len(v.strip()) > 40:
            return v.strip()
    for name in ("task.md", "TASK.md", "instruction.md", "brief.md", "README.md"):
        p = os.path.join(input_dir, name)
        if os.path.exists(p):
            return _read_text_file(p).strip()
    return ""


def find_contract(case):
    if not isinstance(case, dict):
        return None
    for key in ("output_contract", "outputs", "expected_outputs", "deliverables",
                "output_spec", "required_outputs"):
        if key in case and case[key]:
            return case[key]
    return None


def ingest(case_path, input_dir, out_json=None, out_md=None):
    case = {}
    if case_path and os.path.exists(case_path):
        try:
            with open(case_path, "r", encoding="utf-8-sig") as fh:
                case = json.load(fh)
        except Exception:
            case = {}
    if not isinstance(case, dict):
        case = {"_root": case}

    case_id = str(case.get("case_id") or case.get("id") or case.get("caseId") or
                  os.path.splitext(os.path.basename(case_path or "case"))[0])
    refs = set()
    _collect_refs(case, refs)

    files = []
    seen = set()
    own_outputs = {"digest.json", "digest.md", "checks.json", "result.json",
                   "preflight.json", "provenance.json", "mapping.csv", "caption.txt",
                   "README_FIGURE.md"}
    for path in _walk(input_dir):
        if os.path.abspath(path) == os.path.abspath(case_path or ""):
            continue
        if os.path.basename(path) in own_outputs:
            continue
        if path in seen:
            continue
        seen.add(path)
        files.append(path)
    for ref in refs:
        cand = resolve_ref(ref, input_dir)
        if cand and cand not in seen and os.path.isfile(cand):
            seen.add(cand)
            files.append(cand)

    digest = {"case_id": case_id, "case_path": os.path.abspath(case_path or ""),
              "input_dir": os.path.abspath(input_dir),
              "task_text": find_task_text(case, input_dir)[:8000],
              "output_contract": find_contract(case),
              "case_keys": sorted(case.keys()),
              "files": [], "text_blocks": [], "tables": [], "figures": [],
              "captions": [], "numeric_statements": [], "entity_candidates": [],
              "notes": []}

    all_text = []
    for path in files:
        ext = os.path.splitext(path)[1].lower()
        name = os.path.basename(path)
        entry = {"path": os.path.abspath(path), "name": name,
                 "rel": short_path(path, input_dir), "ext": ext,
                 "bytes": os.path.getsize(path)}
        try:
            entry["sha256"] = sha256_file(path)
        except Exception:
            entry["sha256"] = None
        if ext in PDF_EXT:
            pages, n, engine = _pdf_text(path)
            entry.update({"kind": "pdf", "pages": n, "engine": engine})
            for p in pages:
                digest["text_blocks"].append({"file": name, "page": p["page"],
                                              "text": p["text"]})
                all_text.append(p["text"])
            caps = _captions(pages)
            digest["captions"].extend([dict(c, file=name) for c in caps])
        elif ext in TABLE_EXT:
            table = load_table(path)
            if table:
                entry.update({"kind": "table", "n_rows": table["n_rows"],
                              "columns": [c["name"] for c in table["columns"]]})
                digest["tables"].append({
                    "id": "T%d" % (len(digest["tables"]) + 1), "file": name,
                    "path": os.path.abspath(path), "sheet": table.get("sheet"),
                    "n_rows": table["n_rows"],
                    "columns": table["columns"],
                    "preview": [table["header"]] + table["rows"][:6]})
            else:
                entry.update({"kind": "table", "note": "unreadable table"})
        elif ext == ".svg":
            txt = _read_text_file(path)
            labels = [clean_text(re.sub(r"<[^>]+>", "", t))
                      for t in re.findall(r"<text[^>]*>(.*?)</text>", txt, re.S)]
            labels = [l for l in labels if l]
            vb = re.search(r'viewBox="([^"]+)"', txt)
            size = re.search(r'width="([\d.]+)mm"\s+height="([\d.]+)mm"', txt)
            entry.update({"kind": "svg", "n_text": len(labels),
                          "viewBox": vb.group(1) if vb else None,
                          "size_mm": [float(size.group(1)), float(size.group(2))] if size else None})
            digest.setdefault("embedded_figures", []).append({
                "file": name, "labels": labels[:80], "viewBox": entry["viewBox"],
                "size_mm": entry["size_mm"]})
            digest["text_blocks"].append({"file": name, "page": None,
                                          "text": "\n".join(labels)[:MAX_PAGE_CHARS]})
            all_text.append("\n".join(labels))
        elif ext in IMAGE_EXT:
            entry["kind"] = "image"
            try:
                from PIL import Image
                with Image.open(path) as im:
                    entry.update({"width": im.width, "height": im.height,
                                  "mode": im.mode})
            except Exception:
                pass
            entry["note"] = "raster only; not digitised"
        elif ext == ".docx":
            txt = _docx_text(path)
            entry["kind"] = "docx"
            digest["text_blocks"].append({"file": name, "page": None, "text": txt})
            all_text.append(txt)
        elif ext in TEXT_EXT:
            txt = _read_text_file(path)
            entry["kind"] = "text"
            digest["text_blocks"].append({"file": name, "page": None, "text": txt[:MAX_PAGE_CHARS]})
            all_text.append(txt)
        else:
            entry["kind"] = "other"
        digest["files"].append(entry)

    joined = "\n".join(all_text)
    digest["numeric_statements"] = _numeric_statements(joined)
    digest["entity_candidates"] = _entities(joined)
    digest["chars_extracted"] = len(joined)
    if not joined and digest["tables"]:
        digest["notes"].append("no free text; only tables were found")
    if not files:
        digest["notes"].append("input directory is empty")

    if out_json:
        write_json(out_json, digest)
    if out_md:
        with open(out_md, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render_markdown(digest))
    return digest


def resolve_ref(ref, input_dir):
    ref = str(ref).strip()
    if not ref:
        return None
    if os.path.isabs(ref) and os.path.exists(ref):
        return ref
    cand = os.path.join(input_dir, ref)
    if os.path.exists(cand):
        return cand
    cand = os.path.join(os.path.dirname(input_dir.rstrip("/\\")), ref)
    if os.path.exists(cand):
        return cand
    base = os.path.basename(ref)
    for root, _dirs, names in os.walk(input_dir):
        if base in names:
            return os.path.join(root, base)
    return None


def render_markdown(d):
    L = []
    L.append("# Case digest: %s" % d.get("case_id"))
    L.append("")
    if d.get("task_text"):
        L.append("## Task text")
        L.append("")
        L.append(d["task_text"][:2500])
        L.append("")
    if d.get("output_contract"):
        L.append("## Output contract (copy every field into result.json)")
        L.append("")
        L.append("```json")
        L.append(json.dumps(d["output_contract"], ensure_ascii=False)[:1500])
        L.append("```")
        L.append("")
    L.append("## Files")
    L.append("")
    L.append("| file | kind | size | detail |")
    L.append("|---|---|---|---|")
    for f in d.get("files", []):
        detail = f.get("pages") or f.get("n_rows") or f.get("width") or ""
        if f.get("columns"):
            detail = "%s rows; cols: %s" % (f.get("n_rows"), ", ".join(f["columns"][:8]))
        L.append("| %s | %s | %d B | %s |" % (f["rel"], f.get("kind"), f.get("bytes", 0), detail))
    L.append("")
    if d.get("tables"):
        L.append("## Tables")
        for t in d["tables"]:
            L.append("")
            L.append("### %s (%s%s)" % (t["file"], t["id"], ", sheet " + t["sheet"] if t.get("sheet") else ""))
            for c in t["columns"]:
                if c.get("numeric"):
                    L.append("- `%s` numeric, unit=%s, n=%d, missing=%d, range=[%s, %s]"
                             % (c["name"], c.get("unit") or "-", c["n"], c["missing"],
                                c.get("min"), c.get("max")))
                else:
                    L.append("- `%s` categorical, examples=%s" % (c["name"], c.get("examples")))
            if t.get("preview"):
                L.append("")
                L.append("```")
                for row in t["preview"][:5]:
                    L.append(" | ".join(str(v) for v in row))
                L.append("```")
    if d.get("captions"):
        L.append("")
        L.append("## Figure / table captions found in the PDF")
        for c in d["captions"][:12]:
            L.append("- %s (%s p%s): %s" % (c["label"], c["file"], c["page"], c["caption"][:220]))
    if d.get("embedded_figures"):
        L.append("")
        L.append("## Existing vector figures (rebuild these labels in the spec)")
        for f in d["embedded_figures"]:
            L.append("")
            L.append("- %s, viewBox %s, %s labels: %s" % (
                f["file"], f.get("viewBox"), len(f.get("labels") or []),
                "; ".join((f.get("labels") or [])[:16])))
    if d.get("numeric_statements"):
        L.append("")
        L.append("## Numeric statements (candidates for value labels)")
        for s in d["numeric_statements"][:15]:
            L.append("- %s **%s %s**" % (s["phrase"][-60:], s["value"], s["unit"]))
    if d.get("entity_candidates"):
        L.append("")
        L.append("## Entity candidates (by frequency, verify in text)")
        L.append(", ".join("%s(%d)" % (e["name"], e["mentions"]) for e in d["entity_candidates"]))
    L.append("")
    for note in d.get("notes", []):
        L.append("> " + note)
    return "\n".join(L) + "\n"
