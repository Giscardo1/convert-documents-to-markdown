"""Pages of a PDF: which have a usable text layer and which must be read by OCR; contiguous stretches of one kind;
page extraction; joining the Markdown of the stretches. Standard library plus poppler (pdftotext, pdfinfo, pdfimages).

A page is "scan" when its text layer has fewer than THIN_WORDS words, "scan_ocr" when it has text but an
image covers at least COVERAGE of it (a scan with an OCR layer written by the scanner), "text" otherwise.
"""
import os
import shutil
import subprocess
from collections import namedtuple

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENV_PY = os.path.join(SKILL, ".venv", "bin", "python")
EXTRACT = os.path.join(SKILL, "scripts", "extract_pages.py")
THIN_WORDS = 10       # same threshold as convert.py: fewer words = no usable text layer
COVERAGE = 0.85      # an image covering this share of the page, with text on it: scan with an OCR layer
Page = namedtuple("Page", "n kind words")


def _poppler(name):
    found = shutil.which(name) or next((p for p in (f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}")
                                        if os.path.exists(p)), None)
    if not found:
        raise RuntimeError(f"{name} is missing: install poppler (brew install poppler)")
    return found


def _execute(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{os.path.basename(cmd[0])} failed: {(r.stderr or '').strip()[:200]}")
    return r.stdout


def words_per_page(pdf):
    """Words of the text layer, page by page (pdftotext ends every page with a form feed)."""
    pages = _execute([_poppler("pdftotext"), "-enc", "UTF-8", pdf, "-"]).split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return [len(p.split()) for p in pages]


def _sizes(pdf, n):
    """{page: (width, height)} in points."""
    out = {}
    for line in _execute([_poppler("pdfinfo"), "-f", "1", "-l", str(n), pdf]).splitlines():
        if line.startswith("Page") and " size: " in line:
            c = line.split()
            out[int(c[1])] = (float(c[3]), float(c[5]))
    return out


def _coverage(pdf, dims):
    """{page: share of the page covered by its largest image}, from the placement resolution of each image."""
    out = {}
    for line in _execute([_poppler("pdfimages"), "-list", pdf]).splitlines()[2:]:
        c = line.split()
        if len(c) < 14 or c[2] != "image":
            continue
        page, w, h, xppi, yppi = int(c[0]), int(c[3]), int(c[4]), float(c[12]), float(c[13])
        if xppi <= 0 or yppi <= 0 or page not in dims:
            continue
        pw, ph = dims[page]
        out[page] = max(out.get(page, 0.0), min(1.0, (w / xppi * 72) * (h / yppi * 72) / (pw * ph)))
    return out


def classify(pdf):
    """[Page(n, kind, words)] for every page, n from 1."""
    words = words_per_page(pdf)
    cover = _coverage(pdf, _sizes(pdf, len(words))) if words else {}
    out = []
    for i, w in enumerate(words, 1):
        kind = "scan" if w < THIN_WORDS else "scan_ocr" if cover.get(i, 0) >= COVERAGE else "text"
        out.append(Page(i, kind, w))
    return out


def stretches(pages, level):
    """Contiguous stretches [(stretch_kind, [n, ...])], stretch_kind "text" or "ocr". A scan with the scanner's OCR
    layer keeps that layer at the fast level and is read again by OCR at the accurate and maximum levels."""
    out = []
    for p in pages:
        g = "ocr" if p.kind == "scan" or (p.kind == "scan_ocr" and level != "fast") else "text"
        if out and out[-1][0] == g:
            out[-1][1].append(p.n)
        else:
            out.append((g, [p.n]))
    return out


def extract(pdf, numbers, out):
    """Write the pages numbers (from 1) of pdf into out; returns out."""
    r = subprocess.run([VENV_PY, EXTRACT, pdf, out, ",".join(str(n) for n in numbers)], capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(out):
        raise RuntimeError(f"page extraction failed: {(r.stderr or '').strip()[-200:]}")
    return out


def merge(parts_):
    """Markdown of the stretches, in page order, separated by a blank line."""
    return "\n\n".join(p.strip("\n") for p in parts_) + "\n"
