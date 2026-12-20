"""Text inside the figures of the guide, read by up to three engines (RapidOCR blocks written by mineru_post,
LightOnOCR-2 and Marker on the saved crop): the reading most in agreement with the others is kept and the numbers
the engines read differently are listed under the figure. Standard library only (Python 3.9)."""
import os
import re
from collections import Counter, namedtuple

from align import word_key
from text import tokens

Block = namedtuple("Block", "n img begin end_idx text")
FigureMark = namedtuple("FigureMark", "figure reading readings numbers")
IMG = re.compile(r"!\[Figure (\d+)\]\(([^)]+)\)")
TEXT_BLOCK = re.compile(r"\n\n> \*Text inside figure \d+[^\n]*(?:\n>[^\n]*)*")
PRIORITY = ("lightonocr", "marker", "rapidocr")
NAMES = {"lightonocr": "LightOnOCR-2", "marker": "Marker", "rapidocr": "RapidOCR"}
MIN_WORDS = 8   # as mineru_post: with fewer words (photos, logos, axes) nothing is written
AGREEING = 0.3   # word F1 the chosen reading must reach with at least one other readable reading


def blocks(md):
    """[Block(n, img, begin, end_idx, text)] for every figure link; begin = end_idx = end of the link if no text."""
    out = []
    for m in IMG.finditer(md):
        t = TEXT_BLOCK.match(md, m.end())
        if t:
            rows = t.group().strip("\n").split("\n")[1:]
            text = "\n".join(r[2:] if r.startswith("> ") else r.lstrip(">") for r in rows)
            out.append(Block(int(m.group(1)), m.group(2), t.start(), t.end(), text))
        else:
            out.append(Block(int(m.group(1)), m.group(2), m.end(), m.end(), ""))
    return out


def _bag(text):
    return Counter(word_key(t) for t in tokens(text) if t.kind in ("word", "number"))


def _f1(a, b):
    common = sum((a & b).values())
    if not common:
        return 0.0
    p, r = common / sum(b.values()), common / sum(a.values())
    return 2 * p * r / (p + r)


def _plausible(text):
    """At least MIN_WORDS different words of three or more Latin letters, once image links, comments and LaTeX are
    removed: OCR garbage of photos and ECG traces, and a model repeating itself, are not plausible."""
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)|<!--.*?-->|\$[^$]*\$|\\[A-Za-z]+", " ", text or "", flags=re.S)
    return len({w.casefold() for w in re.findall(r"\b[A-Za-zÀ-ÿ]{3,}\b", t)}) >= MIN_WORDS


def _order(names):
    return sorted(names, key=lambda n: (PRIORITY.index(n) if n in PRIORITY else len(PRIORITY), n))


def choose(readings):
    """(name, text) of the plausible reading with the highest mean word F1 against the others (ties: PRIORITY);
    (None, "") when no reading is plausible."""
    valid = {n: t for n, t in readings.items() if _plausible(t)}
    if not valid:
        return None, ""
    order = _order(valid)
    if len(order) == 1:
        return order[0], valid[order[0]]
    bags = {n: _bag(t) for n, t in valid.items()}

    def points(n):
        return sum(_f1(bags[n], bags[x]) for x in bags if x != n) / (len(bags) - 1)
    best = max(order, key=lambda n: (round(points(n), 6), -order.index(n)))
    return best, valid[best]


def disagreeing_numbers(readings):
    """Numbers that some plausible readings have and others do not (sorted)."""
    word_sets = [{t.norm for t in tokens(x) if t.kind == "number"} for x in readings.values() if _plausible(x)]
    if len(word_sets) < 2:
        return []
    different = set.union(*word_sets) - set.intersection(*word_sets)

    def value(s):
        try:
            return (0, float(s.split("-")[0]), s)
        except ValueError:
            return (1, 0.0, s)
    return sorted(different, key=value)


def _lines(text):
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    out = []
    for r in text.split("\n"):
        r = re.sub(r":?-{3,}:?", " ", r.strip().lstrip("#").strip())
        r = re.sub(r"(?:\|\s*){2,}", "| ", " ".join(r.replace("|", " | ").split())).strip(" |")
        if r:
            out.append(r)
    return out


def update_figures(md, figure_readings):
    """Replace (or add) the text block of every figure with the most concordant reading.
    figure_readings = {img path as in the link, or its file name: {reading: text}} -> (md, [FigureMark])."""
    marks, edits = [], []
    for b in blocks(md):
        readings = dict(figure_readings.get(b.img) or figure_readings.get(os.path.basename(b.img)) or {})
        if b.text:
            readings["rapidocr"] = b.text
        name, text = choose(readings)
        valid = [n for n, t in readings.items() if _plausible(t)]
        if not name or len(valid) < 2:   # one readable reading alone never adds or replaces a block (it may invent)
            continue
        if max(_f1(_bag(text), _bag(readings[n])) for n in valid if n != name) < AGREEING:
            continue   # the chosen reading must be confirmed in good part by another one
        numbers = disagreeing_numbers({n: readings[n] for n in valid})
        which_ = f"reading by {NAMES.get(name, name)}, the most concordant of {len(valid)}"
        block = (f"\n\n> *Text inside figure {b.n} ({which_}; check it on the figure):*\n"
                  + "\n".join("> " + r for r in _lines(text)))
        if numbers:
            block += f"\n> *Numbers read differently by the engines: {', '.join(numbers)}.*"
        edits.append((b.begin, b.end_idx, block))
        marks.append(FigureMark(b.n, name, len(valid), numbers))
    for a, z, t in reversed(edits):
        md = md[:a] + t + md[z:]
    return md, marks
