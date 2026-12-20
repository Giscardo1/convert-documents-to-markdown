"""Pages of a PDF: which have a usable text layer and which must be read by OCR; contiguous stretches of one kind;
page extraction; joining the Markdown of the stretches. Standard library plus poppler (pdftotext, pdfinfo, pdfimages).

A page is "scansione" when its text layer has fewer than THIN_WORDS words, "scansione_ocr" when it has text but an
image covers at least COPERTURA of it (a scan with an OCR layer written by the scanner), "testo" otherwise.
"""
import os
import shutil
import subprocess
from collections import namedtuple

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENV_PY = os.path.join(SKILL, ".venv", "bin", "python")
ESTRAI = os.path.join(SKILL, "scripts", "estrai_pagine.py")
THIN_WORDS = 10       # same threshold as converti.py: fewer words = no usable text layer
COPERTURA = 0.85      # an image covering this share of the page, with text on it: scan with an OCR layer
Pagina = namedtuple("Pagina", "n tipo parole")


def _poppler(nome):
    found = shutil.which(nome) or next((p for p in (f"/opt/homebrew/bin/{nome}", f"/usr/local/bin/{nome}")
                                        if os.path.exists(p)), None)
    if not found:
        raise RuntimeError(f"{nome} is missing: install poppler (brew install poppler)")
    return found


def _esegui(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{os.path.basename(cmd[0])} failed: {(r.stderr or '').strip()[:200]}")
    return r.stdout


def parole_per_pagina(pdf):
    """Words of the text layer, page by page (pdftotext ends every page with a form feed)."""
    pages = _esegui([_poppler("pdftotext"), "-enc", "UTF-8", pdf, "-"]).split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return [len(p.split()) for p in pages]


def _dimensioni(pdf, n):
    """{page: (width, height)} in points."""
    out = {}
    for line in _esegui([_poppler("pdfinfo"), "-f", "1", "-l", str(n), pdf]).splitlines():
        if line.startswith("Page") and " size: " in line:
            c = line.split()
            out[int(c[1])] = (float(c[3]), float(c[5]))
    return out


def _copertura(pdf, dims):
    """{page: share of the page covered by its largest image}, from the placement resolution of each image."""
    out = {}
    for line in _esegui([_poppler("pdfimages"), "-list", pdf]).splitlines()[2:]:
        c = line.split()
        if len(c) < 14 or c[2] != "image":
            continue
        page, w, h, xppi, yppi = int(c[0]), int(c[3]), int(c[4]), float(c[12]), float(c[13])
        if xppi <= 0 or yppi <= 0 or page not in dims:
            continue
        pw, ph = dims[page]
        out[page] = max(out.get(page, 0.0), min(1.0, (w / xppi * 72) * (h / yppi * 72) / (pw * ph)))
    return out


def classifica(pdf):
    """[Pagina(n, tipo, parole)] for every page, n from 1."""
    words = parole_per_pagina(pdf)
    cover = _copertura(pdf, _dimensioni(pdf, len(words))) if words else {}
    out = []
    for i, w in enumerate(words, 1):
        tipo = "scansione" if w < THIN_WORDS else "scansione_ocr" if cover.get(i, 0) >= COPERTURA else "testo"
        out.append(Pagina(i, tipo, w))
    return out


def tratti(pagine, livello):
    """Contiguous stretches [(genere, [n, ...])], genere "testo" or "ocr". A scan with the scanner's OCR layer keeps
    that layer at the fast level and is read again by OCR at the accurate and maximum levels."""
    out = []
    for p in pagine:
        g = "ocr" if p.tipo == "scansione" or (p.tipo == "scansione_ocr" and livello != "veloce") else "testo"
        if out and out[-1][0] == g:
            out[-1][1].append(p.n)
        else:
            out.append((g, [p.n]))
    return out


def estrai(pdf, numeri, out):
    """Write the pages numeri (from 1) of pdf into out; returns out."""
    r = subprocess.run([VENV_PY, ESTRAI, pdf, out, ",".join(str(n) for n in numeri)], capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(out):
        raise RuntimeError(f"page extraction failed: {(r.stderr or '').strip()[-200:]}")
    return out


def unisci(parti):
    """Markdown of the stretches, in page order, separated by a blank line."""
    return "\n\n".join(p.strip("\n") for p in parti) + "\n"
