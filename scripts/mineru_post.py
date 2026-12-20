#!/usr/bin/env python3
"""MinerU Markdown -> final Markdown, for converti.py (runs with the skill's .venv: Pillow, numpy, rapidocr).

  mineru_post.py IN.md OUT.md [--immagini DIR [--link PREFIX]] [--senza-immagini] [--senza-testo-figure]
  mineru_post.py IN.md -      [--senza-testo-figure]          (Markdown to stdout, figures not saved)

MinerU writes every figure as a base64 image inside the Markdown (megabytes of text). Here:
- each figure is saved as a file in DIR (default: <OUT folder>/<OUT name>_figure/) and linked as PREFIX/figure_NN
  (default: DIR relative to OUT); with OUT '-' or --senza-immagini an HTML comment marks its place instead;
- the text inside each figure (flowcharts, charts, algorithms), which MinerU leaves inside the picture, is read on
  this Mac with RapidOCR (PP-OCRv5 Latin, ONNX) and written right under the figure, one line per box of the diagram
  (OCR comparison of 19-20/12/2026, ESC 2020 pages: words found 0.65 -> 0.92, Figure 9 flowchart 0 -> 0.69,
  numbers of the SCORE chart 0.22 -> 0.85).
One JSON line on stdout (or stderr with OUT '-'): {"figure", "figure_con_testo", "parole_figure", "secondi", "nota"}.
"""
import base64
import io
import json
import os
import re
import sys
import time

IMG = re.compile(r"!\[([^\]]*)\]\(data:image/([a-zA-Z]+);base64,([A-Za-z0-9+/=\s]+)\)")
MIN_WORDS = 8          # fewer words with letters than this: a photo, a logo or axis labels, not listed
MIN_SCORE = 0.5        # RapidOCR confidence below this: dropped
# Grouping of OCR lines into the boxes of a diagram, in line heights. RapidOCR already joins the words of a line,
# so two pieces on one line are usually two boxes or columns: joined only when almost touching.
SAME_GAP, STACK_GAP, STACK_OVERLAP = 0.3, 0.8, 0.3   # chosen on ESC 2020 Figure 9 among 4 variants (19/12/2026)
_ENGINE = None


def engine():
    """RapidOCR with the Latin PP-OCRv5 models installed in the skill's .venv (no download: offline)."""
    global _ENGINE
    if _ENGINE is None:
        import rapidocr
        from rapidocr import RapidOCR
        d = os.path.join(os.path.dirname(rapidocr.__file__), "models")
        det = next((os.path.join(d, f) for f in ("ch_PP-OCRv5_det_mobile.onnx", "PP-OCRv6_det_small.onnx")
                    if os.path.exists(os.path.join(d, f))), None)
        rec = os.path.join(d, "latin_PP-OCRv5_rec_mobile.onnx")
        cls = os.path.join(d, "ch_ppocr_mobile_v2.0_cls_mobile.onnx")
        if not det or not os.path.exists(rec):
            raise FileNotFoundError(f"RapidOCR Latin models missing in {d}: run installa-skill.command again")
        params = {"Det.model_path": det, "Rec.model_path": rec, "Global.log_level": "warning"}
        if os.path.exists(cls):
            params["Cls.model_path"] = cls
        else:
            params["Global.use_cls"] = False
        _ENGINE = RapidOCR(params=params)
    return _ENGINE


def blocks(boxes, texts):
    """Group OCR lines into blocks, one per box of a diagram: lines on the same line a short way apart, or stacked
    less than a line height apart and overlapping horizontally. Blocks in reading order (rows, then left to right)."""
    import numpy as np
    dets = []
    for b, t in zip(boxes, texts):
        b = np.asarray(b, dtype=float)
        dets.append((b[:, 0].min(), b[:, 1].min(), b[:, 0].max(), b[:, 1].max(), t.strip()))
    if not dets:
        return []
    h = float(np.median([d[3] - d[1] for d in dets])) or 1.0
    parent = list(range(len(dets)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(dets):
        for j in range(i + 1, len(dets)):
            b = dets[j]
            v_overlap = min(a[3], b[3]) - max(a[1], b[1])
            h_gap = max(a[0], b[0]) - min(a[2], b[2])
            v_gap = max(a[1], b[1]) - min(a[3], b[3])
            x_overlap = min(a[2], b[2]) - max(a[0], b[0])
            same_line = v_overlap > 0.5 * h and h_gap < SAME_GAP * h
            stacked = -0.2 * h <= v_gap < STACK_GAP * h and x_overlap > STACK_OVERLAP * min(a[2] - a[0], b[2] - b[0])
            if same_line or stacked:
                parent[find(i)] = find(j)
    groups = {}
    for i, d in enumerate(dets):
        groups.setdefault(find(i), []).append(d)
    out = []
    for g in groups.values():
        g.sort(key=lambda d: ((d[1] + d[3]) / 2, d[0]))
        lines, cur, last = [], [], None
        for d in g:
            yc = (d[1] + d[3]) / 2
            if last is not None and abs(yc - last) > 0.5 * h:
                lines.append(" ".join(t for _, t in sorted(cur)))
                cur = []
            cur.append((d[0], d[4]))
            last = yc
        if cur:
            lines.append(" ".join(t for _, t in sorted(cur)))
        out.append((round(min(d[1] for d in g) / (1.5 * h)), min(d[0] for d in g), " ".join(lines)))
    out.sort()
    return [b[2] for b in out]


def figure_text(img):
    """Blocks of text read inside one figure, or [] when it holds too few words to be worth listing."""
    import numpy as np
    from PIL import Image
    w, h = img.size
    if max(w, h) < 1400:                       # small crops: enlarge 2x, small print reads better
        img = img.resize((w * 2, h * 2), Image.LANCZOS)
    r = engine()(np.array(img.convert("RGB")))
    if r is None or r.txts is None or r.boxes is None:
        return []
    keep = [(b, t) for b, t, s in zip(r.boxes, r.txts, r.scores) if s >= MIN_SCORE and t.strip()]
    if not keep:
        return []
    found = blocks([b for b, _ in keep], [t for _, t in keep])
    if sum(len(re.findall(r"[^\W\d_]{2,}", x)) for x in found) < MIN_WORDS:
        return []
    return found


def md_line(s):
    """A block as a safe Markdown line inside a quote: no accidental heading, list or quote marker."""
    s = " ".join(s.split())
    return ("\\" + s) if s[:1] in "#>-+*|" else s


def process(md, img_dir=None, rel_dir=None, with_text=True):
    """Returns (markdown, stats). img_dir None: figures not saved, a comment marks their place."""
    from PIL import Image
    stats = {"figure": 0, "figure_con_testo": 0, "parole_figure": 0, "nota": None}
    if img_dir and os.path.isdir(img_dir) and IMG.search(md):   # figures of an earlier run of the same file
        for f in os.listdir(img_dir):
            if re.fullmatch(r"figure_\d{2,}\.(webp|png|jpg|gif|bmp)", f):
                os.remove(os.path.join(img_dir, f))

    def rep(m):
        stats["figure"] += 1
        n = stats["figure"]
        raw = base64.b64decode(re.sub(r"\s+", "", m.group(3)))
        ext = m.group(2).lower().replace("jpeg", "jpg")
        if img_dir:
            os.makedirs(img_dir, exist_ok=True)
            name = f"figure_{n:02d}.{ext}"
            with open(os.path.join(img_dir, name), "wb") as f:
                f.write(raw)
            out = f"![Figure {n}]({rel_dir}/{name})"
        else:
            out = f"<!-- figure {n}: image not saved -->"
        if with_text:
            try:
                found = figure_text(Image.open(io.BytesIO(raw)))
            except FileNotFoundError as e:
                stats["nota"] = str(e)
                found = []
            except Exception as e:   # the figure text is optional: never lose the document for it
                stats["nota"] = f"figure text skipped ({type(e).__name__}: {e})"[:200]
                found = []
            if found:
                stats["figure_con_testo"] += 1
                stats["parole_figure"] += sum(len(x.split()) for x in found)
                out += ("\n\n> *Text inside figure " + str(n) + " (automatic OCR, one line per box; check it on "
                        "the figure):*\n" + "\n".join("> " + md_line(x) for x in found))
        return out

    return IMG.sub(rep, md), stats


def option(argv, name):
    """Value of '--name VALUE' (and argv without it), or None."""
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1], argv[:i] + argv[i + 2:]
    return None, argv


def main(argv):
    with_text = "--senza-testo-figure" not in argv
    save = "--senza-immagini" not in argv
    argv = [a for a in argv if a not in ("--senza-testo-figure", "--senza-immagini")]
    img_dir, argv = option(argv, "--immagini")
    link, argv = option(argv, "--link")
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    src, dst = argv
    t0 = time.perf_counter()
    with open(src, encoding="utf-8") as f:
        md = f.read()
    if dst == "-" or not save:
        out, stats = process(md, None, None, with_text)
    else:
        base = os.path.dirname(os.path.abspath(dst))
        img_dir = img_dir or os.path.join(base, os.path.splitext(os.path.basename(dst))[0] + "_figure")
        rel = link or os.path.relpath(img_dir, base).replace(os.sep, "/")
        out, stats = process(md, img_dir, rel, with_text)
    if dst == "-":
        sys.stdout.write(out)
        sink = sys.stderr
    else:
        with open(dst, "w", encoding="utf-8") as f:
            f.write(out)
        sink = sys.stdout
    stats["secondi"] = round(time.perf_counter() - t0, 1)
    print(json.dumps(stats, ensure_ascii=False), file=sink, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
