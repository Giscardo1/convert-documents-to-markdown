"""Maximum level for one stretch of pages to read by OCR (a PDF or an image): four readings one after the other,
cautious reconciliation (reconcile), text inside the figures from three readings (figure), control sheet at the top
(control_sheet). Standard library only (Python 3.9); the engines run in their own environments (readers)."""
import os
import re
import time

import figure as figure_mod
import readers
from readers import ReadingFailed
from pages import merge
from reconcile import reconcile
from control_sheet import GUIDE_ORDER as GUIDE   # guide text: MinerU, else LightOnOCR-2, else Docling + RapidOCR
from control_sheet import NAMES, control_sheet

FIGURE_TEXT_RE = re.compile(r"\n\n> \*Text inside figure \d+[^\n]*(?:\n>[^\n]*)*")


def _folder(dst, tmp, keep):
    if keep and dst:
        return os.path.splitext(dst)[0] + "_readings"
    return os.path.join(tmp, "readings")


def _remap(reading_pages, doc_pages):
    """Pages 1..k of the stretch -> the document's page numbers."""
    if not doc_pages:
        return reading_pages
    return {(doc_pages[k - 1] if 0 < k <= len(doc_pages) else k): v for k, v in reading_pages.items()}


def _guide_text(name, r):
    return r["md"] if name == "mineru" else merge([r["pages"][p] for p in sorted(r["pages"])])


def read(src, dst, tmp, mode="flag", keep_readings=False, figure=True, pages=None, first_mark=1, figure_text=True):
    """-> (Markdown with the control sheet at the top, info). Raises ReadingFailed if no guide text can be read.
    pages: the document's page numbers of this stretch (None: the whole document); first_mark: number of the first
    mark; figure_text False: no text read inside the figures. info["head"] is the part above the text (comment and
    sheet)."""
    t0 = time.time()
    folder = _folder(dst, tmp, keep_readings)
    figdir = os.path.splitext(dst)[0] + "_figure" if figure and dst else None
    readings, failed, versions, excluded = {}, [], {}, list(readers.excluded())
    for name in readers.READERS:   # one after the other: two models together would not fit in 16 GB
        if name in excluded:
            continue
        try:
            readings[name] = readers.read(name, src, folder, tmp, figure_dir=figdir if name == "mineru" else None)
            versions[name] = readings[name].get("version") or NAMES.get(name, name)
        except ReadingFailed:
            failed.append(name)
    guide = next((n for n in GUIDE if n in readings and (readings[n].get("md") or readings[n].get("pages"))), None)
    if guide is None:
        raise ReadingFailed("maximum", "no reading of the guide text succeeded")
    secondary = {n: _remap(r["pages"], pages) for n, r in readings.items() if n != guide and r.get("pages")}
    outcome = reconcile(_guide_text(guide, readings[guide]), secondary, mode=mode, first_mark=first_mark)
    md, figure_marks = outcome.md, []
    figs = (readings["mineru"].get("figures") or []) if guide == "mineru" and figure_text else []
    if figs:
        lf = {}
        for name in ("lightonocr", "marker"):
            if name not in readings:
                continue
            try:
                for img, t in readers.read_images(name, figs, tmp).items():
                    lf.setdefault(os.path.basename(img), {})[name] = t
            except ReadingFailed:
                pass
        md, figure_marks = figure_mod.update_figures(md, lf)
    if not figure_text:
        md = FIGURE_TEXT_RE.sub("", md)
    seconds = time.time() - t0
    page_info = sorted(pages) if pages else sorted({p for r in secondary.values() for p in r}) or [1]
    meta = {"engines": versions, "failed": failed, "excluded": excluded, "seconds": seconds, "mode": mode,
            "pages": page_info, "guide": guide}
    others_ = ", ".join(v for n, v in versions.items() if n != guide) or "no other reading"
    head = (f"<!-- Scanned pages read at the maximum level on this Mac: guide text {versions[guide]}, "
             f"compared with {others_}; nothing left the Mac. Check numbers, doses and symbols against the original. "
             "-->\n\n" + control_sheet(meta, outcome, figure_marks) + "\n")
    info = {"failed": failed, "excluded": excluded, "seconds": round(seconds, 1), "marks": len(outcome.marks),
            "guide": guide, "corrections": len(outcome.corrections), "additions": len(outcome.additions),
            "figures": len(figure_marks), "head": head}
    return head + md, info
