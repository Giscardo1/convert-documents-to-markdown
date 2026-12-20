# Third-party software and models

This repository contains only the wrapper code (Apache-2.0, see `LICENSE`). None of the engines below is
redistributed here: `installa.command` installs each one from its official source (PyPI, npm, Hugging Face) into the
skill's own environments, and each stays under its own licence. Check those licences before any commercial use:
two of them have conditions beyond their base licence.

| Component | Version | Used for | Licence | Conditions to note |
|---|---|---|---|---|
| Docling (docling-project) | 2.159.1 | born-digital PDFs; RapidOCR and LightOnOCR-2 pipelines | MIT | none |
| Docling layout and TableFormer models (`docling-project/docling-layout-heron`, `docling-project/docling-models`) | as downloaded | layout and tables | Apache-2.0 (models) / CDLA-Permissive-2.0 or Apache-2.0 (docling-models) | none |
| RapidOCR | 3.10.1 | fast level, second reading, figure text | Apache-2.0 | PP-OCRv5 models from PaddleOCR, Apache-2.0 |
| ONNX Runtime | 1.32.0 | RapidOCR inference | MIT | none |
| MinerU (OpenDataLab) | 4.4.6 | accurate level, guide text of the maximum level | MinerU Open Source License: Apache-2.0 with additional terms | a separate commercial licence is required when you and your affiliates exceed 100 million monthly active users or USD 20 million of monthly revenue; an online service built on MinerU must state that it uses MinerU |
| MinerU2.5-Pro-2605-1.2B (vision-language model, GGUF) | as downloaded | MinerU's page reading | Apache-2.0 | none |
| MinerU pipeline models (layout, formulas, OCR) | as downloaded by `mineru-kit models download` | MinerU | as stated in each model's source | check the model cards |
| LightOnOCR-2-1B (LightOn), MLX conversion `mlx-community/LightOnOCR-2-1B-bf16` | revision 16e0684 (pinned) | one reading of the maximum level, figure text | Apache-2.0 | none |
| MLX, mlx-vlm | 0.33.0, 0.8.5 | LightOnOCR-2 inference on Apple silicon | MIT | none |
| Marker (Datalab) `marker-pdf` and `surya-ocr` | 2.2.1, 0.24.1 | one reading of the maximum level, figure text | Apache-2.0 (code) | none for the code |
| Indra OCR models (`datalab-to/indra-ocr`, used by Marker) | indra-ocr 1.3.1 | Marker's OCR | AI Pubs Open RAIL-M Licence, modified by Datalab | not usable for any purpose by an organisation (or the user's employer) with more than USD 5 million of gross revenue in the prior year or more than USD 5 million of funding raised, except for personal use or research; nor by anyone offering a product competing with Datalab's; use restrictions of the RAIL licence apply. Commercial licences: https://www.datalab.to/ |
| AnyDoc (Firecrawl) | 0.2.5 | Office formats, EPUB, CSV; fallback | MIT | needs Node.js |
| pypdfium2 (PDFium) | 5.15.2 | PDF checks and page extraction | BSD-3-Clause and Apache-2.0 | none |
| poppler (pdftotext, pdfinfo, pdfimages) | system | page check | GPL-2.0 or later | used as separate programs, not linked |
| PyTorch, Transformers and the other dependencies | pinned in `requisiti-*.txt` | engines | their own licences (mostly BSD, MIT, Apache-2.0) | see each package's metadata |

If the Indra OCR condition applies to you, install without Marker (`SENZA_MARKER=1 ./installa.command`; on an existing
installation run it again the same way, then delete the skill's `.venv-marker` folder and the `datalab-to/indra-ocr`
model from the Hugging Face cache): the maximum level then runs with the other three readings, which are enough for
its rules (each change needs two concordant readings); the control sheet says that Marker is not installed and the
exit code stays 0.

Sources checked on 20 December 2026: the licence files installed with each package (`*.dist-info`), MinerU's
`LICENSE.md`, the Indra OCR `MODEL_LICENSE` and the Hugging Face model cards of LightOnOCR-2, MinerU2.5-Pro and the
Docling models.
