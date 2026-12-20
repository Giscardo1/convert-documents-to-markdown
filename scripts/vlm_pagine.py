"""LightOnOCR-2 through Docling's vision pipeline, page by page: vlm_pagine.py OUT.json IN [IN ...]
Writes {IN: {page: Markdown}} (PDFs and images). Runs with the skill's .venv-vlm Python; models only from the local
cache, never downloaded. Exit 1 if no input could be read."""
import json
import os
import sys

for _k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY", "DO_NOT_TRACK"):
    os.environ.setdefault(_k, "1")

REVISIONE = "16e06849ba5c689f782473651914d6613d25d884"   # mlx-community/LightOnOCR-2-1B-bf16 as tested (20/12/2026)


def converter():
    from docling.datamodel import vlm_model_specs
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import VlmPipelineOptions
    from docling.document_converter import DocumentConverter, ImageFormatOption, PdfFormatOption
    from docling.pipeline.vlm_pipeline import VlmPipeline
    opts = VlmPipelineOptions(vlm_options=vlm_model_specs.LIGHTONOCR_MLX.model_copy(update={"revision": REVISIONE}))
    return DocumentConverter(format_options={
        InputFormat.PDF: PdfFormatOption(pipeline_cls=VlmPipeline, pipeline_options=opts),
        InputFormat.IMAGE: ImageFormatOption(pipeline_cls=VlmPipeline, pipeline_options=opts)})


def main(argv):
    out, files = argv[1], argv[2:]
    conv, res, ok = converter(), {}, 0
    for f in files:
        try:
            doc = conv.convert(f).document
            res[f] = {str(p): doc.export_to_markdown(page_no=p) for p in sorted(doc.pages)}
            ok += 1
        except Exception as e:   # one unreadable crop must not lose the others
            print(f"{os.path.basename(f)}: {type(e).__name__}: {str(e)[:200]}", file=sys.stderr)
            res[f] = {}
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
