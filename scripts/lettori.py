"""The four OCR readers of the maximum level, each run as a separate process in its own environment, one after the
other; every result is cached as JSON (a long document is never read twice). Standard library only (Python 3.9).

leggi(nome, src, cartella, tmp, figure_dir) -> {"pagine": {page: md}} for rapidocr, lightonocr, marker;
                                              {"md": text after mineru_post, "figure": [saved figure files]} for mineru;
                                              plus "secondi", "versione", "sha256".
OCR_MASSIMA_GUASTO=name1,name2 makes those readers fail; OCR_MASSIMA_LETTURE_FINTE=DIR loads DIR/<name>.json instead of
running anything (tests); a missing file there is a failed reader.
"""
import glob
import hashlib
import json
import os
import subprocess
import tempfile
import time

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(SKILL, "scripts")
PY = {"base": os.path.join(SKILL, ".venv", "bin", "python"),
      "vlm": os.path.join(SKILL, ".venv-vlm", "bin", "python"),
      "marker": os.path.join(SKILL, ".venv-marker", "bin", "python")}
LETTORI = ("mineru", "rapidocr", "lightonocr", "marker")
SENZA_MARKER = os.path.join(SKILL, ".senza-marker")   # written by installa.command with SENZA_MARKER=1 (licence)
VERSIONI = {"mineru": "MinerU 4.4.6", "rapidocr": "Docling 2.159.1 + RapidOCR 3.10.1",
            "lightonocr": "LightOnOCR-2-1B (MLX)", "marker": "Marker 2.2.1"}
OFFLINE = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1",
           "MINERU_TELEMETRY_DISABLED": "1", "MINERU_MODEL_SOURCE": "local", "TOKENIZERS_PARALLELISM": "false"}
SEPARATORE = "-" * 48   # Marker's page separator with paginate_output: "{page_id}" + 48 dashes


class LetturaFallita(Exception):
    def __init__(self, nome, motivo):
        super().__init__(f"{nome}: {motivo}")
        self.nome, self.motivo = nome, motivo


def esclusi():
    """Readers left out on purpose at installation: Marker when installed with SENZA_MARKER=1."""
    return ("marker",) if os.path.exists(SENZA_MARKER) else ()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dividi_marker(md):
    """Marker's paginated Markdown -> {page from 1: text}."""
    out, cur, buf = {}, None, []
    for line in md.split("\n"):
        s = line.strip()
        if s.startswith("{") and s.endswith("}" + SEPARATORE) and s[1:s.index("}")].isdigit():
            if cur is not None:
                out[cur] = "\n".join(buf).strip()
            cur, buf = int(s[1:s.index("}")]) + 1, []
        else:
            buf.append(line)
    if cur is not None:
        out[cur] = "\n".join(buf).strip()
    elif md.strip():
        out[1] = md.strip()
    return out


def _env():
    e = dict(os.environ)
    e.update(OFFLINE)
    return e


def _run(nome, cmd, timeout=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, env=_env(), timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise LetturaFallita(nome, f"{type(e).__name__}: {e}"[:300])
    if r.returncode != 0:
        raise LetturaFallita(nome, ((r.stderr or "").strip().splitlines() or [f"exit {r.returncode}"])[-1][:300])
    return r


def _pagine_json(nome, path, chiave=None):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        raise LetturaFallita(nome, f"no output ({type(e).__name__})")
    if chiave is not None:
        d = d.get(chiave) or {}
    return {int(k): v for k, v in d.items()}


def _mineru(src, tmp, figure_dir):
    import converti   # the skill's own MinerU runner and figure step (imported here: converti imports this module)
    res, _secs = converti.run_mineru([("0", src)], tmp)
    md, err = res.get("0", (None, "not run"))
    if not md:
        raise LetturaFallita("mineru", err or "no output")
    work = os.path.join(tmp, "mineru_post.md")
    if figure_dir:
        dst = os.path.join(os.path.dirname(figure_dir), os.path.basename(figure_dir)[:-len("_figure")] + ".md")
    else:
        dst = os.path.join(tmp, "senza_figure.md")
    converti.mineru_post(md, work, dst, bool(figure_dir), True)
    with open(work, encoding="utf-8") as f:
        text = f.read()
    figs = sorted(glob.glob(os.path.join(figure_dir, "figure_*"))) if figure_dir else []
    return {"md": text, "figure": figs}


def _esegui(nome, src, tmp, figure_dir=None):
    """Run one reader on src (a PDF or an image). Raises LetturaFallita."""
    if nome == "mineru":
        return _mineru(src, tmp, figure_dir)
    if nome == "rapidocr":
        out = os.path.join(tmp, "rapidocr.md")
        _run(nome, [PY["base"], os.path.join(SCRIPTS, "docling_md.py"), "--senza-testo-figure", "--per-pagina",
                    "--ocr", "force", src, out])
        return {"pagine": _pagine_json(nome, out + ".pagine.json")}
    if nome in ("lightonocr", "marker"):
        out = os.path.join(tmp, nome + ".json")
        script, py = ("vlm_pagine.py", PY["vlm"]) if nome == "lightonocr" else ("marker_pagine.py", PY["marker"])
        _run(nome, [py, os.path.join(SCRIPTS, script), out, src])
        pages = _pagine_json(nome, out, src)
        if not any((v or "").strip() for v in pages.values()):
            raise LetturaFallita(nome, "no text read")
        return {"pagine": pages}
    raise LetturaFallita(nome, "unknown reader")


def _guasto(nome):
    return nome in (os.environ.get("OCR_MASSIMA_GUASTO") or "").split(",")


def leggi(nome, src, cartella, tmp, figure_dir=None):
    """One reading of src by nome, from the cache cartella/<nome>.json when it belongs to the same file."""
    if _guasto(nome):
        raise LetturaFallita(nome, "failure simulated (OCR_MASSIMA_GUASTO)")
    finte = os.environ.get("OCR_MASSIMA_LETTURE_FINTE")
    if finte:
        r = dict(_carica(os.path.join(finte, nome + ".json"), nome))
        r.setdefault("pagine", {})
        return r
    h = sha256(src)
    cache = os.path.join(cartella, nome + ".json")
    if os.path.exists(cache):
        try:
            r = _carica(cache, nome)
            if r.get("sha256") == h:
                return r
        except LetturaFallita:
            pass
    t0 = time.time()
    work = tempfile.mkdtemp(prefix=nome + "-", dir=tmp)
    try:
        r = _esegui(nome, src, work, figure_dir)
    except (OSError, ValueError, RuntimeError, KeyError) as e:   # any other failure of one reader: a missing reading
        raise LetturaFallita(nome, f"{type(e).__name__}: {e}"[:300])
    r.update(secondi=round(time.time() - t0, 1), versione=VERSIONI.get(nome, nome), sha256=h)
    os.makedirs(cartella, exist_ok=True)
    with open(cache, "w", encoding="utf-8") as f:
        json.dump(dict(r, pagine={str(k): v for k, v in r.get("pagine", {}).items()}), f, ensure_ascii=False)
    return r


def _carica(path, nome):
    try:
        with open(path, encoding="utf-8") as f:
            r = json.load(f)
    except (OSError, ValueError) as e:
        raise LetturaFallita(nome, f"no recorded reading ({type(e).__name__})")
    if "pagine" in r:
        r["pagine"] = {int(k): v for k, v in r["pagine"].items()}
    return r


def leggi_immagini(nome, imgs, tmp):
    """Read several figure crops with one process of lightonocr or marker -> {img: text}."""
    if _guasto(nome):
        raise LetturaFallita(nome, "failure simulated (OCR_MASSIMA_GUASTO)")
    if not imgs:
        return {}
    out = os.path.join(tempfile.mkdtemp(prefix=nome + "-fig-", dir=tmp), "figure.json")
    script, py = ("vlm_pagine.py", PY["vlm"]) if nome == "lightonocr" else ("marker_pagine.py", PY["marker"])
    _run(nome, [py, os.path.join(SCRIPTS, script), out] + list(imgs))
    try:
        with open(out, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        raise LetturaFallita(nome, f"no output ({type(e).__name__})")
    return {img: "\n\n".join(v for _, v in sorted((int(k), v) for k, v in (d.get(img) or {}).items())) for img in imgs}


def leggi_immagine(nome, img, tmp):
    return leggi_immagini(nome, [img], tmp)[img]
