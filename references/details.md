# Engines, test results and choices

Read this when a result needs explaining (why an engine was chosen, what it gets wrong, what a section of the output
means) or when the user asks how the skill was tested. The workflow itself is in `SKILL.md`.

## Born-digital PDF pages: Docling 2.159.1

- Run offline by the skill's own Python (`.venv`), layout and TableFormer models in the local cache, then three
  automatic repairs of text-layer defects: soft hyphens, `>_` printed for ≥, hyphenated words inside table cells.
- In the comparison of 8 converters on 29 born-digital PDFs (articles and guidelines) it had the best text (median
  4-gram recall 0.992, worst document 0.966), tables (0.92 of table rows intact) and headings (1.00); on two
  guidelines it kept 81 of 82 sampled recommendation rows intact. About 0.5-1 s per page plus a few seconds to start.
- Text inside figures (flowcharts, algorithms) is appended at the end, under
  `## Text inside the figures (automatic extraction)`, figure by figure with its page; fragmentary, check the figure.
- Table warnings: when Docling drops cells of a table, the output starts with an HTML comment listing them.
- At the fast level an all-text PDF goes to the AnyDoc chain (about 50 pages/s, much weaker tables and headings).

## Pages read by OCR

| Engine | Role | Notes from the tests (66 simulated scan pages, 12 engines compared) |
|---|---|---|
| MinerU 4.4.6, standard tier (layout and OCR models plus the MinerU2.5-Pro 1.2B vision-language model, `.venv-mineru`, models in `~/.mineru/models`, about 2 GB) | accurate level; guide text of the maximum level | most accurate text of the engines (articles: median 4-gram recall 0.998, against 0.962 for Docling + RapidOCR); every ≥ ≤ ± kept; 95% of Italian accented words; silently skipped one checklist question in one guideline (caught by the second reading) |
| Docling + RapidOCR (PP-OCRv5 Latin, ONNX) | fast level; second reading of the accurate level; one reading of the maximum level; fallback | about 5 s per page; drops a few lines and misreads superscripts more often |
| LightOnOCR-2-1B (MLX, through Docling's VLM pipeline, `.venv-vlm`) | one reading of the maximum level; text inside figures | text not distinguishable from the accurate level on 7 documents; best on a flowchart, weak on the numbers of a chart; 55-68 s per page; repeats a merged table cell on every row; inside photos it can loop on one symbol and on ECG traces it writes placeholders (such figure readings are discarded as implausible) |
| Marker 2.2.1 with Surya OCR (`.venv-marker`) | one reading of the maximum level; text inside figures | best on charts and diagrams; loses ≥ ≤ ± (median share of symbols kept 0.33), which is why it never decides a number alone; about 1.2 s per page; on ECG traces it can write garbage (discarded as implausible) |

- Figures found by MinerU are saved beside the Markdown (`out_figure/`, or `out_pN-M_figure/` for a stretch of a PDF
  with both kinds of pages) and the text inside each one is quoted under it.
- The second reading of the accurate level lists, under `## Text that may be missing above (second OCR check)`, the
  passages it read that are missing from MinerU's text, with their page; on the 66 pages it flagged the skipped question,
  2 running heads, a copyright line and a keyword line.

## The maximum level in detail

- `scripts/readers.py` runs the four readers as separate processes, one after the other (16 GB of memory), offline,
  and keeps each reading in a cache keyed by the file's SHA-256 (a document is never read twice in one run).
- `scripts/align.py` aligns the guide with each reading word by word (normalised words: accents and case kept for
  words, numbers normalised so that 0,05 = 0.05 and 1–3 = 1-3; LaTeX symbols read as the signs they stand for).
- `scripts/reconcile.py` applies the four rules (passages missing from the guide, accents, numbers, passages no
  reading confirms) with the thresholds in `THRESHOLDS`; `scripts/figure.py` chooses the figure text; `scripts/control_sheet.py`
  writes the control sheet.
- A passage already present elsewhere in the guide (an engine read the columns in another order) is never added; a
  running head found on another page of the same reading is never added.

## Images

`.png .jpg .jpeg` are read like scans. `.heic .heif` (iPhone photos) are converted to PNG with `sips` first;
`.tif .tiff .bmp .webp` too at the accurate and maximum levels (Docling reads them directly at the fast level).

## Other formats

AnyDoc 0.2.5 (Node 20+): `.doc .docx .docm .odt .rtf .epub .ppt .pps .pot .pptx .pptm .ppsx .ppsm .odp .xls .xlsx
.xlsm .xlsb .ods .csv`. Plain AnyDoc for special cases: `npx --prefer-offline -y @firecrawl/anydoc@0.2.5 FILE -o out.md`
(without `--prefer-offline` npx waits about 70 s for the npm registry when there is no network).

## Tools tested and not used

markitdown (it silently merged words), PaddleOCR-VL, GLM-OCR, Granite-Docling, Nanonets-OCR2, Tesseract and OCRmyPDF,
EasyOCR, Apple Vision as the scan engine, OpenDataLoader PDF, PyMuPDF4LLM, Kreuzberg: weaker on the test pages, or
slower for no gain. LightOnOCR-2 and Marker are used only as control readings of the maximum level.
