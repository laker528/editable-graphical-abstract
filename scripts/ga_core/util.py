"""Small shared helpers: files, hashes, units, text hygiene."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import datetime
import unicodedata

MM_PER_INCH = 25.4
PT_PER_INCH = 72.0
MM_PER_PT = MM_PER_INCH / PT_PER_INCH  # 0.352777...


def mm_from_pt(pt):
    return float(pt) * MM_PER_PT


def pt_from_mm(mm):
    return float(mm) / MM_PER_PT


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


def write_json(path, obj, indent=2):
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=indent, sort_keys=False)
        fh.write("\n")
    os.replace(tmp, path)


def ensure_dir(path):
    if path:
        os.makedirs(path, exist_ok=True)


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def slugify(text, limit=24):
    text = unicodedata.normalize("NFKD", str(text))
    text = text.encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return (text[:limit] or "item")


def clamp(value, lo, hi):
    return lo if value < lo else (hi if value > hi else value)


def short_path(path, base=None):
    if not path:
        return ""
    if base:
        try:
            return os.path.relpath(path, base)
        except ValueError:
            pass
    return path


NUM_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?")


def numbers_in(text):
    out = []
    for m in NUM_RE.finditer(text or ""):
        raw = m.group(0).replace(",", ".")
        try:
            out.append(float(raw))
        except ValueError:
            pass
    return out


UNIT_HINT = re.compile(
    r"\(([^()]*?(?:%|/|µ|μ|u[A-Za-z]|[a-zA-Z]{1,4}\b)[^()]*)\)\s*$")


def split_label_unit(label):
    """'IL-6 (pg/mL)' -> ('IL-6', 'pg/mL'); leaves plain labels alone."""
    if not label:
        return "", ""
    m = re.search(r"^(.*?)\s*[\(\[]([^\(\)\[\]]{1,24})[\)\]]\s*$", str(label))
    if not m:
        return str(label), ""
    head, unit = m.group(1).strip(), m.group(2).strip()
    if not head:
        return str(label), ""
    return head, unit


def clean_text(text):
    """Collapse whitespace; keep unicode (CJK, micro sign) intact."""
    if text is None:
        return ""
    return re.sub(r"\s+", " ", str(text)).strip()


def xml_escape(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def has_cjk(text):
    for ch in str(text or ""):
        if "\u2e80" <= ch <= "\u9fff" or "\uf900" <= ch <= "\ufaff":
            return True
    return False


def fmt_num(value, digits=None):
    """Stable, compact number formatting used for value labels."""
    if value is None:
        return ""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if digits is None:
        if v != 0 and abs(v) < 0.01:
            digits = 2
        elif abs(v) >= 1000:
            digits = 0
        elif abs(v) >= 100:
            digits = 1
        else:
            digits = 2 if abs(v - round(v)) > 1e-9 else 0
    s = ("%." + str(int(digits)) + "f") % v
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def temp_dir(prefix="ga-"):
    return tempfile.mkdtemp(prefix=prefix)
