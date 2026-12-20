# Test bench of the maximum level

*Method, results and limits of the tests run on 20 December 2026 before version 2.0 (version 2.1 translated the
interface into English without changing any rule, so the results still apply). The data are in `docs/data/`:
measures per document (`comparison_11_documents.csv`), paired comparison (`paired_statistics.csv`), the 27 threshold
combinations tried on set 1 (`grid_set1.csv`) and the engines' times (`times.csv`).*

## 1. Question

Does the maximum level (four OCR readings compared word by word) give a more faithful text than the accurate level
(MinerU plus a second reading that lists the possibly skipped passages at the end), without adding errors? How much
time does it cost?

## 2. Material

- **66 simulated scanned pages from 11 documents**: 5 open-access scientific articles (reference: the publisher's XML
  of the article) and 6 groups of pages from three sports cardiology guidelines, 4 of them in Italian (reference: the
  text layer of the original PDF, plus a hand transcription of a table and of a diagram drawn as images). The scans
  are image-only PDFs at 300 dpi made from the born-digital PDFs with the defects of an office scanner (page skewed
  up to 0.7 degrees, noise, slight blur, JPEG compression), with fixed seeds. The texts of the guidelines are not
  published in this repository.
- **Set 1** (25 pages, 5 documents): tuning of the thresholds. **Set 2** (41 pages, 6 documents): confirmation.
- Readings: MinerU 4.4.6, Docling 2.159.1 + RapidOCR 3.10.1, LightOnOCR-2-1B (MLX), Marker 2.2.1, run once, one
  after the other, on a Mac with an Apple M2 and 16 GB; every reading was saved. The two outputs compared were rebuilt
  from the same readings: maximum level = reconciliation in mode "fix" plus the figure text; accurate level = MinerU's
  text plus the list of the second reading.

## 3. Measures

| Measure | Definition |
|---|---|
| text | articles: recall of the 4-grams of body and abstract; guidelines: word recall (multiset) |
| W_prec | word precision (multiset) against the whole reference |
| rows | share of the reference's table rows found whole |
| numbers | recall of the words that contain digits |
| accents | accented words of the reference found (Italian documents with at least 20 accented words) |
| figure, chart | recall of the 4-grams of the ESC diagram (Figure 9); recall of the numbers of the ESC charts |
| added passages | correct if at least 80% of their words fill a real gap of the guide text |
| corrections | every changed word judged on a 10-word window aligned to the reference |
| marks | ⚠ marks per page in the "flag only" mode |

Before computing, the labels written by the skill are removed from both outputs: headings of the added blocks,
headings of the figure text, title of the section of possibly missing passages, ⚠ marks.

## 4. Tuning on set 1

Grid of 27 combinations (minimum words of a passage 4, 6 or 8; agreement between two readings 0.4, 0.5 or 0.6; share
needed to call a passage "already present elsewhere" 0.7, 0.8 or 0.9), with a criterion fixed beforehand: highest
text score, precision no more than 0.005 below the accurate level, zero wrong corrections, at most 3 marks per page.

All 27 combinations give the same result: one added passage (correct), no corrections, 6 marks on 25 pages. On set 1
the engines rarely disagree, so the thresholds cannot be estimated: they stay at the values chosen beforehand (6;
0.5; 0.8) and all four rules stay on.

## 5. Results per document

| Document | Set | Pages | Text M / A | W_prec M / A | Rows M / A | Numbers M / A | Other | Added passages | ⚠ |
|---|---|---|---|---|---|---|---|---|---|
| Article A | 1 | 8 | 0.999 / 0.999 | 0.981 / 0.981 | 0.680 / 0.680 | 0.641 / 0.641 | | 0 | 0 |
| Article B | 1 | 10 | 0.998 / 0.998 | 0.946 / 0.946 | 0.815 / 0.815 | 0.768 / 0.768 | | 0 | 5 |
| ESC pp. 15, 38, 55 | 1 | 3 | 0.922 / 0.922 | 0.944 / 0.943 | 0.833 / 0.250 | 0.801 / 0.801 | figure 0.978 / 0.692 | 0 | 0 |
| COCIS pp. 14, 27, 51 | 1 | 3 | 0.925 / 0.941 | 0.970 / 0.966 | 0.667 / 0.667 | 0.688 / 0.750 | accents 0.864 / 0.909 | 1 correct | 1 |
| FMSI p. 2 | 1 | 1 | 0.984 / 0.984 | 0.998 / 0.998 | 0.125 / 0.125 | 0.970 / 0.970 | accents 0.971 / 0.971 | 0 | 0 |
| Article C | 2 | 12 | 0.947 / 0.947 | 0.968 / 0.967 | 0.718 / 0.718 | 0.875 / 0.876 | | 1 correct | 5 |
| Article D | 2 | 14 | 0.995 / 0.995 | 0.954 / 0.954 | 1.000 / 1.000 | 0.597 / 0.597 | | 0 | 6 |
| Article E | 2 | 6 | 0.999 / 0.999 | 0.974 / 0.973 | | 0.658 / 0.658 | | 1 correct | 1 |
| ESC pp. 16, 33, 41 | 2 | 3 | 0.962 / 0.912 | 0.983 / 0.977 | 0.389 / 0.389 | 0.928 / 0.696 | chart 1.000 / 0.679 | 0 | 0 |
| COCIS pp. 40, 42, 43, 45 | 2 | 4 | 0.943 / 0.943 | 0.982 / 0.982 | 0.550 / 0.550 | 0.538 / 0.538 | accents 0.956 / 0.956 | 0 | 0 |
| FMSI pp. 34-35 | 2 | 2 | 0.971 / 0.971 | 0.971 / 0.971 | 0.500 / 0.500 | 0.549 / 0.549 | accents 0.980 / 0.980 | 0 | 0 |

M = maximum level, A = accurate level.

Paired comparison over the 11 documents (better / same / worse for the maximum level):

| Measure | Better | Same | Worse | Mean difference | Wilcoxon |
|---|---|---|---|---|---|
| text | 1 | 9 | 1 | +0.003 | p = 1.0 |
| W_prec | 6 | 5 | 0 | +0.001 | p = 0.031 |
| rows | 1 | 9 | 0 | +0.058 | p = 1.0 |
| numbers | 1 | 8 | 2 | +0.015 | p = 1.0 |
| accents (4 documents) | 0 | 3 | 1 | −0.011 | p = 1.0 |
| figure and charts (3 measures, ESC) | 2 | 1 | 0 | | |

- **Where the maximum level gains**: the text inside figures and charts (ESC diagram from 0.69 to 0.98, numbers of
  the ESC chart on p. 16 from 0.68 to 1.00), and with it the rows and numbers of those pages.
- **The question MinerU skips** (COCIS questionnaire, sudden death in the family): the maximum level inserts it whole
  in its place; the accurate level lists it at the end. The lower recall of the maximum level on that document comes
  from the page's running head, which the accurate level lists among the possibly missing passages and which the
  reference contains: the maximum level never inserts running heads. It is a single line, but it holds the year 2023
  and the word "idoneità": on its own it also explains the lower numbers (−0.062, that is 1 word in 16) and accents
  (−0.045, 1 word in 22) of that document.
- **Errors**: 3 added passages in all, all correct (the COCIS question, a journal's header, a licence note); no
  accent corrected, because no word needed one with two concordant readings; 18 marks on 66 pages (0.27 per page),
  almost all on numbers written next to figures that only MinerU read.
- With 6 non-zero pairs the smallest possible p value is 0.031: the precision of the maximum level is consistently a
  little higher, but the difference is one thousandth.

## 6. Times

| Engine | Seconds per page | Seconds per figure |
|---|---|---|
| MinerU 4.4.6 | 19.9 | |
| Docling + RapidOCR | 5.1 | |
| LightOnOCR-2 | 45.9 | 23.0 |
| Marker 2.2.1 | 1.1 | 0.8 |

Sum of the readings: fast level about 5 s per page; accurate level about 25 s; maximum level about 72 s per page plus
about 24 s per figure. The 66 pages of the bench (36 figures) took 93 minutes in all.

A complete conversion at the maximum level, measured in the final tests, costs more than the sum of the readings:
article A (8 pages, 11 figures) took 958 s, that is 16 minutes, against 814 s for the readings alone in the bench; the
rest goes into starting the engines, preparing the pages and comparing. The largest engine used 3.4 GB of memory. In
practice: about 2 minutes per page of an article with figures.

## 7. Rules changed during the tests

The defects were found by looking at real outputs; each one was reproduced by an automatic test before it was fixed.

1. The copy to insert is chosen among the readings without internal repetitions: Docling writes a merged cell in
   every column, so the COCIS question appeared twice.
2. A passage whose ends were decided by the alignment alone starts at the beginning of its sentence or cell and stops
   before the next cell: the COCIS question was being inserted without its first eight words.
3. A fragment shorter than 6 words is not extended to its sentence (found in set 2: a single symbol, β, caused a
   whole sentence to be inserted again).
4. The image placeholder with the word "image" that LightOnOCR writes after every figure is left out of the
   comparison (set 2: a caption was inserted twice).
5. The text of a figure changes only with two readable readings that agree at least in part (set 2: on an ECG trace
   LightOnOCR described a photograph of a rock that is not there).

Rules 3, 4 and 5 came from documents of set 2: for them the confirmation on set 2 is not independent.

## 8. Final tests on the Mac

| Test | Result |
|---|---|
| Maximum level on a test page, with the network and inside a macOS sandbox that forbids every connection (`sandbox-exec`) | same Markdown, exit code 0 |
| Each of the four engines made to fail in turn | exit code 5; the sheet names the missing engine (4 of 4) |
| PNG image, HEIC photo, mixed PDF (digital, scan, digital) at the fast and accurate levels; mixed PDF at the maximum level | exit code 0; pages in the right order |
| Scan with the scanner's OCR layer | accurate level succeeded (OCR redone); at the fast level AnyDoc refused the page (exit code 3): fixed, Docling now reads the existing layer |
| Article A at the maximum level | 958 s, at most 3.4 GB of memory, exit code 0 |
| 7 born-digital PDFs (6 to 162 pages), new version against the installed version | identical byte for byte |
| 2 scans at the accurate level, new version against the installed version | identical byte for byte |
| Installed skill, before and after the tests | unchanged |

## 9. Limits

- Few documents (11) and a single real omission by MinerU: the thresholds are not estimated from the data.
- Scans simulated from born-digital PDFs: no folded pages, stains, stamps or handwriting.
- Imperfect references: the text layer of the guidelines contains the running heads; the articles' XML does not
  contain the text inside figures, so the figure text counts as imprecision.
- The accent corrections were not put to the test: none was needed.
- For most marks the reference cannot tell whether the marked number was right.
- Times measured on a single Mac (M2, 16 GB).
