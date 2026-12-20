# convert-documents-to-markdown

*[Versione italiana](README.it.md)*

A Claude Code skill that converts born-digital PDFs, scanned PDFs, photos of pages, Office documents and EPUB to
Markdown. **The conversion runs entirely on the Mac, offline**: no page is sent to an online OCR service. Note that
when you then ask Claude to read the result in Claude Code, that text goes to Anthropic's servers like the rest of the
conversation. For documents with identifiable patient data, run the script from the Terminal (see "Use from the
Terminal" below): then everything stays on the Mac.

- Pages with a text layer are converted from it (Docling), with no OCR.
- Pages without text are read by OCR at the level chosen at the start: fast, accurate or maximum.
- At the maximum level four OCR engines read the same pages and MinerU's text is compared word by word with the other
  three readings. A control sheet at the top of the file says what was added, corrected or flagged. Numbers are never
  changed.

## Requirements

- A Mac with Apple silicon (M1 or later), macOS 14 or later; 16 GB of memory recommended (the engines run one at a
  time).
- About 15 GB free: four Python environments and about 9 GB of models, downloaded once.
- [Claude Code](https://docs.claude.com/en/docs/claude-code); to install: network, [uv](https://docs.astral.sh/uv/)
  and poppler (the installer gets them with Homebrew if missing); Node.js 20+ only for Word, PowerPoint and Excel.

## Installation

1. Download this folder.
2. Double-click `install.command` (the first time: right-click > Open).

The installer copies the skill to `~/.claude/skills/convert-documents-to-markdown`, creates the environments with the
versions pinned in `requirements-*.txt`, downloads the models and runs a final offline test. A previous version is
moved to `~/.claude/skills-old` with the date. To install without Marker (see the licence of its models in
`THIRD_PARTY_LICENSES.md`): `NO_MARKER=1 ./install.command`; the maximum level then uses the other three readings and
the control sheet says so.

## Use in Claude Code

Just ask, for example: "convert this PDF to Markdown", "read this scan", "extract the text from these photos". The
skill looks at the pages first:

- if no page needs OCR it converts straight away, without questions;
- otherwise it asks two questions, once, at the start, with the expected time of each level:
  - "How should I read the N scanned pages?" **Accurate** (recommended), **Fast**, **Maximum**;
  - "At the maximum level, what should happen when the engines disagree?" **Fix cautiously** or **Flag only**.

If the request already names the level or the mode ("with maximum accuracy", "flag only"), that question is skipped.
The questions follow the user's language.

## Use from the Terminal

```bash
S=~/.claude/skills/convert-documents-to-markdown/scripts/convert.py
python3 $S document.pdf --analyze                        # which pages need OCR, expected times
python3 $S document.pdf -o document.md                   # accurate level (default)
python3 $S scan.pdf -o s.md --level maximum --mode fix
python3 $S a.pdf b.heic c.docx --outdir folder/          # several files at once
```

Options: `--level fast|accurate|maximum`, `--mode fix|flag` (maximum level, default `flag`), `--no-images`,
`--no-figure-text`, `--no-check`, `--keep-readings`, `--ocr off|auto|force`.

## The three levels (pages read by OCR only)

| Level | Engines | Time per page | Output |
|---|---|---|---|
| Fast (`fast`) | Docling + RapidOCR | about 5 s | text read by OCR |
| Accurate (`accurate`) | MinerU 4.4.6 plus a second reading by Docling + RapidOCR | about 30 s | figures saved with the text inside them; a final list of passages MinerU may have skipped |
| Maximum (`maximum`) | MinerU, Docling + RapidOCR, LightOnOCR-2, Marker, one after the other | 1.5-2 min, figures included | control sheet; ⚠N marks; missing passages added as marked blocks |

Rules of the maximum level, tuned to make as few mistakes as possible:

- a passage of at least 6 words that two concordant readings have and MinerU's text lacks is added as a marked block
  (mode `fix`) or marked ⚠N (mode `flag`); a passage seen by one reading only goes to the sheet alone;
- a missing accent is added only when two readings agree; accents are never removed; words that differ only by an
  accent (Italian e/è, si/sì, da/dà...) are left as they are;
- numbers, units and symbols are never changed: a number no reading confirms, or that two readings read otherwise,
  gets ⚠N with the other readings in the sheet;
- a passage of MinerU's text that no reading confirms gets ⚠N and is never removed;
- the text inside figures is read by three engines; the most concordant reading goes under the figure, with the
  numbers the engines read differently, but only when at least two readings agree at least in part: a reading on
  its own changes nothing.

An example of the control sheet, made by the skill from invented test data:

```markdown
## Control sheet

*Maximum-level reading of 4 pages in 5 min 2 s, mode “fix”: guide text MinerU; check readings RapidOCR, LightOnOCR-2, Marker. All read on this Mac.*

- Added passages: 1 · accent and letter corrections (applied): 1 · “⚠” marks in the text: 1
- Pages with low agreement between the engines, to check in full: 2
- Passages read by only one check reading, not inserted: 1

### Marks in the text

| ⚠ | Page | Kind | In the text | Other readings |
|---|---|---|---|---|
| 1 | 2 | number | 58 | RapidOCR: 68 · Marker: 68 |

### Added passages

- p. 2 (LightOnOCR-2, RapidOCR): “Reports occasional palpitations after the morning coffee.”

### Passages read by only one reading

- p. 4 (Marker): “Physician's signature”

### Corrections applied

- p. 3: cafe → café (LightOnOCR-2, RapidOCR)
```

In the text the doubtful number becomes `58⚠1` (two readings saw 68) and the added passage is a quote block that
starts with "**Missing passage added**" (for a table row, right under the table: "**Row missing from the table
above**").

## Other formats

Word, PowerPoint, Excel, OpenDocument, RTF, EPUB and CSV are converted with AnyDoc. iPhone HEIC photos are converted
to PNG before reading. PDFs are always checked on a copy: restrictions removed, a damaged structure rebuilt, a
password asked in a dialog on the Mac, the text of a truncated PDF salvaged.

## Limits

- macOS on Apple silicon only.
- OCR can be wrong even when all the engines agree: check doses, cut-offs and classes of recommendation on the
  original page.
- Tested on scientific articles and clinical guidelines in Italian and English (66 simulated scan pages and an
  11-document test bench); not tested on handwriting.
- The maximum level is slow: a scanned 8-page article with 11 figures took 16 minutes on a Mac with an M2 and
  16 GB (the largest engine used 3.4 GB of memory).

## How it was tested

Method, results and limits of the test bench: [docs/test-bench.md](docs/test-bench.md); the data are in
`docs/data/`. The unit tests run with `python3 -m unittest discover -s tests` (the slow ones with `OCR_SLOW_TESTS=1`);
their sample text is Italian on purpose, because the skill was built for Italian documents.

## Licence

The code of this skill is released under the Apache-2.0 licence (`LICENSE`). The engines are installed from their
official sources under their own licences: see `THIRD_PARTY_LICENSES.md`, in particular the conditions of MinerU and
of Marker's models.
