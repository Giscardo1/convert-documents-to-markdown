"""The four OCR readers of the maximum level, each run as a separate process in its own environment, one after the
other; every result is cached as JSON (a long document is never read twice). Standard library only (Python 3.9).

read(name, src, folder, tmp, figure_dir) -> {"pages": {page: md}} for rapidocr, lightonocr, marker;
                                            {"md": text after mineru_post, "figures": [saved figure files]} for mineru;
                                            plus "seconds", "version", "sha256".
OCR_MAXIMUM_FAILURE=name1,name2 makes those readers fail; OCR_MAXIMUM_FAKE_READINGS=DIR loads DIR/<name>.json instead
of running anything (tests); a missing file there is a failed reader.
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
READERS = ("mineru", "rapidocr", "lightonocr", "marker")
NO_MARKER = os.path.join(SKILL, ".no-marker")   # written by install.command with NO_MARKER=1 (licence)
VERSIONS = {"mineru": "MinerU 4.4.6", "rapidocr": "Docling 2.159.1 + RapidOCR 3.10.1",
            "lightonocr": "LightOnOCR-2-1B (MLX)", "marker": "Marker 2.2.1"}
OFFLINE = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1",
           "MINERU_TELEMETRY_DISABLED": "1", "MINERU_MODEL_SOURCE": "local", "TOKENIZERS_PARALLELISM": "false"}
SEPARATOR = "-" * 48   # Marker's page separator with paginate_output: "{page_id}" + 48 dashes


class ReadingFailed(Exception):
    def __init__(self, name, reason):
        super().__init__(f"{name}: {reason}")
        self.name, self.reason = name, reason


def excluded():
    """Readers left out on purpose at installation: Marker when installed with NO_MARKER=1."""
    return ("marker",) if os.path.exists(NO_MARKER) else ()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def split_marker(md):
    """Marker's paginated Markdown -> {page from 1: text}."""
    out, cur, buf = {}, None, []
    for line in md.split("\n"):
        s = line.strip()
        if s.startswith("{") and s.endswith("}" + SEPARATOR) and s[1:s.index("}")].isdigit():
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


def _run(name, cmd, timeout=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, env=_env(), timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ReadingFailed(name, f"{type(e).__name__}: {e}"[:300])
    if r.returncode != 0:
        raise ReadingFailed(name, ((r.stderr or "").strip().splitlines() or [f"exit {r.returncode}"])[-1][:300])
    return r


def _pages_json(name, path, word_key=None):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        raise ReadingFailed(name, f"no output ({type(e).__name__})")
    if word_key is not None:
        d = d.get(word_key) or {}
    return {int(k): v for k, v in d.items()}


def _mineru(src, tmp, figure_dir):
    import convert   # the skill's own MinerU runner and figure step (imported here: convert imports this module)
    res, _secs = convert.run_mineru([("0", src)], tmp)
    md, err = res.get("0", (None, "not run"))
    if not md:
        raise ReadingFailed("mineru", err or "no output")
    work = os.path.join(tmp, "mineru_post.md")
    if figure_dir:
        dst = os.path.join(os.path.dirname(figure_dir), os.path.basename(figure_dir)[:-len("_figure")] + ".md")
    else:
        dst = os.path.join(tmp, "no_figures.md")
    convert.mineru_post(md, work, dst, bool(figure_dir), True)
    with open(work, encoding="utf-8") as f:
        text = f.read()
    figs = sorted(glob.glob(os.path.join(figure_dir, "figure_*"))) if figure_dir else []
    return {"md": text, "figures": figs}


def _execute(name, src, tmp, figure_dir=None):
    """Run one reader on src (a PDF or an image). Raises ReadingFailed."""
    if name == "mineru":
        return _mineru(src, tmp, figure_dir)
    if name == "rapidocr":
        out = os.path.join(tmp, "rapidocr.md")
        _run(name, [PY["base"], os.path.join(SCRIPTS, "docling_md.py"), "--no-figure-text", "--per-page",
                    "--ocr", "force", src, out])
        return {"pages": _pages_json(name, out + ".pages.json")}
    if name in ("lightonocr", "marker"):
        out = os.path.join(tmp, name + ".json")
        script, py = ("vlm_pages.py", PY["vlm"]) if name == "lightonocr" else ("marker_pages.py", PY["marker"])
        _run(name, [py, os.path.join(SCRIPTS, script), out, src])
        pages = _pages_json(name, out, src)
        if not any((v or "").strip() for v in pages.values()):
            raise ReadingFailed(name, "no text read")
        return {"pages": pages}
    raise ReadingFailed(name, "unknown reader")


def _failure(name):
    return name in (os.environ.get("OCR_MAXIMUM_FAILURE") or "").split(",")


def read(name, src, folder_, tmp, figure_dir=None):
    """One reading of src by name, from the cache folder/<name>.json when it belongs to the same file."""
    if _failure(name):
        raise ReadingFailed(name, "failure simulated (OCR_MAXIMUM_FAILURE)")
    fake = os.environ.get("OCR_MAXIMUM_FAKE_READINGS")
    if fake:
        r = dict(_load(os.path.join(fake, name + ".json"), name))
        r.setdefault("pages", {})
        return r
    h = sha256(src)
    cache = os.path.join(folder_, name + ".json")
    if os.path.exists(cache):
        try:
            r = _load(cache, name)
            keys = ("md", "figures") if name == "mineru" else ("pages",)   # a 2.0 cache had Italian keys: read again
            if r.get("sha256") == h and all(k in r for k in keys):
                return r
        except ReadingFailed:
            pass
    t0 = time.time()
    work = tempfile.mkdtemp(prefix=name + "-", dir=tmp)
    try:
        r = _execute(name, src, work, figure_dir)
    except (OSError, ValueError, RuntimeError, KeyError) as e:   # any other failure of one reader: a missing reading
        raise ReadingFailed(name, f"{type(e).__name__}: {e}"[:300])
    r.update(seconds=round(time.time() - t0, 1), version=VERSIONS.get(name, name), sha256=h)
    os.makedirs(folder_, exist_ok=True)
    with open(cache, "w", encoding="utf-8") as f:
        json.dump(dict(r, pages={str(k): v for k, v in r.get("pages", {}).items()}), f, ensure_ascii=False)
    return r


def _load(path, name):
    try:
        with open(path, encoding="utf-8") as f:
            r = json.load(f)
    except (OSError, ValueError) as e:
        raise ReadingFailed(name, f"no recorded reading ({type(e).__name__})")
    if "pages" in r:
        r["pages"] = {int(k): v for k, v in r["pages"].items()}
    return r


def read_images(name, imgs, tmp):
    """Read several figure crops with one process of lightonocr or marker -> {img: text}."""
    if _failure(name):
        raise ReadingFailed(name, "failure simulated (OCR_MAXIMUM_FAILURE)")
    if not imgs:
        return {}
    out = os.path.join(tempfile.mkdtemp(prefix=name + "-fig-", dir=tmp), "figure.json")
    script, py = ("vlm_pages.py", PY["vlm"]) if name == "lightonocr" else ("marker_pages.py", PY["marker"])
    _run(name, [py, os.path.join(SCRIPTS, script), out] + list(imgs))
    try:
        with open(out, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        raise ReadingFailed(name, f"no output ({type(e).__name__})")
    return {img: "\n\n".join(v for _, v in sorted((int(k), v) for k, v in (d.get(img) or {}).items())) for img in imgs}


def read_image(name, img, tmp):
    return read_images(name, [img], tmp)[img]
