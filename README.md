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
2. Double-click `installa.command` (the first time: right-click > Open).

The installer copies the skill to `~/.claude/skills/convert-documents-to-markdown`, creates the environments with the
versions pinned in `requisiti-*.txt`, downloads the models and runs a final offline test. A previous version is moved
to `~/.claude/skills-vecchie` with the date. To install without Marker (see the licence of its models in
`THIRD_PARTY_LICENSES.md`): `SENZA_MARKER=1 ./installa.command`; the maximum level then uses the other three readings
and the control sheet says so.

## Use in Claude Code

Just ask, for example: "convert this PDF to Markdown", "read this scan", "extract the text from these photos". The
skill looks at the pages first:

- if no page needs OCR it converts straight away, without questions;
- otherwise it asks two questions, once, at the start, with the expected time of each level:
  - "How should I read the N scanned pages?" **Accurate** (recommended), **Fast**, **Maximum**;
  - "At the maximum level, when the engines disagree?" **Correct cautiously** or **Only flag**.

If the request already names the level or the mode ("with maximum accuracy", "only flag"), that question is skipped.
The questions follow the user's language (the skill was written for an Italian user).

## Use from the Terminal

```bash
S=~/.claude/skills/convert-documents-to-markdown/scripts/converti.py
python3 $S document.pdf --analizza                        # which pages need OCR, expected times
python3 $S document.pdf -o document.md                    # accurate level (default)
python3 $S scan.pdf -o s.md --livello massima --modo correggi
python3 $S a.pdf b.heic c.docx --outdir folder/           # several files at once
```

The options keep their Italian names: `--livello veloce|accurata|massima`, `--modo correggi|segnala`.

## The three levels (pages read by OCR only)

| Level | Engines | Time per page | Output |
|---|---|---|---|
| Fast (`veloce`) | Docling + RapidOCR | about 5 s | text read by OCR |
| Accurate (`accurata`) | MinerU 4.4.6 plus a second reading by Docling + RapidOCR | about 30 s | figures saved with the text inside them; a final list of passages MinerU may have skipped |
| Maximum (`massima`) | MinerU, Docling + RapidOCR, LightOnOCR-2, Marker, one after the other | 1.5-2 min, figures included | control sheet; ⚠N marks; missing passages added as marked blocks |

Rules of the maximum level, tuned to make as few mistakes as possible:

- a passage of at least 6 words that two concordant readings have and MinerU's text lacks is added as a marked block
  (mode `correggi`) or marked ⚠N (mode `segnala`); a passage seen by one reading only goes to the sheet alone;
- a missing accent is added only when two readings agree; accents are never removed; words that differ only by an
  accent (Italian e/è, si/sì, da/dà...) are left as they are;
- numbers, units and symbols are never changed: a number no reading confirms, or that two readings read otherwise,
  gets ⚠N with the other readings in the sheet;
- a passage of MinerU's text that no reading confirms gets ⚠N and is never removed;
- the text inside figures is read by three engines; the most concordant reading goes under the figure, with the
  numbers the engines read differently, but only when at least two readings agree at least in part: a reading on
  its own changes nothing.

The control sheet and the marks are written in Italian. An example, made by the skill from invented test data:

```markdown
## Scheda di controllo

*Lettura massima di 4 pagine in 5 min 2 s, modo «correggi»: testo guida MinerU; letture di controllo RapidOCR, LightOnOCR-2, Marker. Tutto letto su questo Mac.*

- Passi aggiunti: 1 · correzioni di accenti e lettere (applicate): 1 · segni «⚠» nel testo: 1
- Pagine con accordo basso fra i motori, da ricontrollare per intero: 2
- Passi letti da una sola lettura di controllo, non inseriti: 1

### Segni nel testo

| ⚠ | Pagina | Tipo | Nel testo | Altre letture |
|---|---|---|---|---|
| 1 | 2 | numero | 58 | RapidOCR: 68 · Marker: 68 |

### Passi aggiunti

- p. 2 (LightOnOCR-2, RapidOCR): «Riferisce palpitazioni sporadiche dopo il caffè del mattino.»

### Passi letti da una sola lettura

- p. 4 (Marker): «Firma del medico»

### Correzioni applicate

- p. 3: attivita → attività (LightOnOCR-2, RapidOCR)
```

In the text the doubtful number becomes `58⚠1` (two readings saw 68) and the added passage is a quote block that
starts with «**Passo mancante aggiunto**» ("missing passage added"; for a table row, right under the table:
«**Riga mancante nella tabella sopra**», "row missing from the table above").

## Other formats

Word, PowerPoint, Excel, OpenDocument, RTF, EPUB and CSV are converted with AnyDoc. iPhone HEIC photos are converted
to PNG before reading. PDFs are always checked on a copy: restrictions removed, a damaged structure rebuilt, a
password asked in a dialog on the Mac, the text of a truncated PDF salvaged.

## Limits

- macOS on Apple silicon only.
- OCR can be wrong even when all the engines agree: check doses, cut-offs and classes of recommendation on the
  original page.
- Tested on scientific articles and clinical guidelines in Italian and English (66 scanned pages); not tested on
  handwriting.
- The maximum level is slow: a scanned 8-page article with 11 figures took 16 minutes on a Mac with an M2 and
  16 GB (the largest engine used 3.4 GB of memory).

## How it was tested

Method, results and limits of the test bench (in Italian): [docs/banco-di-prova.md](docs/banco-di-prova.md); the
data are in `docs/dati/`.

## Licence

The code of this skill is released under the Apache-2.0 licence (`LICENSE`). The engines are installed from their
official sources under their own licences: see `THIRD_PARTY_LICENSES.md`, in particular the conditions of MinerU and
of Marker's models.
