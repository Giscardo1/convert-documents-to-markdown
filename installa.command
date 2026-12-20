#!/bin/bash
# Installa la skill convert-documents-to-markdown per Claude Code (~/.claude/skills) con i suoi quattro ambienti
# Python e i modelli, scaricati una volta sola: dopo, la skill lavora senza rete.
# Installs the skill for Claude Code with its four Python environments and models (downloaded once; then offline).
#
# Requisiti / requirements: Mac con Apple silicon, macOS 14+, circa 15 GB liberi, rete durante l'installazione;
# uv e poppler (installati con Homebrew se mancano); Node.js 20+ solo per i formati Office (facoltativo).
# Doppio clic per lanciarlo (la prima volta: tasto destro > Apri). Double-click to run (first time: right-click > Open).
# Una skill gia' installata va in ~/.claude/skills-vecchie con la data; i suoi ambienti si riusano se hanno le
# stesse versioni. An installed copy is moved to ~/.claude/skills-vecchie; its environments are reused if identical.

set -u
QUI="$(cd "$(dirname "$0")" && pwd -P)"      # la cartella della skill: questo script sta dentro
NOME="convert-documents-to-markdown"
DEST="$HOME/.claude/skills/$NOME"
STAMP="$(date +%Y%m%d-%H%M%S)"
TMP="$(mktemp -d)"
OK=(); KO=()
fine() { rm -rf "$TMP"; echo; echo "Riuscito / done: ${OK[*]:-niente}"; [ ${#KO[@]} -gt 0 ] && printf 'Non riuscito / failed: %s\n' "${KO[@]}"; read -r -p "Invio per chiudere / Enter to close "; exit "${1:-0}"; }

echo "== 1/6 Controlli / checks"
[ "$(uname -m)" = "arm64" ] || { KO+=("serve un Mac con Apple silicon / Apple silicon required"); fine 1; }
[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 14 ] 2>/dev/null || { KO+=("serve macOS 14 o successivo / macOS 14+ required"); fine 1; }
[ -f "$QUI/scripts/converti.py" ] || { KO+=("manca scripts/converti.py accanto a questo script"); fine 1; }
[ -x /opt/homebrew/bin/brew ] && eval "$(/opt/homebrew/bin/brew shellenv)"
command -v uv >/dev/null || { command -v brew >/dev/null && brew install uv; }
command -v uv >/dev/null || { KO+=("manca uv: https://docs.astral.sh/uv/ oppure brew install uv"); fine 1; }
command -v pdftotext >/dev/null || { command -v brew >/dev/null && brew install poppler; }
command -v pdftotext >/dev/null && OK+=("poppler") || KO+=("manca poppler (brew install poppler): controllo delle pagine non disponibile")
LIBERI=$(df -g "$HOME" | awk 'NR==2 {print $4}')
[ "${LIBERI:-0}" -ge 15 ] || echo "  Attenzione: ${LIBERI:-?} GB liberi; ne servono circa 15 / about 15 GB needed"

echo "== 2/6 Copia della skill / copying the skill"
VENVS=".venv .venv-mineru .venv-vlm .venv-marker"
if [ "$QUI" != "$(cd "$DEST" 2>/dev/null && pwd -P)" ]; then
  if [ -e "$DEST" ]; then
    mkdir -p "$HOME/.claude/skills-vecchie"
    VECCHIA="$HOME/.claude/skills-vecchie/$NOME-$STAMP"
    mv "$DEST" "$VECCHIA" && echo "  versione precedente in $VECCHIA"
  fi
  mkdir -p "$DEST"
  rsync -a --exclude ".git" --exclude ".venv*" --exclude ".superpowers" --exclude "__pycache__" --exclude "tests/fixture" \
    "$QUI/" "$DEST/" && OK+=("skill copiata in $DEST") || { KO+=("copia non riuscita"); fine 1; }
  for v in $VENVS; do   # ambienti della versione precedente: si riusano se le versioni fissate sono le stesse
    [ -n "${VECCHIA:-}" ] && [ -x "$VECCHIA/$v/bin/python" ] || continue
    req="requisiti-docling.txt"; case $v in .venv-mineru) req=requisiti-mineru.txt;; .venv-vlm) req=requisiti-vlm.txt;; .venv-marker) req=requisiti-marker.txt;; esac
    if [ -f "$DEST/$req" ] && diff -q <(uv pip freeze --python "$VECCHIA/$v/bin/python" 2>/dev/null | sort) <(sort "$DEST/$req") >/dev/null; then
      mv "$VECCHIA/$v" "$DEST/$v" && echo "  $v riusato (stesse versioni)"
    fi
  done
else
  OK+=("skill gia' nella sua cartella")
fi
cd "$DEST" || fine 1

echo "== 3/6 Ambienti Python con versioni fissate / pinned Python environments (uv)"
crea() { # cartella requisiti
  [ -x "$1/bin/python" ] && return 0
  uv venv -q --python 3.12 "$1" && uv pip install -q --python "$1/bin/python" -r "$2"
}
crea .venv requisiti-docling.txt && OK+=("Docling + RapidOCR") || KO+=("ambiente Docling (.venv)")
crea .venv-mineru requisiti-mineru.txt && OK+=("MinerU") || KO+=("ambiente MinerU (.venv-mineru)")
crea .venv-vlm requisiti-vlm.txt && OK+=("LightOnOCR-2") || KO+=("ambiente LightOnOCR-2 (.venv-vlm)")
if [ -n "${SENZA_MARKER:-}" ]; then   # SENZA_MARKER=1 ./installa.command: Marker's model licence (THIRD_PARTY_LICENSES.md)
  touch .senza-marker   # the maximum level reads with the other three and says so in its control sheet
  echo "  Marker non installato (SENZA_MARKER): il livello massimo usera' tre letture"
else
  rm -f .senza-marker
  crea .venv-marker requisiti-marker.txt && OK+=("Marker") || KO+=("ambiente Marker (.venv-marker)")
fi

echo "== 4/6 Modelli, una volta sola / models, downloaded once (circa 9 GB)"
printf 'Prova di installazione: frequenza 58 battiti al minuto, pressione 120/80 mmHg.\n' > "$TMP/prova.txt"
/usr/sbin/cupsfilter "$TMP/prova.txt" > "$TMP/prova.pdf" 2>/dev/null
.venv/bin/python - "$TMP/prova.png" <<'EOF' 2>/dev/null   # an image with large type: a fair OCR test
import sys
from PIL import Image, ImageDraw, ImageFont
img = Image.new("RGB", (1400, 500), "white")
try:
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 44)
except OSError:
    font = ImageFont.load_default()
ImageDraw.Draw(img).text((60, 200), "Prova di installazione: frequenza 58 battiti al minuto.", fill="black", font=font)
img.save(sys.argv[1])
EOF
RETE="HF_HUB_OFFLINE=0 TRANSFORMERS_OFFLINE=0 HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1"
if env $RETE .venv/bin/python scripts/docling_md.py --ocr off "$TMP/prova.pdf" "$TMP/prova.md" >/dev/null 2>&1; then
  OK+=("modelli Docling")
else KO+=("modelli Docling (serve la rete)"); fi
if .venv/bin/python -c "from rapidocr import RapidOCR, LangDet, LangRec, ModelType, OCRVersion; RapidOCR(params={'Det.ocr_version': OCRVersion.PPOCRV5, 'Det.lang_type': LangDet.CH, 'Det.model_type': ModelType.MOBILE, 'Rec.ocr_version': OCRVersion.PPOCRV5, 'Rec.lang_type': LangRec.LATIN, 'Rec.model_type': ModelType.MOBILE})" >/dev/null 2>&1; then
  OK+=("modelli RapidOCR")
else KO+=("modelli RapidOCR (serve la rete)"); fi
export MINERU_TELEMETRY_DISABLED=1
prova_mineru() { rm -rf "$TMP/mineru"; MINERU_MODEL_SOURCE=local HF_HUB_OFFLINE=1 .venv-mineru/bin/mineru-kit parse "$TMP/prova.png" -o "$TMP/mineru" --ocr-mode ocr --tier standard >/dev/null 2>&1 && [ -s "$TMP/mineru/prova.md" ]; }
if prova_mineru || { .venv-mineru/bin/mineru-kit models download --tier standard --source huggingface && prova_mineru; }; then
  OK+=("modelli MinerU")
else KO+=("modelli MinerU (circa 2 GB; serve la rete)"); fi
if env $RETE .venv-vlm/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('mlx-community/LightOnOCR-2-1B-bf16', revision='16e06849ba5c689f782473651914d6613d25d884')" >/dev/null 2>&1; then
  OK+=("modello LightOnOCR-2")
else KO+=("modello LightOnOCR-2 (circa 2 GB; serve la rete)"); fi
if [ -n "${SENZA_MARKER:-}" ]; then :
elif env $RETE .venv-marker/bin/python scripts/marker_pagine.py "$TMP/marker.json" "$TMP/prova.pdf" >/dev/null 2>&1; then
  OK+=("modelli Marker")
else KO+=("modelli Marker (serve la rete)"); fi

echo "== 5/6 AnyDoc per i formati Office (facoltativo / optional)"
if command -v npx >/dev/null && npx -y @firecrawl/anydoc@0.2.5 --help >/dev/null 2>&1; then OK+=("AnyDoc")
else KO+=("AnyDoc: manca Node.js 20+ (brew install node); Word, PowerPoint ed Excel non saranno convertiti"); fi

echo "== 6/6 Prova finale senza rete / final offline test"
if CONVERTI_NO_DIALOG=1 python3 scripts/converti.py "$TMP/prova.png" -o "$TMP/finale.md" --livello veloce >/dev/null 2>&1 \
   && grep -q "58" "$TMP/finale.md"; then
  OK+=("prova finale")
else KO+=("prova finale: guarda i messaggi sopra"); fi
echo "In Claude Code la skill si chiama $NOME: chiedi per esempio «converti in Markdown questo PDF»."
fine 0
