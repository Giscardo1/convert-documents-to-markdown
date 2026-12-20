#!/bin/bash
# Installs the convert-documents-to-markdown skill for Claude Code (~/.claude/skills) with its four Python
# environments and its models, downloaded once: after that the skill works offline.
#
# Requirements: a Mac with Apple silicon, macOS 14+, about 15 GB free, network during installation; uv and poppler
# (installed with Homebrew if missing); Node.js 20+ only for the Office formats (optional).
# Double-click to run it (the first time: right-click > Open).
# An installed copy is moved to ~/.claude/skills-old with the date; its environments are reused when their pinned
# versions are the same.

set -u
HERE="$(cd "$(dirname "$0")" && pwd -P)"      # the skill's folder: this script lives in it
NAME="convert-documents-to-markdown"
DEST="$HOME/.claude/skills/$NAME"
STAMP="$(date +%Y%m%d-%H%M%S)"
TMP="$(mktemp -d)"
OK=(); KO=()
finish() { rm -rf "$TMP"; echo; echo "Done: ${OK[*]:-nothing}"; [ ${#KO[@]} -gt 0 ] && printf 'Failed: %s\n' "${KO[@]}"; read -r -p "Press Enter to close "; exit "${1:-0}"; }

echo "== 1/6 Checks"
[ "$(uname -m)" = "arm64" ] || { KO+=("a Mac with Apple silicon is required"); finish 1; }
[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 14 ] 2>/dev/null || { KO+=("macOS 14 or later is required"); finish 1; }
[ -f "$HERE/scripts/convert.py" ] || { KO+=("scripts/convert.py is missing next to this script"); finish 1; }
[ -x /opt/homebrew/bin/brew ] && eval "$(/opt/homebrew/bin/brew shellenv)"
command -v uv >/dev/null || { command -v brew >/dev/null && brew install uv; }
command -v uv >/dev/null || { KO+=("uv is missing: https://docs.astral.sh/uv/ or brew install uv"); finish 1; }
command -v pdftotext >/dev/null || { command -v brew >/dev/null && brew install poppler; }
command -v pdftotext >/dev/null && OK+=("poppler") || KO+=("poppler is missing (brew install poppler): no page check")
FREE=$(df -g "$HOME" | awk 'NR==2 {print $4}')
[ "${FREE:-0}" -ge 15 ] || echo "  Warning: ${FREE:-?} GB free; about 15 GB are needed"

echo "== 2/6 Copying the skill"
VENVS=".venv .venv-mineru .venv-vlm .venv-marker"
if [ "$HERE" != "$(cd "$DEST" 2>/dev/null && pwd -P)" ]; then
  if [ -e "$DEST" ]; then
    mkdir -p "$HOME/.claude/skills-old"
    OLD="$HOME/.claude/skills-old/$NAME-$STAMP"
    mv "$DEST" "$OLD" && echo "  previous version moved to $OLD"
  fi
  mkdir -p "$DEST"
  rsync -a --exclude ".git" --exclude ".venv*" --exclude ".superpowers" --exclude "__pycache__" --exclude "tests/fixture" \
    "$HERE/" "$DEST/" && OK+=("skill copied to $DEST") || { KO+=("copy failed"); finish 1; }
  for v in $VENVS; do   # environments of the previous version: reused when the pinned versions are the same
    [ -n "${OLD:-}" ] && [ -x "$OLD/$v/bin/python" ] || continue
    req="requirements-docling.txt"; case $v in .venv-mineru) req=requirements-mineru.txt;; .venv-vlm) req=requirements-vlm.txt;; .venv-marker) req=requirements-marker.txt;; esac
    if [ -f "$DEST/$req" ] && diff -q <(uv pip freeze --python "$OLD/$v/bin/python" 2>/dev/null | sort) <(sort "$DEST/$req") >/dev/null; then
      mv "$OLD/$v" "$DEST/$v" && echo "  $v reused (same versions)"
    fi
  done
else
  OK+=("skill already in its folder")
fi
cd "$DEST" || finish 1

echo "== 3/6 Python environments with pinned versions (uv)"
create() { # folder requirements
  [ -x "$1/bin/python" ] && return 0
  uv venv -q --python 3.12 "$1" && uv pip install -q --python "$1/bin/python" -r "$2"
}
create .venv requirements-docling.txt && OK+=("Docling + RapidOCR") || KO+=("Docling environment (.venv)")
create .venv-mineru requirements-mineru.txt && OK+=("MinerU") || KO+=("MinerU environment (.venv-mineru)")
create .venv-vlm requirements-vlm.txt && OK+=("LightOnOCR-2") || KO+=("LightOnOCR-2 environment (.venv-vlm)")
if [ -n "${NO_MARKER:-}" ]; then   # NO_MARKER=1 ./install.command: Marker's model licence (THIRD_PARTY_LICENSES.md)
  touch .no-marker   # the maximum level reads with the other three and says so in its control sheet
  echo "  Marker not installed (NO_MARKER): the maximum level will use three readings"
else
  rm -f .no-marker
  create .venv-marker requirements-marker.txt && OK+=("Marker") || KO+=("Marker environment (.venv-marker)")
fi

echo "== 4/6 Models, downloaded once (about 9 GB)"
printf 'Installation test: heart rate 58 beats per minute, blood pressure 120/80 mmHg.\n' > "$TMP/test.txt"
/usr/sbin/cupsfilter "$TMP/test.txt" > "$TMP/test.pdf" 2>/dev/null
.venv/bin/python - "$TMP/test.png" <<'EOF' 2>/dev/null   # an image with large type: a fair OCR test
import sys
from PIL import Image, ImageDraw, ImageFont
img = Image.new("RGB", (1400, 500), "white")
try:
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 44)
except OSError:
    font = ImageFont.load_default()
ImageDraw.Draw(img).text((60, 200), "Installation test: heart rate 58 beats per minute.", fill="black", font=font)
img.save(sys.argv[1])
EOF
NET="HF_HUB_OFFLINE=0 TRANSFORMERS_OFFLINE=0 HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1"
if env $NET .venv/bin/python scripts/docling_md.py --ocr off "$TMP/test.pdf" "$TMP/test.md" >/dev/null 2>&1; then
  OK+=("Docling models")
else KO+=("Docling models (network needed)"); fi
if .venv/bin/python -c "from rapidocr import RapidOCR, LangDet, LangRec, ModelType, OCRVersion; RapidOCR(params={'Det.ocr_version': OCRVersion.PPOCRV5, 'Det.lang_type': LangDet.CH, 'Det.model_type': ModelType.MOBILE, 'Rec.ocr_version': OCRVersion.PPOCRV5, 'Rec.lang_type': LangRec.LATIN, 'Rec.model_type': ModelType.MOBILE})" >/dev/null 2>&1; then
  OK+=("RapidOCR models")
else KO+=("RapidOCR models (network needed)"); fi
export MINERU_TELEMETRY_DISABLED=1
test_mineru() { rm -rf "$TMP/mineru"; MINERU_MODEL_SOURCE=local HF_HUB_OFFLINE=1 .venv-mineru/bin/mineru-kit parse "$TMP/test.png" -o "$TMP/mineru" --ocr-mode ocr --tier standard >/dev/null 2>&1 && [ -s "$TMP/mineru/test.md" ]; }
if test_mineru || { .venv-mineru/bin/mineru-kit models download --tier standard --source huggingface && test_mineru; }; then
  OK+=("MinerU models")
else KO+=("MinerU models (about 2 GB; network needed)"); fi
if env $NET .venv-vlm/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('mlx-community/LightOnOCR-2-1B-bf16', revision='16e06849ba5c689f782473651914d6613d25d884')" >/dev/null 2>&1; then
  OK+=("LightOnOCR-2 model")
else KO+=("LightOnOCR-2 model (about 2 GB; network needed)"); fi
if [ -n "${NO_MARKER:-}" ]; then :
elif env $NET .venv-marker/bin/python scripts/marker_pages.py "$TMP/marker.json" "$TMP/test.pdf" >/dev/null 2>&1; then
  OK+=("Marker models")
else KO+=("Marker models (network needed)"); fi

echo "== 5/6 AnyDoc for the Office formats (optional)"
if command -v npx >/dev/null && npx -y @firecrawl/anydoc@0.2.5 --help >/dev/null 2>&1; then OK+=("AnyDoc")
else KO+=("AnyDoc: Node.js 20+ is missing (brew install node); Word, PowerPoint and Excel files will not be converted"); fi

echo "== 6/6 Final offline test"
if CONVERT_NO_DIALOG=1 python3 scripts/convert.py "$TMP/test.png" -o "$TMP/final.md" --level fast >/dev/null 2>&1 \
   && grep -q "58" "$TMP/final.md"; then
  OK+=("final test")
else KO+=("final test: see the messages above"); fi
echo "In Claude Code the skill is called $NAME: ask for example “convert this PDF to Markdown”."
finish 0
