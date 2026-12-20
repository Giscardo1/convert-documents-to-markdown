---
name: convert-documents-to-markdown
description: Convert PDF (born-digital or scanned), photos and images of pages (PNG, JPEG, HEIC, TIFF), Word (.doc, .docx), PowerPoint, Excel, OpenDocument, RTF, EPUB and CSV files to GitHub-Flavored Markdown, offline on this Mac. Pages with a text layer are converted from it; pages without one are read by local OCR at the level the user picks at the start - fast, accurate (MinerU checked by a second OCR) or maximum (four OCR engines compared word by word, with a control sheet). Use it whenever a task needs the contents of a document, article, clinical guideline, scan, photo of a page, spreadsheet, presentation or ebook you cannot read directly, and whenever the user asks for OCR, for the most accurate text of a scan or for a Markdown version of a file.
license: Apache-2.0
metadata:
  version: 2.0.0
  author: wrapper written in December 2026; engines Docling (MIT), MinerU (OpenDataLab, MinerU Open Source License), RapidOCR (Apache-2.0), LightOnOCR-2 (LightOn, Apache-2.0), Marker (Datalab, Apache-2.0 code, model weights under a modified OpenRAIL-M licence) and AnyDoc (Firecrawl, MIT)
---

# Convert documents to Markdown

One wrapper, `scripts/converti.py`, picks the engine for every page. The conversion runs on this Mac: no page, image
or password is sent to any OCR service. What you then read from the Markdown enters this conversation like any file
you read, so before reading a document with identifiable patient data, tell the user that its text would go to the
model; the conversion alone keeps it on the Mac.

```bash
S=~/.claude/skills/convert-documents-to-markdown/scripts/converti.py
python3 $S FILE --analizza                                  # which pages need OCR, and how long each level takes
python3 $S FILE -o out.md [--livello L] [--modo M]          # convert one file
python3 $S a.pdf b.jpg c.docx --outdir dir/ [--livello L]   # several files, models loaded once
```

## Workflow

1. **Look before converting.** Run `--analizza` on all the files of the request. It prints one JSON line per file,
   converts nothing and never shows the password dialog:
   `tipo` (`pdf`, `immagine`, `altro`), `protetto`, `pagine`, `pagine_ocr` (pages with no usable text layer),
   `pagine_ocr_esistente` (scans that carry the scanner's own OCR layer), `pagine_testo`, `stima_secondi`
   (`veloce`, `accurata`, `massima`) and `errore` when the pages could not be checked.

2. **Nothing to read by OCR: convert straight away, without questions.** That is every file `altro`, or a PDF whose
   `pagine_ocr` and `pagine_ocr_esistente` are both empty. Born-digital PDFs come out exactly as before.

3. **Something to read by OCR: ask once, at the start.** An image, a page in `pagine_ocr` or `pagine_ocr_esistente`, a
   protected PDF or an `errore` (its pages cannot be seen yet) all mean OCR may be needed. Ask both questions in **one**
   AskUserQuestion call, in the user's language; the wording below is the Italian one the doctor uses.
   - Header `Livello`, question «Come leggo le N pagine scansionate?» (N = all pages of `pagine_ocr` plus
     `pagine_ocr_esistente` over the files; «le N immagini» for images; if there are scanner-OCR pages, add in the
     question's description that the fast level keeps the scanner's text for them). Options, the recommended first:
     - «Accurata (consigliata)» - «≈ T: MinerU con una seconda lettura che segnala i passi saltati»
     - «Veloce» - «≈ T: Docling + RapidOCR, testo meno fedele (può saltare qualche riga)»
     - «Massima» - «≈ T: quattro motori confrontati parola per parola, scheda di controllo in cima»
   - Header `Modo`, question «Nel livello massimo, quando i motori non concordano?», description «Vale solo per il
     livello massimo; nel livello accurato la skill segnala soltanto.» Options:
     - «Correggi in modo prudente» - «aggiunge passi e accenti visti da almeno due motori, ben marcati; i numeri non
       cambiano mai»
     - «Solo segnala» - «lascia il testo di MinerU com'è e mette ⚠N dove i motori non concordano»

   T is the sum of `stima_secondi` over the files for that level, rounded up to minutes («≈ 4 min», «≈ 1 h 10 min»,
   «< 1 min»). Do not ask what the request already says: a level named in it («veloce», «accurata», «massima»,
   «massima precisione»...) skips the level question; a level other than the maximum, or a mode named in it, skips the
   mode question; if both are known, ask nothing. With no way to ask (a scheduled or unattended run), use
   `--livello accurata --modo segnala` and say so in the reply. For a protected PDF say that a password dialog will
   appear on the Mac; never ask for the password in the chat.

4. **Convert** with the answers: `--livello veloce|accurata|massima`, and `--modo correggi|segnala` for the maximum
   level. Write to a file (`-o`, or `--outdir` for several files): a scan also gets its figures in a folder beside it.
   Before a long run tell the user roughly how long it will take (the estimate from step 1).

5. **Report briefly**, then read the parts of the Markdown the task needs. At the maximum level the file opens with
   `## Scheda di controllo`: say how many ⚠ marks, added passages and corrections there are, which pages had low
   agreement between engines and which reading failed, if any. At the accurate level mention the section
   `## Text that may be missing above (second OCR check)` when it is there. For a PDF with both kinds of pages, say
   which pages were read by OCR (stderr and the HTML comment before each stretch name them).

## What the levels do (pages read by OCR only)

| Level | Engines | Time per page | Output |
|---|---|---|---|
| `veloce` | Docling + RapidOCR | about 5 s | text, an HTML comment saying it was read by OCR |
| `accurata` (default) | MinerU 4.4.6, second reading by Docling + RapidOCR | about 30 s | figures saved with their inner text quoted; passages MinerU may have skipped listed at the end |
| `massima` | MinerU, Docling + RapidOCR, LightOnOCR-2, Marker, one after the other | about 1.5-2 min, figures included (8-page article with 11 figures: 16 min) | control sheet at the top; ⚠N marks; added passages as marked quote blocks |

At the maximum level MinerU's text is the guide (LightOnOCR-2 if MinerU fails, then Docling + RapidOCR) and the other
readings are aligned to it word by word:

- a passage of 6 or more words that two readings agree on and the guide lacks is added as
  `> **Passo mancante aggiunto** (letto da …, p. N): …` (a table row: `> **Riga mancante nella tabella sopra** …`,
  right under the table) (`correggi`) or marked ⚠N (`segnala`); a whole page the guide
  missed is added once, whole; a passage seen by one reading only is listed in the sheet, never added;
- an accent missing in the guide is added only when two readings agree (`attivita` → `attività`); accents are never
  removed and words that differ only by an accent (e/è, si/sì, da/dà...) are left alone;
- numbers, units and symbols are **never changed**: a number no reading confirms, or that two readings read
  differently, gets ⚠N, with the other readings in the sheet's table;
- a passage of 6 or more words of the guide that no reading confirms gets ⚠N and is never removed;
- the text inside each figure is read by three engines and the most concordant reading is quoted under it, with the
  numbers the engines read differently, only when at least two readings agree at least in part (a lone reading
  changes nothing).

The sheet lists every ⚠N with its page, what the text says and what the other readings say. The page check routes
each PDF page: a page with a text layer is converted from it; a page without one is read at the chosen level; a scan
carrying the scanner's OCR keeps that text at the fast level and is read again at the other two. Exit code 5 means
the maximum level finished with one reading missing: the output is complete, with fewer checks, and the sheet says
which engine failed.

## Rules

1. Exit codes: 0 converted, 1 could not convert, 2 usage error, 3 OCR needed but not available, 4 only part of the
   text converted (damaged or truncated PDF, or a stretch that failed; output written and flagged), 5 maximum level
   with one reading missing (output written). One line per file on stderr.
2. Never send a document elsewhere: no cloud OCR, no MinerU `--remote`, `--remote-url` or `--api-key`, no AnyDoc
   `--ocr hosted`. The wrapper keeps every engine offline with its telemetry off.
3. Before quoting a dose, a cut-off, a class of recommendation or a table value from a scan, check it on the page
   itself (render it and look), above all where the output carries a ⚠ mark, a table warning or a second-OCR section.
4. PDFs are always checked on a temporary copy (`scripts/ripara_pdf.py`): copy restrictions are removed, a damaged
   structure is rebuilt, an opening password is asked in a dialog on the Mac (`CONVERTI_NO_DIALOG=1` never shows it);
   a truncated PDF gets an emergency salvage of its text (exit 4): tell the user to download it again.
5. `--ocr off|auto|force` overrides the page check (force: every page read by OCR at the chosen level).
   `--senza-immagini` does not save figures; `--senza-testo-figure` leaves out the text read inside figures;
   `--senza-verifica` skips the second reading of the accurate level; `--tieni-letture` keeps the four readings of
   the maximum level beside the Markdown (`out_letture/`).
6. If an engine's environment is missing, the wrapper falls back and says so (MinerU → Docling + RapidOCR; at the
   maximum level a missing reader gives exit 5). A skill installed with `SENZA_MARKER=1` (Marker's model licence)
   reads the maximum level with the other three engines: exit 0, and the sheet says Marker is not installed. To
   reinstall, run the installer that came with the skill.
7. Engines, test results and the reasons for each choice: `references/dettagli.md`.
