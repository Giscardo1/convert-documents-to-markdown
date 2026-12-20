# Changelog

## 2.1.0 - 2026-12-20

- Everything in English: options, messages, control sheet, marks in the text, file names, code and documentation
  (the Italian README is kept as `README.it.md`). The behaviour and the thresholds are unchanged.
- Renamed options: `--livello veloce|accurata|massima` -> `--level fast|accurate|maximum`, `--modo correggi|segnala`
  -> `--mode fix|flag`, `--veloce` -> `--fast`, `--analizza` -> `--analyze`, `--tieni-letture` -> `--keep-readings`,
  `--senza-immagini` -> `--no-images`, `--senza-testo-figure` -> `--no-figure-text`, `--senza-verifica` ->
  `--no-check`. The JSON keys of `--analyze` are English (`kind`, `pages`, `ocr_pages`, `existing_ocr_pages`,
  `text_pages`, `estimate_seconds`, `error`).
- Renamed files and variables: `scripts/converti.py` -> `scripts/convert.py` (and the other scripts),
  `installa.command` -> `install.command`, `requisiti-*.txt` -> `requirements-*.txt`, `SENZA_MARKER=1` ->
  `NO_MARKER=1`, `CONVERTI_NO_DIALOG` -> `CONVERT_NO_DIALOG`; a previous installation now goes to
  `~/.claude/skills-old`.
- The test bench report is now `docs/test-bench.md`, with its data in `docs/data/`.
- Readings kept by version 2.0 with `--tieni-letture` (Italian keys) are read again instead of being reused half-empty.

## 2.0.0 - 2026-12-20

- Page check: every PDF page is classified (text layer, no text, scan with the scanner's OCR layer); pages with a
  text layer are never sent to OCR; a PDF with both kinds is converted in stretches of consecutive pages and joined
  in page order.
- Three levels for the pages read by OCR (`--livello veloce|accurata|massima`, default `accurata`; `--veloce` is kept
  as a synonym).
- Maximum level: four readings (MinerU, Docling + RapidOCR, LightOnOCR-2, Marker) aligned word by word; missing
  passages, missing accents, unconfirmed numbers and unconfirmed passages handled by four cautious rules, in two
  modes (`--modo correggi|segnala`); text inside figures from three readings; a control sheet in Italian at the top.
- `--analizza`: one JSON line per file with the pages to read by OCR and the expected time of each level; the skill
  uses it to ask its two questions only when OCR is needed.
- `--tieni-letture`: keeps the four readings of the maximum level beside the Markdown.
- iPhone HEIC photos converted to PNG before reading; TIFF, BMP and WEBP too at the accurate and maximum levels.
- New exit code 5: maximum level finished with one reading missing (output written); a reader that breaks in an
  unexpected way counts as a missing reading.
- Two new pinned environments (`.venv-vlm`, `.venv-marker`), LightOnOCR-2 pinned to the revision tested, and a
  generic installer (`installa.command`); `SENZA_MARKER=1` installs without Marker (licence of its models) and the
  maximum level then reads with the other three engines, exit 0.
- A scan carrying the scanner's OCR layer keeps that layer at the fast level (read by Docling without OCR).
- Born-digital PDFs give the same Markdown as version 1.1, byte for byte (7 PDFs of 6 to 162 pages checked), and
  so do scans at the accurate level (2 checked).
- Test bench of the maximum level in `docs/banco-di-prova.md`, data in `docs/dati/`.

## 1.1.0 - 2026-12-20

- Scans and images read by MinerU 4.4.6 (standard tier, local models), chosen among 12 free OCR engines on 66 scanned
  pages; figures saved beside the Markdown with the text inside them read by RapidOCR; a second reading by
  Docling + RapidOCR lists the passages MinerU may have skipped.

## 1.0.0 - 2026-12-19

- Born-digital PDFs converted with Docling 2.159.1 (chosen among 8 converters on 29 PDFs), with three repairs of
  text-layer defects; other formats with AnyDoc 0.2.5.
- Every PDF checked on a copy: restrictions removed, damaged structure rebuilt, opening password asked in a dialog on
  the Mac, emergency salvage of the text of a truncated PDF (exit code 4).
