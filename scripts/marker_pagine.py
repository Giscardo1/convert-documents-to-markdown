"""Marker with OCR forced, page by page: marker_pagine.py OUT.json IN [IN ...] -> {IN: {page: Markdown}}.
Runs with the skill's .venv-marker Python; models only from the local cache; images are not extracted.
Exit 1 if no input could be read."""
import json
import os
import sys

for _k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY", "DO_NOT_TRACK"):
    os.environ.setdefault(_k, "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lettori import dividi_marker  # noqa: E402  (standard library only)


def converter():
    from marker.config.parser import ConfigParser
    from marker.converters.pdf import PdfConverter
    from marker.models import create_model_dict
    cp = ConfigParser({"output_format": "markdown", "force_ocr": True, "paginate_output": True,
                       "disable_image_extraction": True})
    return PdfConverter(config=cp.generate_config_dict(), artifact_dict=create_model_dict(),
                        processor_list=cp.get_processors(), renderer=cp.get_renderer(),
                        llm_service=cp.get_llm_service())


def main(argv):
    out, files = argv[1], argv[2:]
    conv, res, ok = converter(), {}, 0
    for f in files:
        try:
            res[f] = {str(k): v for k, v in dividi_marker(conv(f).markdown).items()}
            ok += 1
        except Exception as e:   # one unreadable crop must not lose the others
            print(f"{os.path.basename(f)}: {type(e).__name__}: {str(e)[:200]}", file=sys.stderr)
            res[f] = {}
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
