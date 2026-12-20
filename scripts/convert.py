"""Document -> Markdown on this Mac, with the tools chosen in the comparisons of 19-20/12/2026
(summarised in references/details.md; the test bench of the maximum level is in docs/test-bench.md).

Usage:
  python3 convert.py DOCUMENT [-o OUTPUT.md] [--level fast|accurate|maximum] [--mode fix|flag]
                     [--ocr auto|off|force] [--no-images] [--no-check] [--keep-readings]
  python3 convert.py DOC1 DOC2 ... --outdir DIR [...]   (models loaded once)
  python3 convert.py DOC ... --analyze   (one JSON line per document: pages to read by OCR, seconds per level)

Pages   Every PDF page is checked first (scripts/pages.py): a page with a usable text layer is converted from that
        layer, with no OCR; a page without one (fewer than 10 words) is read by OCR; a full-page image carrying a
        text layer (a scan with the scanner's own OCR) keeps that layer at the fast level and is read again by OCR
        at the accurate and maximum levels. A PDF with both kinds is split into stretches of consecutive pages,
        each converted its own way, then joined in page order (an HTML comment names each stretch). A PDF with no
        page to read by OCR is converted exactly as before.
Levels  for the pages read by OCR (--level, default accurate; --fast is --level fast):
        fast      Docling + RapidOCR, about 5 s per page; born-digital PDFs with the AnyDoc chain, as before.
        accurate  MinerU 4.4.6 with a second, independent reading (Docling + RapidOCR) that lists the passages
                  MinerU may have skipped; about 30 s per page.
        maximum   four readings one after the other (MinerU, Docling + RapidOCR, LightOnOCR-2, Marker; scripts/
                  maximum.py), aligned word by word against MinerU's text: a passage of 6+ words seen by two readings
                  and missing from it, an accent missing in it, a number no reading confirms are added or marked
                  (--mode fix) or only marked with ⚠N (--mode flag, the default); numbers, units and symbols
                  are never changed; a control sheet at the top says what was done and where to look.
                  About 1.5-2 min per page. Exit code 5 if a reading failed (the output is still written).
PDF     Born-digital: Docling 2.159.1, local and offline (layout and TableFormer models in the local cache): best
        text, tables and headings among the 8 free tools tested on 29 documents (articles and guidelines).
        Scans: MinerU 4.4.6 at the accurate level, standard tier (layout and OCR models plus the MinerU2.5-Pro 1.2B
        vision-language model, all local and offline), the best of the free OCR engines compared on scanned pages;
        its figures are saved beside the Markdown (OUTPUT_figure/, OUTPUT_pN-M_figure/ for a stretch) and the text
        inside each figure is read with RapidOCR and quoted under it (--no-check skips the second reading).
        --ocr overrides the page check: off text layer only, auto Docling + RapidOCR on the image areas, force OCR
        of every page at the chosen level. Never a cloud OCR.
        If MinerU is missing or fails: Docling with full-page RapidOCR. If Docling is missing or fails:
        AnyDoc 0.2.5 + de-hyphenation; if AnyDoc fails: pdftotext.
        Before converting, every PDF is checked (scripts/repair_pdf.py, PDFium), always on a copy:
          copy/print restrictions are removed; a damaged internal structure is rebuilt;
          an opening password is asked in a dialog on this Mac (it never leaves the Mac, never printed);
          a PDF that no program can open (truncated download) gets an emergency salvage of the text
          of its surviving pages (scripts/salvage_pdf.py): plain text, flagged at the top, exit code 4.
Images  .png .jpg .jpeg: like scans at the chosen level. .heic .heif (iPhone photos) are converted to PNG with sips
        first; .tif .tiff .bmp .webp too at the accurate and maximum levels (Docling + RapidOCR reads them directly
        at the fast level). --no-images: figures not saved (an HTML comment marks their place).
Others  .doc .docx .odt .rtf .epub .ppt .pptx .odp .xls .xlsx .ods .csv ...: AnyDoc 0.2.5, as before.
Exit codes: 0 converted, 1 could not convert, 2 usage error, 3 OCR needed but not available,
            4 only part of the text converted (damaged or incomplete PDF, or a stretch that failed; output written,
            flagged), 5 maximum level done with one reading missing (output written, the control sheet says which).
Set CONVERT_NO_DIALOG=1 to never show the password dialog (protected PDFs are then reported, not converted).
"""
import argparse
import html
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter

import pages

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENV_PY = os.path.join(SKILL, ".venv", "bin", "python")
HELPER = os.path.join(SKILL, "scripts", "docling_md.py")
REPAIR = os.path.join(SKILL, "scripts", "repair_pdf.py")
DOCLING = "Docling 2.159.1"
ANYDOC = ["npx", "--prefer-offline", "-y", "@firecrawl/anydoc@0.2.5"]   # local copy first: no 70 s wait offline
MIN_WORDS = 50   # AnyDoc fallback: a flagged page with at least this many words has real text
THIN_WORDS = 10  # a PDF page with fewer words than this has no usable text layer
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp", ".heic", ".heif"}
PNG_ALWAYS = {".heic", ".heif"}                # no reader opens them: PNG with sips first
PNG_UNLESS_FAST = {".tif", ".tiff", ".bmp", ".webp"}   # MinerU and the maximum level read PNG
HYPHEN = re.compile(r"(\w+)-(?:[ \t]+|[ \t]*\n[ \t]*)(\w+)")
PDFTOTEXT = shutil.which("pdftotext") or next(
    (p for p in ("/opt/homebrew/bin/pdftotext", "/usr/local/bin/pdftotext") if os.path.exists(p)), None)


def log(msg):
    print(f"convert: {msg}", file=sys.stderr)


# ---------------------------------------------------------------- AnyDoc chain (19/12/2026; the de-hyphenation,
# also applied to Docling's output, leaves suspended hyphens alone since the evening of 19/12)
SUSPENDED = {"to", "and", "or", "nor"}


def dehyphenate(md):
    """Join 'a- b' into 'ab' only if 'ab' occurs elsewhere in the same text, except suspended hyphens
    ('low- to moderate', 'pre- and post-': b is to/and/or/nor and a is itself a word of the text)."""
    vocab = Counter(w.lower() for w in re.findall(r"\w+", md))
    joined = 0

    def rep(m):
        nonlocal joined
        a, b = m.group(1), m.group(2)
        if b.lower() in SUSPENDED and vocab.get(a.lower(), 0) > 0:
            return m.group(0)
        if vocab.get((a + b).lower(), 0) > 0:
            joined += 1
            return a + b
        return m.group(0)

    return HYPHEN.sub(rep, md), joined


def flagged_pages(err):
    """Pages AnyDoc reports as needing OCR, e.g. 'pages 4-5, 7 of 10 need OCR'."""
    m = re.search(r"pages? ([\d,\s-]+?) of (\d+) needs? OCR", err)
    if not m:
        return [], 0
    pages = []
    for part in m.group(1).split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            pages.extend(range(int(a), int(b) + 1))
        elif part:
            pages.append(int(part))
    return pages, int(m.group(2))


def page_words(pdf, page):
    r = subprocess.run([PDFTOTEXT, "-enc", "UTF-8", "-f", str(page), "-l", str(page), pdf, "-"],
                       capture_output=True, text=True)
    return len(r.stdout.split())


def anydoc_chain(src, is_pdf):
    """AnyDoc 0.2.5; for PDFs de-hyphenation, and pdftotext when AnyDoc refuses a PDF that has text.
    Returns (exit code, markdown or None, note)."""
    with tempfile.TemporaryDirectory() as td:
        tmp = os.path.join(td, "out.md")
        try:
            r = subprocess.run(ANYDOC + [src, "-o", tmp], capture_output=True, text=True)
        except FileNotFoundError:
            return 1, None, "npx not found: Node.js 20+ is needed for AnyDoc (brew install node)"
        err = " ".join((r.stderr or "").split())
        if r.returncode == 0 and os.path.exists(tmp):
            with open(tmp, encoding="utf-8", errors="replace") as f:
                md = f.read()
            note = "AnyDoc 0.2.5"
            if is_pdf:
                md, n = dehyphenate(md)
                note += f"; line-end hyphenations rejoined: {n}"
            return 0, md, note
        if r.returncode == 3 and is_pdf:
            if not PDFTOTEXT:
                return 3, None, f"{err} -- pdftotext is missing (brew install poppler)"
            pages, total = flagged_pages(err)
            words = [page_words(src, p) for p in pages]
            if words and sorted(words)[len(words) // 2] >= MIN_WORDS:
                t = subprocess.run([PDFTOTEXT, "-enc", "UTF-8", src, "-"], capture_output=True, text=True)
                if t.returncode == 0 and t.stdout.strip():
                    thin = [p for p, w in zip(pages, words) if w < MIN_WORDS]
                    head = ("<!-- Plain text from pdftotext (poppler): AnyDoc refused this PDF "
                            f"({len(pages)} of {total} pages flagged as needing OCR, yet they contain text). "
                            "No Markdown headings or tables."
                            + (f" Pages with little text, possibly images only: {thin}." if thin else "")
                            + " -->\n\n")
                    return 0, head + t.stdout, f"AnyDoc refused ({err}); text extracted with pdftotext"
            return 3, None, (f"{err} -- the flagged pages hold no extractable text (words per page: {words}): "
                             "an OCR is needed")
        if is_pdf and PDFTOTEXT:   # AnyDoc also refuses damaged or restricted PDFs that pdftotext reads (test of 19/12)
            t = subprocess.run([PDFTOTEXT, "-enc", "UTF-8", src, "-"], capture_output=True, text=True)
            if t.returncode == 0 and len(t.stdout.split()) >= MIN_WORDS:
                head = ("<!-- Plain text from pdftotext (poppler): AnyDoc could not read this PDF "
                        f"({err[:150]}). No Markdown headings or tables. -->\n\n")
                return 0, head + t.stdout, f"AnyDoc failed ({err[:120]}); text extracted with pdftotext"
        return (r.returncode if r.returncode in (1, 2, 3) else 1), None, err or f"anydoc exited with code {r.returncode}"


# ---------------------------------------------------------------- PDF check, password, emergency salvage (19/12/2026)
def ask_password(name, wrong):
    """Password dialog on this Mac. The password goes straight to repair_pdf.py on stdin: never printed or logged."""
    if sys.platform != "darwin" or os.environ.get("CONVERT_NO_DIALOG"):
        return None

    def q(s):
        return s.replace("\\", "\\\\").replace('"', '\\"')
    msg = (f"The PDF “{name}” is password-protected." + (" The password was not right: please try again." if wrong else "")
           + " The password stays on this Mac.")
    script = (f'set r to display dialog "{q(msg)}" default answer "" with hidden answer with title "convert.py" '
              'buttons {"Cancel", "OK"} default button "OK" cancel button "Cancel" giving up after 300\n'
              'if gave up of r then return ""\n'
              'return text returned of r')
    try:
        r = subprocess.run(["osascript", "-"], input=script, capture_output=True, text=True, timeout=330)
    except (OSError, subprocess.TimeoutExpired):
        return None
    pw = r.stdout.rstrip("\r\n") if r.returncode == 0 else ""
    return pw or None


def preflight(src, copy, name):
    """Check one PDF with repair_pdf.py; ask for the opening password when needed (3 tries). Never touches src."""
    if not os.path.exists(VENV_PY):
        return {"status": "intact"}
    pw, rec = "", {"status": "intact"}
    for attempt in range(4):
        r = subprocess.run([VENV_PY, REPAIR, src, copy], input=pw, capture_output=True, text=True)
        try:
            rec = json.loads(r.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"status": "intact", "error": (r.stderr.strip().splitlines() or [""])[-1][:200]}
        if rec.get("status") not in ("password", "wrong_password") or attempt == 3:
            break
        pw = ask_password(name, rec["status"] == "wrong_password")
        if pw is None:
            break
    return rec


def salvage_pdf(path):
    """Emergency text from a PDF that no program opens. Returns (markdown or None, note)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from salvage_pdf import salvage
    with open(path, "rb") as f:
        data = f.read()
    truncated = b"%%EOF" not in data[-2048:]
    why = "the file seems truncated (interrupted download?)" if truncated else "the file is corrupt"
    text, q = salvage(data)
    if not q["ok"]:
        return None, f"no program can open this PDF: {why}; no readable text could be salvaged. Download it again."
    head = (f"<!-- DAMAGED PDF: no program can open it ({why}). This is raw text salvaged from the page streams "
            f"that survived (about {q['words']} words): no headings or tables, the order may jump, some words are "
            "split and part of the document is missing. Download the file again or get an intact copy. -->\n\n")
    return head + text, f"damaged PDF ({why}); emergency salvage: about {q['words']} words, partial (exit code 4)"


# ---------------------------------------------------------------- Docling (default for PDFs and images)
FIGURE_APPENDIX = "\n\n---\n\n## Text inside the figures (automatic extraction)"   # written by docling_md.py
SOFT_HYPHEN = re.compile("\u00ad[ \t]*(?:\r?\n[ \t]*)?")
GE_SPLIT = re.compile(r"(?:&gt;|>)\\?_(?=\s*\d)")
LE_SPLIT = re.compile(r"(?:&lt;|<)\\?_(?=\s*\d)")


def repair(md):
    """Two text-layer defects that Docling copies into the Markdown (comparison of 19/12/2026):
    a soft hyphen at a line break followed by a space ('herit\\xad able' -> 'heritable'; Wiley and
    Oxford University Press PDFs), and '>_' / '<_' drawn instead of >= / <= before a number (OUP PDFs).
    On the 29 test documents it raised the 4-gram recall in 6 documents and lowered it in none."""
    n_soft = md.count("\u00ad")
    md = SOFT_HYPHEN.sub("", md)
    md, n_ge = GE_SPLIT.subn("≥", md)
    md, n_le = LE_SPLIT.subn("≤", md)
    return md, n_soft, n_ge + n_le


def words_per_page(pdf):
    """Words of the text layer, page by page (pdftotext ends every page with a form feed)."""
    if not PDFTOTEXT:
        return None
    r = subprocess.run([PDFTOTEXT, "-enc", "UTF-8", pdf, "-"], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    pages = r.stdout.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return [len(p.split()) for p in pages]


def choose_ocr(pdf):
    """off for born-digital PDFs; auto (bitmap areas) when more than 20% of the pages have no text layer;
    force (every page) when at least half of them have none. Returns (mode, pages without text, number of pages)."""
    wpp = words_per_page(pdf)
    if not wpp:
        return "off", [], None
    thin = [i + 1 for i, w in enumerate(wpp) if w < THIN_WORDS]
    share = len(thin) / len(wpp)
    return ("force" if share >= 0.5 else "auto" if share > 0.2 else "off"), thin, len(wpp)


def page_list(pages, total=None):
    """[1, 2, 3, 7] -> '1-3, 7'; every page of the document -> 'all 40'."""
    if total and total > 1 and len(pages) == total:
        return f"all {total}"
    out, start, prev = [], None, None
    for p in list(pages) + [None]:
        if start is not None and (p is None or p != prev + 1):
            out.append(f"{start}-{prev}" if prev > start else str(start))
            start = None
        if p is not None:
            start = p if start is None else start
            prev = p
    return ", ".join(out)


def run_docling(pairs, ocr, figures=True, per_page=False):
    """Convert (src, dst) pairs in one Docling process (models loaded once). Returns {src: record}.
    per_page: also dst.pages.json, the Markdown page by page (second-OCR check of MinerU's text)."""
    if not pairs:
        return {}
    if not os.path.exists(VENV_PY):
        return {s: {"ok": False, "err": f"Docling is not installed ({VENV_PY} missing)"} for s, _ in pairs}
    cmd = ([VENV_PY, HELPER] + ([] if figures else ["--no-figure-text"]) + (["--per-page"] if per_page else [])
           + ["--ocr", ocr])
    for s, d in pairs:
        cmd += [s, d]
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = {}
    for line in r.stdout.splitlines():
        try:
            rec = json.loads(line)
            out[rec["in"]] = rec
        except (ValueError, KeyError):
            pass
    last = (r.stderr.strip().splitlines() or [f"docling_md exited with code {r.returncode}"])[-1][:300]
    for s, _ in pairs:
        out.setdefault(s, {"ok": False, "err": last})
    return out


# ---------------------------------------------------------------- MinerU (scans and images; OCR comparison, 19/12/2026 night)
MINERU = "MinerU 4.4.6"
MINERU_KIT = os.path.join(SKILL, ".venv-mineru", "bin", "mineru-kit")
POST = os.path.join(SKILL, "scripts", "mineru_post.py")
MINERU_IMAGES = {".png", ".jpg", ".jpeg"}
MINERU_ENV = {"MINERU_TELEMETRY_DISABLED": "1",   # no usage statistics
              "MINERU_MODEL_SOURCE": "local",      # models only from ~/.mineru/models: never a download
              "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1"}
B64_IMG = re.compile(r"!\[[^\]]*\]\(data:image/[a-zA-Z]+;base64,[A-Za-z0-9+/=\s]+\)")


def run_mineru(items, tmpdir):
    """OCR of whole documents with MinerU, one process for all of them (models loaded once): --ocr-mode ocr,
    standard tier, never --remote (that would upload the documents to mineru.net). items: [(key, path)].
    Returns ({key: (markdown path or None, error)}, seconds)."""
    if not items:
        return {}, 0.0
    if not os.path.exists(MINERU_KIT):
        return {k: (None, "MinerU is not installed (.venv-mineru missing in the skill folder)") for k, _ in items}, 0.0
    ind, outd = os.path.join(tmpdir, "mineru_in"), os.path.join(tmpdir, "mineru_out")
    os.makedirs(ind, exist_ok=True)
    os.makedirs(outd, exist_ok=True)
    paths = []
    for k, p in items:   # short names: no clash between same-named files from different folders
        q = os.path.join(ind, k + os.path.splitext(p)[1].lower())
        try:
            os.symlink(os.path.abspath(p), q)
        except OSError:
            shutil.copyfile(p, q)
        paths.append(q)
    t = time.perf_counter()
    try:
        r = subprocess.run([MINERU_KIT, "parse", *paths, "-o", outd, "--ocr-mode", "ocr", "--tier", "standard"],
                           capture_output=True, text=True, env=dict(os.environ, **MINERU_ENV))
        lines = [ln for ln in (r.stderr or "").splitlines() if ln.strip()]
        last = (lines or [f"mineru-kit exited with code {r.returncode}"])[-1][:300]
    except OSError as e:
        last = f"{type(e).__name__}: {e}"[:300]
    secs = time.perf_counter() - t
    out = {}
    for k, _ in items:
        md = os.path.join(outd, k + ".md")
        out[k] = (md, None) if os.path.exists(md) and os.path.getsize(md) > 0 else (None, last)
    return out, secs


def mineru_post(md_in, work, dst, save_images, figure_text):
    """Figures out of MinerU's Markdown (saved beside the output, or replaced by a comment) and the text inside
    them read with RapidOCR (scripts/mineru_post.py, skill's .venv). Returns stats or None if that step failed,
    in which case the base64 images are dropped here so the Markdown stays small."""
    cmd = [VENV_PY, POST, md_in, work] + ([] if figure_text else ["--no-figure-text"])
    if dst and save_images:
        stem = os.path.splitext(os.path.basename(dst))[0]
        cmd += ["--images", os.path.join(os.path.dirname(os.path.abspath(dst)), stem + "_figure"),
                "--link", stem + "_figure"]
    else:
        cmd.append("--no-images")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(work):
            return json.loads(r.stdout.strip().splitlines()[-1])
    except (OSError, ValueError, IndexError):
        pass
    with open(md_in, encoding="utf-8") as f:
        md = f.read()
    n = [0]

    def rep(_m):
        n[0] += 1
        return f"<!-- figure {n[0]}: image left out (figure step failed) -->"
    with open(work, "w", encoding="utf-8") as f:
        f.write(B64_IMG.sub(rep, md))
    return None


# Second, independent OCR of every scan (Docling + RapidOCR): in the comparison MinerU skipped the first question of
# a checklist (family history of sudden death, COCIS 2023 p. 27) that RapidOCR had read, while RapidOCR dropped
# lines that MinerU kept. Passages of the second reading that are missing from MinerU's text are listed at the end.
TOK = re.compile(r"[^\W_]+")
TAG = re.compile(r"</?[A-Za-z][^<>]*>")        # real HTML tags only: '<0.05' is text
LATEX_CMD = re.compile(r"\\[A-Za-z]+")


def _toks(s):
    """Lower-case words of Markdown, HTML tables or MinerU's inline LaTeX ('$VO_{2}$' -> 'vo2'), with line-end
    hyphenations rejoined ('rec- reational' -> 'recreational')."""
    s = LATEX_CMD.sub(" ", html.unescape(TAG.sub(" ", s)))
    s = re.sub(r"[_^]\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"[_^](\w)", r"\1", s).replace("$", " ").replace("{", " ").replace("}", " ")
    s = re.sub(r"(?<=[^\W\d_])- (?=[^\W\d_])", "", s)
    return TOK.findall(s.lower())


def _near_forms(t):
    """t and t with one letter dropped (words of 4+ letters): two words match if they share one of these forms,
    so a single misread, missing or extra letter in either OCR does not count as a difference."""
    return {t} | {t[:i] + t[i + 1:] for i in range(len(t))} if len(t) >= 4 else {t}


def second_reading(primary, pages, min_words=6, share=0.5, words=0.8):
    """[(page, passage)] of the second OCR that are missing from the primary text: more than half of the passage's
    word triples are absent (misreadings tolerated) and so are more than a fifth of its words of 4+ letters (a table
    read in another order keeps its words). A passage found on two or more pages (running head, footer) is left out.
    On the 66 test pages it flagged 5 passages: the skipped checklist question, 2 running heads, 1 copyright line
    and 1 keyword line."""
    pt = _toks(primary)
    p3 = {tuple(pt[i:i + 3]) for i in range(len(pt) - 2)}
    forms = {}
    for t in set(pt):
        for f in _near_forms(t):
            forms.setdefault(f, set()).add(t)

    def near(t):
        c = set()
        for f in _near_forms(t):
            c |= forms.get(f, set())
        return c

    found, on_pages = [], {}
    for page in sorted(pages, key=int):
        for line in pages[page].splitlines():
            for part in (line.split("|") if line.lstrip().startswith("|") else [line]):
                part = part.strip().lstrip("#").strip()
                t = _toks(part)
                if len(t) < min_words:
                    continue
                grams = [tuple(t[i:i + 3]) for i in range(len(t) - 2)]
                hit = sum(1 for g in grams if g in p3)
                for a, b, c in (g for g in grams if g not in p3):
                    if hit >= share * len(grams):
                        break
                    na, nb, nc = near(a) or {a}, near(b) or {b}, near(c) or {c}
                    if len(na) * len(nb) * len(nc) <= 400 and any(x in p3 for x in itertools.product(na, nb, nc)):
                        hit += 1
                content = [w for w in t if len(w) >= 4 and not w.isdigit()]
                if hit < share * len(grams) and not (content and sum(1 for w in content if near(w)) >= words * len(content)):
                    key = " ".join(t)
                    if key not in on_pages:
                        on_pages[key] = set()
                        found.append((int(page), " ".join(part.split()), key))
                    on_pages[key].add(page)
    return [(p, s) for p, s, k in found if len(on_pages[k]) < 2]


def missing_section(found):
    """Markdown section listing the passages of the second reading missing from MinerU's text."""
    items = "\n".join(f"- page {p}: " + (("\\" + s) if s[:1] in "#>-+*|" else s) for p, s in found[:300])
    more = f"\n- ... and {len(found) - 300} more" if len(found) > 300 else ""
    return ("\n\n---\n\n## Text that may be missing above (second OCR check)\n\n"
            "<!-- A second, independent OCR on this Mac (Docling + RapidOCR) read these passages, but they are not in "
            "the text above: MinerU may have skipped them (in the test it dropped one table row) or the second OCR "
            "may have misread something. Check each one on the page given. -->\n\n" + items + more + "\n")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Document -> Markdown on this Mac: Docling for born-digital PDFs, "
                                             "MinerU for scans and images (local OCR), AnyDoc for the other formats.")
    ap.add_argument("documents", nargs="+")
    ap.add_argument("-o", "--output", help="one document: write the Markdown here instead of stdout")
    ap.add_argument("--outdir", help="several documents: write DIR/<name>.md for each")
    ap.add_argument("--ocr", choices=["auto", "off", "force"],
                    help="PDF OCR mode (default: chosen per document): off text layer, auto Docling+RapidOCR on the "
                         "image areas, force OCR of every page with MinerU")
    ap.add_argument("--level", choices=["fast", "accurate", "maximum"],
                    help="pages read by OCR: fast Docling+RapidOCR (about 5 s per page), accurate MinerU with a "
                         "second reading (about 30 s per page, the default), maximum four readings compared word by "
                         "word with a control sheet (about 1.5-2 min per page)")
    ap.add_argument("--mode", choices=["fix", "flag"], default="flag",
                    help="maximum level: fix adds the missing passages and accents seen by two readings (numbers "
                         "never changed); flag (default) only marks them with ⚠N")
    ap.add_argument("--analyze", action="store_true",
                    help="print one JSON line per document (pages to read by OCR, seconds each level would take) and "
                         "exit without converting")
    ap.add_argument("--keep-readings", action="store_true",
                    help="maximum level: keep the four readings beside the Markdown (OUTPUT_readings/)")
    ap.add_argument("--fast", action="store_true",
                    help="same as --level fast: born-digital PDFs with the AnyDoc chain, scans with "
                         "Docling+RapidOCR instead of MinerU")
    ap.add_argument("--no-figure-text", action="store_true",
                    help="leave out the words read inside figures (flowcharts, charts)")
    ap.add_argument("--no-images", action="store_true",
                    help="scans and images: do not save the figures beside the Markdown")
    ap.add_argument("--no-check", action="store_true",
                    help="scans and images: skip the second OCR (Docling + RapidOCR) that looks for passages MinerU "
                         "skipped (about 5 s per page less)")
    a = ap.parse_args()
    if a.fast and a.level not in (None, "fast"):
        log("use either --fast or --level")
        return 2
    a.level = a.level or ("fast" if a.fast else "accurate")
    a.fast = a.level == "fast"
    if a.analyze:
        tmpdir = tempfile.mkdtemp(prefix="convert-")
        try:
            return analyse(a, tmpdir)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
    if a.output and a.outdir or (len(a.documents) > 1 and not a.outdir):
        log("use -o with one document, --outdir with several")
        return 2
    if a.outdir:
        os.makedirs(a.outdir, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="convert-")   # private (0700); holds decrypted copies: always removed
    try:
        return convert_all(a, tmpdir)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


PREFLIGHT_NOTE = {"unlocked": "copy/print restrictions removed (on a copy)",
                  "rebuilt": "damaged internal structure rebuilt (on a copy)",
                  "decrypted": "opened with its password (decrypted copy, deleted at the end)"}


LEVEL_LABELS = {"fast": "fast level: Docling + RapidOCR",
              "accurate": "accurate level: MinerU with a second check reading",
              "maximum": "maximum level: four readings compared, control sheet at the top of the document"}
OCR_ENGINE = {"fast": "docling", "accurate": "mineru", "maximum": "maximum"}
RANK = {0: 0, 5: 1, 4: 2}   # a joined document takes the worst outcome of its stretches


def to_png(src, out):
    """HEIC/HEIF, TIFF, BMP or WEBP image -> PNG with sips (macOS), so that every reader opens it. out or None."""
    sips = shutil.which("sips") or ("/usr/bin/sips" if os.path.exists("/usr/bin/sips") else None)
    if not sips:
        return None
    r = subprocess.run([sips, "-s", "format", "png", src, "--out", out], capture_output=True, text=True)
    return out if r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 0 else None


def stretch_label(numbers):
    return ("Page " if len(numbers) == 1 else "Pages ") + page_list(numbers)


def split_pages(pdf, level, name):
    """Stretches of consecutive pages [("text"|"ocr", [n, ...])] and whether a page is a scan carrying the
    scanner's OCR layer; (None, False) when the pages cannot be checked."""
    try:
        page_info = pages.classify(pdf)
    except (RuntimeError, OSError, ValueError) as e:
        log(f"{name}: page check failed ({str(e)[:150]}); converted as a whole")
        return None, False
    return pages.stretches(page_info, level) or None, any(p.kind == "scan_ocr" for p in page_info)


def make_stretches(i, pdf, stretches, dst, level, tmpdir, name):
    """One job per stretch of a PDF with both kinds of pages; [] if a page extraction fails."""
    subs, stem = [], (os.path.splitext(dst)[0] if dst else None)
    for k, (stretch_kind, numbers) in enumerate(stretches):
        path = os.path.join(tmpdir, f"{i}_{k}.pdf")
        try:
            pages.extract(pdf, numbers, path)
        except RuntimeError as e:
            log(f"{name}: page extraction failed ({str(e)[:150]}); converted as a whole")
            return []
        subs.append(dict(src=path, dsrc=path, alt=None, state="intact", dst=None,
                         work=os.path.join(tmpdir, f"{i}_{k}.md"), kind="pdf",
                         ocr="off" if stretch_kind == "text" else "force", thin=[], pages=len(numbers),
                         engine="docling" if stretch_kind == "text" else OCR_ENGINE[level], parent=i, numbers=numbers,
                         stretch_kind=stretch_kind, figdst=f"{stem}_p{page_list(numbers)}.md" if stem else None))
    return subs


def analyse(a, tmpdir):
    """--analyze: one JSON line per document with the pages to read by OCR, the pages with a usable text layer,
    the scans carrying the scanner's OCR layer and the seconds each level would take. Never asks for a password."""
    os.environ["CONVERT_NO_DIALOG"] = "1"
    code = 0
    for i, src in enumerate(a.documents):
        out = {"file": os.path.basename(src)}
        if not os.path.isfile(src):
            out["error"] = "file not found"
            print(json.dumps(out, ensure_ascii=False))
            code = 2
            continue
        with open(src, "rb") as f:
            is_pdf = f.read(5) == b"%PDF-"
        ext = os.path.splitext(src)[1].lower()
        ocr, existing, text, total, locked = [], [], [], None, False
        if is_pdf:
            kind = "pdf"
            pre = preflight(src, os.path.join(tmpdir, f"{i}.pdf"), out["file"])
            locked = pre.get("status") in ("password", "wrong_password")
            if not locked:
                try:
                    page_info = pages.classify(pre.get("copy") or src)
                    total = len(page_info)
                    ocr = [p.n for p in page_info if p.kind == "scan"]
                    existing = [p.n for p in page_info if p.kind == "scan_ocr"]
                    text = [p.n for p in page_info if p.kind == "text"]
                except (RuntimeError, OSError, ValueError) as e:
                    out["error"] = str(e)[:200]
        elif ext in IMAGE_EXT:
            kind, total, ocr = "image", 1, [1]
        else:
            kind = "other"
        read = len(ocr) + len(existing)
        out.update(kind=kind, protected=locked, pages=total, ocr_pages=ocr, text_pages=text,
                   existing_ocr_pages=existing,
                   estimate_seconds={"fast": 5 * len(ocr), "accurate": 45 + 30 * read if read else 0,
                                  "maximum": 45 + 100 * read if read else 0})
        print(json.dumps(out, ensure_ascii=False))
    return code


def convert_all(a, tmpdir):
    jobs, codes = [], set()
    for i, src in enumerate(a.documents):
        name = os.path.basename(src)
        if not os.path.isfile(src):
            log(f"file not found: {src}")
            codes.add(2)
            continue
        with open(src, "rb") as f:
            is_pdf = f.read(5) == b"%PDF-"
        ext = os.path.splitext(src)[1].lower()
        kind = "pdf" if is_pdf else "image" if ext in IMAGE_EXT else "other"
        dst = (os.path.join(a.outdir, os.path.splitext(name)[0] + ".md") if a.outdir
               else a.output or None)
        work = os.path.join(tmpdir, f"{i}.md")   # Docling writes here first
        pre = preflight(src, os.path.join(tmpdir, f"{i}.pdf"), name) if kind == "pdf" else {}
        state, alt = pre.get("status", "intact"), pre.get("copy")
        if state in ("password", "wrong_password"):
            log(f"{name}: PDF protected by an opening password, not converted"
                + (" (the password typed was wrong 3 times)" if state == "wrong_password" else " (no password given)")
                + ". Run again and type it in the dialog on the Mac, or remove the protection.")
            codes.add(1)
            continue
        dsrc = alt if state == "decrypted" and alt else src   # Docling reads restricted or damaged originals itself
        ocr, thin, pages, engine, extra = "off", [], None, "anydoc", {}
        if kind == "pdf":
            ocr, thin, pages = choose_ocr(dsrc)
            ocr = a.ocr or ocr
            engine = ("mineru" if ocr == "force" and not a.fast
                      else "anydoc" if a.fast and ocr == "off" else "docling")
            if a.ocr:   # explicit OCR mode, as before; force at the maximum level reads every page with four readers
                engine = "maximum" if ocr == "force" and a.level == "maximum" else engine
            else:       # page check: no page to read by OCR -> exactly as before
                stretches, scanner = split_pages(alt or dsrc, a.level, name)
                if stretches and all(g == "ocr" for g, _ in stretches):
                    ocr, engine = "force", OCR_ENGINE[a.level]
                elif stretches and len(stretches) > 1:
                    subs = make_stretches(i, alt or dsrc, stretches, dst, a.level, tmpdir, name)
                    if subs:
                        jobs.extend(subs)
                        engine, extra = "mixed", {"idx": i}
                elif scanner and engine == "anydoc":   # fast level: the scanner's OCR layer is kept and read by
                    engine = "docling"                 # Docling, as in the text stretches; AnyDoc refuses such pages
        elif kind == "image":
            if ext in PNG_ALWAYS or (ext in PNG_UNLESS_FAST and not a.fast):
                png = to_png(src, os.path.join(tmpdir, f"{i}.png"))
                if png:
                    dsrc, ext, extra = png, ".png", {"png": True}
                elif ext in PNG_ALWAYS:
                    log(f"{name}: {ext} images are read after a conversion to PNG with sips (macOS), which failed or "
                        "is missing: not converted")
                    codes.add(1)
                    continue
            ocr = a.ocr if a.ocr in ("auto", "force") else "auto"
            engine = ("maximum" if a.level == "maximum"
                      else "mineru" if ext in MINERU_IMAGES and not a.fast else "docling")
        jobs.append(dict(src=src, dsrc=dsrc, alt=alt, state=state, dst=dst, work=work, kind=kind, ocr=ocr,
                         thin=thin, pages=pages, engine=engine, **extra))

    # Scans and images. First the second, independent reading (Docling + RapidOCR on every page, fast): it checks
    # MinerU's text for skipped passages and is ready as the fallback if MinerU fails. Then MinerU (models loaded once).
    mj = [j for j in jobs if j["engine"] == "mineru"]
    if mj and not a.no_check:
        sec = run_docling([(j["dsrc"], j["work"] + ".2.md") for j in mj], "force", figures=not a.no_figure_text,
                          per_page=True)
        for j in mj:
            if (sec.get(j["dsrc"]) or {}).get("ok"):
                j["second"] = sec[j["dsrc"]]
    res, msecs = run_mineru([(str(k), j["alt"] or j["dsrc"]) for k, j in enumerate(mj)], tmpdir)   # repaired copy if any
    for k, j in enumerate(mj):
        md, err = res.get(str(k), (None, "not run"))
        if md:
            j["mineru"] = {"stats": mineru_post(md, j["work"], j.get("figdst", j["dst"]), not a.no_images,
                                                not a.no_figure_text),
                           "seconds": round(msecs / len(mj), 1), "batch": len(mj)}
            if j.get("second"):
                try:
                    with open(j["work"] + ".2.md.pages.json", encoding="utf-8") as f:
                        pages2 = json.load(f)
                    with open(j["work"], encoding="utf-8") as f:
                        j["missing"] = second_reading(f.read(), pages2)
                    if j.get("numbers"):   # a stretch: its page 1 is page numbers[0] of the document
                        j["missing"] = [(j["numbers"][p - 1] if 0 < p <= len(j["numbers"]) else p, t)
                                        for p, t in j["missing"]]
                except (OSError, ValueError) as e:
                    j["second_err"] = f"{type(e).__name__}: {e}"[:150]
        else:   # fallback: Docling with RapidOCR on every page (already done above when the check ran)
            j["mineru_err"] = err or "no output"
            j["engine"], j["ocr"] = "docling", ("force" if j["kind"] == "pdf" else "auto")
            if j.get("second"):
                j["docling"], j["work"] = j["second"], j["work"] + ".2.md"
            log(f"{os.path.basename(j['src'])}: {MINERU} failed ({j['mineru_err'][:200]}); "
                f"falling back to {DOCLING} with RapidOCR.")

    # Maximum level: four readers one after the other for each document or stretch (scripts/maximum.py); the
    # stretches of one document keep one numbering of the marks
    mx = [j for j in jobs if j["engine"] == "maximum"]
    if mx:
        import maximum
        first = {}
        for k, j in enumerate(mx):
            key = j.get("parent", f"doc{k}")
            work = os.path.join(tmpdir, f"maximum_{k}")
            os.makedirs(work, exist_ok=True)
            try:
                md, info = maximum.read(j["alt"] or j["dsrc"], j.get("figdst", j["dst"]), work, mode=a.mode,
                                         keep_readings=a.keep_readings, figure=not a.no_images,
                                         pages=j.get("numbers"), first_mark=first.get(key, 1),
                                         figure_text=not a.no_figure_text)
                j["maximum"] = {"md": md, "info": info}
                first[key] = first.get(key, 1) + info["marks"]
            except maximum.ReadingFailed as e:
                j["maximum_err"] = str(getattr(e, "reason", e))[:200]

    # Docling: one process per OCR mode, so the models are loaded once per group
    for mode in ("off", "auto", "force"):
        group = [j for j in jobs if j["engine"] == "docling" and j["ocr"] == mode and not j.get("docling")]
        res = run_docling([(j["dsrc"], j["work"]) for j in group], mode, figures=not a.no_figure_text)
        for j in group:
            j["docling"] = res.get(j["dsrc"])
            if not (j["docling"] or {}).get("ok") and j["alt"] and j["alt"] != j["dsrc"]:   # retry on the repaired copy
                again = run_docling([(j["alt"], j["work"])], mode, figures=not a.no_figure_text).get(j["alt"])
                if again and again.get("ok"):
                    j["docling"] = again

    done = {}
    for j in jobs:
        if j.get("parent") is not None:   # a stretch: kept for its document, joined below
            done.setdefault(j["parent"], []).append((j, produce(j, a)))
            continue
        name = os.path.basename(j["src"])
        code, md, note = assemble(done.get(j["idx"], []), a) if j["engine"] == "mixed" else produce(j, a)
        if j["kind"] == "pdf" and j["state"] in PREFLIGHT_NOTE:
            note += f"; PDF check: {PREFLIGHT_NOTE[j['state']]}"
        if code in (0, 4, 5):
            if j["dst"]:
                with open(j["dst"], "w", encoding="utf-8") as f:
                    f.write(md)
            else:
                sys.stdout.write(md)
        if code != 0:
            codes.add(code)
        log(f"{name}: {note}")
    return (1 if 1 in codes else 3 if 3 in codes else 2 if 2 in codes else 4 if 4 in codes
            else 5 if 5 in codes else 0)


def produce(j, a):
    """(exit code, Markdown or None, note) of one document or stretch."""
    rec, md, code = j.get("docling"), None, 0
    if j.get("maximum") or j.get("maximum_err"):
        if j.get("maximum_err"):
            return 3, None, f"maximum level failed: no OCR reading succeeded ({j['maximum_err']})"
        info = j["maximum"]["info"]
        note = (f"maximum level ({a.mode}): guide text {info['guide']}, {info['marks']} mark(s), "
                f"{info['additions']} passage(s) added, {info['corrections']} accent fix(es) "
                f"{'applied' if a.mode == 'fix' else 'proposed'}, {info['figures']} figure text(s) compared, "
                f"{info['seconds']} s")
        if info["failed"]:
            note += f"; reading(s) that failed: {', '.join(info['failed'])}"
        if j.get("png"):
            note += "; image converted to PNG with sips"
        return (5 if info["failed"] else 0), j["maximum"]["md"], note
    if j.get("mineru"):
        with open(j["work"], encoding="utf-8") as f:
            md = f.read()
        st = j["mineru"]["stats"]
        nfig, ntxt = (st or {}).get("figures", 0), (st or {}).get("figures_with_text", 0)
        fdst = j.get("figdst", j["dst"])
        figdir = os.path.splitext(os.path.basename(fdst))[0] + "_figure/" if fdst else ""
        saved = bool(st) and nfig and figdir and not a.no_images
        figs = ((f"{nfig} figure(s) saved in {figdir}" if saved else f"{nfig} figure(s), images not saved")
                if nfig else "No figures found")
        miss = j.get("missing")
        check = ("" if miss is None else
                 f" A second OCR (Docling + RapidOCR) found {len(miss)} passage(s) that may be missing here: they are "
                 "listed at the end." if miss else " A second OCR (Docling + RapidOCR) found nothing missing.")
        md = (f"<!-- Scanned document, read by OCR on this Mac with {MINERU} (every page: layout and OCR models "
              "plus the MinerU2.5-Pro 1.2B vision-language model; nothing left the Mac). " + figs
              + (f"; the text inside {ntxt} of them was read with RapidOCR and is quoted under each one" if ntxt else "")
              + "." + check + " Check numbers, doses and symbols against the original. -->\n\n" + md
              + (missing_section(miss) if miss and j.get("parent") is None else ""))
        note = (f"{MINERU} (OCR of every page)" + (f", {j['pages']} pages" if j.get("pages") else "")
                + f", about {j['mineru']['seconds']} s"
                + (f" (average of a batch of {j['mineru']['batch']})" if j["mineru"]["batch"] > 1 else "") + f"; {figs}")
        if st is None:
            note += "; the figure step failed: images left out"
        elif st.get("remark"):
            note += f"; {st['remark']}"
        if miss is not None:
            note += (f"; second OCR check: {len(miss)} passage(s) possibly missing, listed at the end" if miss
                     else "; second OCR check: nothing missing")
        elif not a.no_check:
            note += "; second OCR check not done (" + (j.get("second_err") or "Docling + RapidOCR failed") + ")"
    elif rec and rec.get("ok"):
        with open(j["work"], encoding="utf-8") as f:
            body, sep, figtext = f.read().partition(FIGURE_APPENDIX)
        body, n_soft, n_sym = repair(body)
        body, n_hyph = dehyphenate(body)   # hard hyphens at line ends inside table cells (ESC 2020 PDF)
        md = body + (sep + repair(figtext)[0] if sep else "")
        how = "no OCR" if j["ocr"] == "off" else f"OCR {j['ocr']} with RapidOCR"
        note = f"{DOCLING} ({how}), {rec.get('pages')} pages, {rec.get('seconds')} s"
        if n_soft or n_sym or n_hyph:
            note += f"; repaired: {n_soft} soft hyphens, {n_sym} >=/<= signs, {n_hyph} line-end hyphenations"
        tws = rec.get("table_warnings") or []
        if tws:   # Docling dropped cells of a table, or kept a large table as one cell
            note += f"; {len(tws)} table warning(s): check those tables on the PDF"
            md = ("<!-- Docling table warnings (some cells or the row structure of a table were lost): "
                  + " | ".join(tws[:6]) + (" | ..." if len(tws) > 6 else "")
                  + ". Check these tables on the PDF page. -->\n\n" + md)
        if j["ocr"] != "off":
            where = f" (pages without a text layer: {page_list(j['thin'], j.get('pages'))})" if j["thin"] else ""
            why = (f" {MINERU} failed on this scan ({j['mineru_err'][:150]}), so the faster and less accurate "
                   "Docling + RapidOCR was used." if j.get("mineru_err") else "")
            md = (f"<!-- Text read by OCR on this Mac with RapidOCR{where}.{why} Check numbers and symbols "
                  "against the original. -->\n\n" + md)
            if j.get("mineru_err"):
                note += f"; {MINERU} failed ({j['mineru_err'][:120]})"
        elif j["thin"]:
            note += (f"; pages without a text layer (figures or scans) not read: {j['thin']} "
                     "-- rerun with --ocr auto to read them")
    elif j["kind"] == "image":
        err = rec.get("err") if rec else "not converted"
        code, note = (3 if "not installed" in str(err) else 1), f"Docling could not read the image: {err}"
    else:
        name = os.path.basename(j["src"])
        err = str(rec.get("err")) if rec else ""
        fix = (" Docling's models are missing on this Mac: run the skill's install.command again."
               if "LocalEntryNotFound" in err or "cached snapshot" in err else "")
        if rec:
            log(f"{name}: {DOCLING} failed ({err[:200]}); falling back to AnyDoc.{fix}")
        code, md, note = anydoc_chain(j["alt"] or j["src"], j["kind"] == "pdf")
        if code == 0 and rec:
            md = (f"<!-- {DOCLING} failed on this PDF ({err[:150]}); converted with the AnyDoc chain instead."
                  f"{fix} -->\n\n" + md)
        if code != 0 and j["kind"] == "pdf":   # nothing opens it: emergency salvage of the surviving text
            smd, snote = salvage_pdf(j["src"])
            if smd:
                code, md, note = 4, smd, snote
            else:
                note = f"{note}; {snote}"
    if j.get("png") and md is not None:
        note += "; image converted to PNG with sips"
    return code, md, note


def assemble(subs, a):
    """Join the stretches of a PDF with both kinds of pages, in page order: the control sheets of the maximum level
    first, an HTML comment before each stretch, the passages the second OCR found missing at the end."""
    heads, parts, missing, notes, worst = [], [], [], [], 0
    for s, (code, md, note) in subs:
        lab = stretch_label(s["numbers"])
        notes.append(f"{lab.lower()}: {note}")
        if code in (0, 4, 5) and md:
            if s.get("maximum"):
                head = s["maximum"]["info"]["head"]
                heads.append(head)
                md = md[len(head):]
            how = ("PDF text layer, converted without OCR" if s["stretch_kind"] == "text" else
                   "no usable text layer, read by OCR "
                   f"({LEVEL_LABELS[a.level]})")
            parts.append(f"<!-- {lab}: {how}. -->\n\n" + md.strip("\n"))
            missing += s.get("missing") or []
            worst = max(worst, code, key=RANK.get)
        else:
            parts.append(f"<!-- {lab}: conversion failed ({note[:150]}); check against the original. -->")
            worst = 4
    md = "".join(heads) + pages.merge(parts) + (missing_section(sorted(missing)) if missing else "")
    n_pages = sum(len(s["numbers"]) for s, _ in subs)
    return worst, md, f"PDF of {n_pages} pages converted in {len(subs)} stretches by page type: " + "; ".join(notes)


if __name__ == "__main__":
    sys.exit(main())
