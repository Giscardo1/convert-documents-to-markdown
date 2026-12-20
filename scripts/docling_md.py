#!/usr/bin/env python3
"""PDF or image -> Markdown with Docling, entirely on this Mac (models cached locally, no network).

Run it with the skill's own Python (converti.py does this for you):
  ~/.claude/skills/convert-documents-to-markdown/.venv/bin/python docling_md.py [--senza-testo-figure] [--per-pagina] [--ocr off|auto|force] [--motore-ocr rapidocr|ocrmac] IN OUT [IN OUT ...]

--per-pagina also writes OUT.pagine.json ({page number: Markdown of that page}), used by converti.py to check
MinerU's text against this second, independent reading.

By default an appendix "Text inside the figures" lists, figure by figure with its page, the words found inside
figures (flowcharts, algorithms), which Docling's Markdown leaves out; --senza-testo-figure omits it.

--ocr off    text layer only: the configuration measured in the comparison of 19/12/2026 (born-digital PDFs)
--ocr auto   text layer + OCR of the bitmap areas (PDFs where only some pages are scans)
--ocr force  full-page OCR (scans: converti.py reads them with MinerU and uses this as the second reading that
             checks MinerU's text, and as the fallback when MinerU fails)
OCR engine (comparison of OCR engines, 19-20/12/2026, 66 scanned pages): RapidOCR, PP-OCRv5 Latin models run by
ONNX Runtime on this Mac (the default: >= <= +- signs kept with a median of 1.00 per document, worst 0.92, and Italian
accented words 0.98, against 0.77, worst 0.00, and 0.95 for Apple Vision); --motore-ocr ocrmac uses Apple Vision
instead. Images are always read with OCR (auto).
Tables: TableFormer, ACCURATE mode.
One JSON line per document on stdout: {"in", "out", "ok", "seconds", "pages", "err"}.
"""
import json
import logging
import os
import re
import sys
import time
import warnings

os.environ.setdefault("HF_HUB_OFFLINE", "1")        # models come from the local cache only
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


def build_converter(ocr, engine="rapidocr"):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import OcrMode, PdfPipelineOptions, TableFormerMode
    from docling.document_converter import DocumentConverter, ImageFormatOption, PdfFormatOption

    def options(mode):
        o = PdfPipelineOptions()
        o.do_table_structure = True
        o.table_structure_options.mode = TableFormerMode.ACCURATE
        o.do_ocr = mode != "off"
        if o.do_ocr:
            m = OcrMode.FULL_PAGE if mode == "force" else OcrMode.DEFAULT
            if engine == "ocrmac":
                from docling.datamodel.pipeline_options import OcrMacOptions
                o.ocr_options = OcrMacOptions(lang=["it-IT", "en-US"], mode=m)
            else:   # models in the .venv (rapidocr/models): RapidOCR finds them there and downloads nothing
                from docling.datamodel.pipeline_options import RapidOcrOptions
                o.ocr_options = RapidOcrOptions(lang=["latin"], mode=m)
        return o

    return DocumentConverter(format_options={
        InputFormat.PDF: PdfFormatOption(pipeline_options=options(ocr)),
        InputFormat.IMAGE: ImageFormatOption(pipeline_options=options("force" if ocr == "force" else "auto")),
    })


def figure_text(doc):
    """The text that sits inside figures (flowcharts, algorithms, diagrams), which the Markdown export leaves out,
    as an appendix with page numbers. Fragmentary by nature: the figure's layout is lost."""
    parts = []
    for i, pic in enumerate(doc.pictures, 1):
        captions = {getattr(c, "cref", None) for c in (getattr(pic, "captions", None) or [])}
        texts = []
        for item, _level in doc.iterate_items(root=pic, traverse_pictures=True):
            if item is pic or getattr(item, "self_ref", None) in captions or "caption" in str(getattr(item, "label", "")).lower():
                continue   # the caption is already in the body of the Markdown
            t = " ".join((getattr(item, "text", "") or "").split())
            bad = sum(1 for ch in t if ch == "\ufffd" or 0xE000 <= ord(ch) <= 0xF8FF)
            if t and bad <= 0.3 * len(t):   # drop unreadable glyph runs (logos, badges)
                texts.append(t)
        if sum(len(re.findall(r"[^\W\d_]{2,}", x)) for x in texts) < 8:
            continue   # logos and axis labels: too few words to be worth listing
        page = pic.prov[0].page_no if pic.prov else "?"
        try:
            cap = " ".join(pic.caption_text(doc).split())[:160]
        except Exception:
            cap = ""
        parts.append(f"**Figure {i}, page {page}**" + (f": {cap}" if cap else "") + "\n\n" + " · ".join(texts))
    if not parts:
        return ""
    return ("\n\n---\n\n## Text inside the figures (automatic extraction)\n\n"
            "<!-- Words found inside the figures (flowcharts, algorithms, diagrams), in the order Docling read them: "
            "fragmentary, without the figure's layout. Check them on the PDF page before relying on them. -->\n\n"
            + "\n\n".join(parts) + "\n")


class TableWarnings(logging.Handler):
    """Collects Docling's warnings about tables that lost cells or structure (they would otherwise go unnoticed)."""
    KEYS = ("dropped from the table", "decode limit", "Discarding the")

    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.found = []

    def emit(self, record):
        msg = " ".join(record.getMessage().split())[:200]
        if any(k in msg for k in self.KEYS) and msg not in self.found:
            self.found.append(msg)


def main(argv):
    ocr, figures, engine, per_page = "off", True, "rapidocr", False
    if argv and argv[0] == "--senza-testo-figure":
        figures, argv = False, argv[1:]
    if argv and argv[0] == "--per-pagina":   # also OUT.pagine.json: {page: Markdown of that page}
        per_page, argv = True, argv[1:]
    if len(argv) >= 2 and argv[0] == "--ocr":
        ocr, argv = argv[1], argv[2:]
    if len(argv) >= 2 and argv[0] == "--motore-ocr":
        engine, argv = argv[1], argv[2:]
    if ocr not in ("off", "auto", "force") or engine not in ("rapidocr", "ocrmac") or not argv or len(argv) % 2:
        print(__doc__, file=sys.stderr)
        return 2
    pairs = list(zip(argv[0::2], argv[1::2]))
    t0 = time.perf_counter()
    conv = build_converter(ocr, engine)
    tw = TableWarnings()
    logging.getLogger().addHandler(tw)
    for lg in list(logging.root.manager.loggerDict.values()):   # loggers that do not pass messages to the root
        if isinstance(lg, logging.Logger) and not lg.propagate:
            lg.addHandler(tw)
    worst = 0
    for src, dst in pairs:
        t = time.perf_counter()
        tw.found = []
        rec = {"in": src, "out": dst, "ok": False, "seconds": None, "pages": None, "err": None}
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                res = conv.convert(src)
            tw.found += [" ".join(str(w.message).split())[:200] for w in caught
                         if any(k in str(w.message) for k in TableWarnings.KEYS)]
            md = res.document.export_to_markdown()
            if not md.strip():
                raise RuntimeError("empty Markdown")
            if figures:
                try:
                    md += figure_text(res.document)
                except Exception as e:  # the appendix is optional: never lose the document for it
                    print(f"docling_md: figure text skipped for {src} ({type(e).__name__}: {e})", file=sys.stderr)
            with open(dst, "w", encoding="utf-8") as f:
                f.write(md)
            if per_page:   # page by page, for converti.py's second-OCR check of MinerU's text
                pages = {str(p): res.document.export_to_markdown(page_no=p) for p in sorted(res.document.pages)}
                with open(dst + ".pagine.json", "w", encoding="utf-8") as f:
                    json.dump(pages, f, ensure_ascii=False)
            rec.update(ok=True, pages=len(res.document.pages), table_warnings=tw.found)
        except Exception as e:  # report and go on with the next document
            rec["err"] = f"{type(e).__name__}: {e}"[:400]
            worst = 1
        rec["seconds"] = round(time.perf_counter() - t, 1)
        print(json.dumps(rec, ensure_ascii=False), flush=True)
    print(f"docling_md: {len(pairs)} document(s), total {time.perf_counter() - t0:.1f} s (models loaded once)",
          file=sys.stderr)
    return worst


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
