"""Cautious reconciliation of the guide text (MinerU) with the other OCR readings: rules R1-R4.

R1 a passage of at least min_words words that two readings agree on and the guide lacks: inserted as a marked block
   (mode "fix") or marked ⚠N (mode "flag"); seen by one reading only: listed for the control sheet.
R2 accents and single letters, always with two readings in agreement: an accent is only added (never removed, never on
   the pairs the accent distinguishes); one letter only if the other form occurs elsewhere in the document and the
   guide's form does not. In mode "flag" they are proposals and the text is unchanged.
R3 numbers, units and symbols are never changed: ⚠N when no reading confirms them or two readings agree on another value.
R4 a passage of at least min_words words that no reading confirms: ⚠N, never removed.
Text quoted under figures is left to figure.py. Standard library only (Python 3.9).
"""
import re
from collections import Counter, namedtuple
from statistics import median

from align import align, word_key, word_pairs, present
from text import tokens

THRESHOLDS = {"min_words": 6, "passage_agreement": 0.5, "elsewhere": 0.8, "missing_page": 0.2, "low_page": 0.85,
          "r1": True, "r2": True, "r3": True, "r4": True}   # r1-r4: each rule can be switched off (tuning)
HOMOGRAPHS = {"e", "è", "si", "sì", "se", "sé", "da", "dà", "la", "là", "li", "lì", "ne", "né", "te", "tè", "di", "dì"}
PRIORITY = ("lightonocr", "rapidocr", "marker")   # whose text is copied when several readings agree
Mark = namedtuple("Mark", "n kind page context guide readings")
Correction = namedtuple("Correction", "page before after readings")
Addition = namedtuple("Addition", "page text readings in_table")
Outcome = namedtuple("Outcome", "md marks corrections additions seen_once agreement")
FIGURE = re.compile(r"^> \*Text inside figure \d+[^\n]*(?:\n>[^\n]*)*", re.M)
TAG = re.compile(r"</?[A-Za-z][^<>]*>")


def _sort(names):
    return sorted(names, key=lambda n: (PRIORITY.index(n) if n in PRIORITY else len(PRIORITY), n))


def _trigrams(keys):
    c = Counter(tuple(keys[k:k + 3]) for k in range(len(keys) - 2))
    return c or Counter([tuple(keys)])


def _agreeing(a, b):
    """Share of the trigrams of the shorter passage that occur in the longer one."""
    ta, tb = _trigrams(a), _trigrams(b)
    if sum(ta.values()) > sum(tb.values()):
        ta, tb = tb, ta
    return sum(min(v, tb[k]) for k, v in ta.items()) / max(1, sum(ta.values()))


def _similar(a, b):
    """Symmetric likeness of two passages: shared distinct trigrams over all distinct trigrams."""
    ta, tb = set(_trigrams(a)), set(_trigrams(b))
    return len(ta & tb) / max(1, len(ta | tb))


def _clean(s):
    s = re.sub(r":?-{3,}:?", " ", TAG.sub(" ", s)).replace("|", " | ")
    return re.sub(r"(?:\|\s*){2,}", "| ", " ".join(s.split())).strip(" |")


def _context(md, a, b, margin=60):
    return _clean(md[max(0, a - margin):min(len(md), b + margin)])


def _one_letter(a, b):
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    long, short = (a, b) if len(a) > len(b) else (b, a)
    return any(long[:k] + long[k + 1:] == short for k in range(len(long)))


def _capitals(model, word):
    if model.isupper():
        return word.upper()
    return word[:1].upper() + word[1:] if model[:1].isupper() else word


def _readings(P, readings):
    """{name: (S, ops, pages)} for the readings that have text; S holds the page of every token."""
    out = {}
    for name, pages in readings.items():
        S = []
        for p in sorted(pages):
            S += tokens(pages[p] or "", p)
        if S:
            out[name] = (S, align(P, S), pages)
    return out


def _maps(P, L):
    """{name: (same, one_to_one)}: guide words confirmed by the reading, guide words aligned one to one with it
    (also where the reading has them in another place)."""
    return {name: word_pairs(P, S, ops) for name, (S, ops, _p) in L.items()}


def _guide_pages(n, L, A):
    """Page of each guide token, from the readings aligned to it (the nearest known page where none is)."""
    page_info = [None] * n
    for name in _sort(L):
        S = L[name][0]
        for i, j in A[name].items():
            if page_info[i] is None:
                page_info[i] = S[j].page
    last = next((p for p in page_info if p is not None), None)
    for i in range(n):
        page_info[i] = last = page_info[i] if page_info[i] is not None else last
    return page_info


def _quote(L, U):
    """{name: {page: (tokens confirmed by the guide, tokens)}} of each reading."""
    out = {}
    for name, (S, _ops, _p) in L.items():
        ok = set(U[name].values())
        tot, hit = Counter(), Counter()
        for j, t in enumerate(S):
            tot[t.page] += 1
            hit[t.page] += j in ok
        out[name] = {p: (hit[p], tot[p]) for p in tot}
    return out


def _compact(keys):
    """A block repeated right after itself is kept once: tables that a reading unfolds repeat their headers."""
    out = list(keys)
    if len(out) > 300:
        return out
    i = 0
    while i < len(out):
        for p in range(1, min(12, (len(out) - i) // 2) + 1):
            if out[i:i + p] == out[i + p:i + 2 * p]:
                del out[i + p:i + 2 * p]
                break
        else:
            i += 1
    return out


SENTENCE_END = re.compile(r"[.?!;:|]|\n")   # a sentence or a table cell ends here


def _boundary(S, pages, k):
    """True when a sentence or a cell ends between the tokens k-1 and k of a reading (or the text is unknown)."""
    if pages is None or k <= 0 or k >= len(S) or S[k - 1].page != S[k].page:
        return True
    return bool(SENTENCE_END.search((pages.get(S[k].page) or "")[S[k - 1].end:S[k].start]))


def _cut(j1, j2, confirmed):
    """Drop from both ends of a reading's passage the words that the guide has in another place (found by the
    realignment of word_pairs): only the missing part is kept."""
    while j1 < j2 and j1 in confirmed:
        j1 += 1
    while j2 > j1 and j2 - 1 in confirmed:
        j2 -= 1
    return j1, j2


def _to_boundaries(S, pages, j1, j2, minimum, max_steps=15):
    """A passage that begins in the middle of a sentence starts where that sentence or cell starts (the alignment
    may have paired its first words with another place of the guide); one that ends inside the next sentence stops
    where its own ends, if at least minimum words remain. At most max_steps words each way."""
    if not _boundary(S, pages, j1):
        k = next((k for k in range(j1 - 1, max(-1, j1 - max_steps - 1), -1) if _boundary(S, pages, k)), None)
        if k is not None:
            j1 = k
    if not _boundary(S, pages, j2):
        k = next((k for k in range(j2 - 1, max(j1, j2 - max_steps - 1), -1) if _boundary(S, pages, k)), None)
        if k is not None and sum(1 for t in S[j1:k] if t.kind == "word") >= minimum:
            j2 = k
    return j1, j2


def _candidates(L, thresholds, U):
    """Passages a reading has and the guide lacks (insertions, or replacements three times longer), trimmed to the
    missing part. A passage the same reading has on another page too, numbers aside, is a running head or foot."""
    out = []
    for name, (S, ops, pages) in L.items():
        words, confirmed = {}, set(U[name].values())
        for t in S:
            if t.kind == "word":
                words.setdefault(t.page, []).append(t)
        for o in ops:
            if o.tag not in ("insert", "replace") or (o.tag == "replace" and (o.i2 - o.i1) * 3 > (o.j2 - o.j1)):
                continue
            j1, j2 = _cut(o.j1, o.j2, confirmed)
            if sum(1 for t in S[j1:j2] if t.kind == "word") >= thresholds["min_words"]:   # never grow a fragment
                e1, e2 = _to_boundaries(S, pages, j1, j2, thresholds["min_words"])
                j1, j2 = (e1 if j1 == o.j1 else j1), (e2 if j2 == o.j2 else j2)   # ends set by the alignment alone
            span = S[j1:j2]
            no_numbers = [word_key(t) for t in span if t.kind == "word"]
            if len(no_numbers) < thresholds["min_words"]:
                continue
            if any(present(no_numbers, toks, 0.8) for p, toks in words.items() if p != span[0].page):
                continue
            out.append({"name": name, "i": o.i1, "j1": j1, "j2": j2, "page": span[0].page,
                        "keys": _compact([word_key(t) for t in span])})
    return out


def _groups(cand, thresholds):
    """Candidates of different readings that tell the same passage at nearly the same place."""
    groups_ = []
    for c in sorted(cand, key=lambda c: (c["i"], c["name"])):
        for g in groups_:
            if c["name"] not in {x["name"] for x in g} and any(
                    abs(c["i"] - x["i"]) <= 30 and _agreeing(c["keys"], x["keys"]) >= thresholds["passage_agreement"]
                    for x in g):
                g.append(c)
                break
        else:
            groups_.append([c])
    return groups_


def _span_text(pages, S, j1, j2):
    parts = []
    for p in sorted({t.page for t in S[j1:j2]}):
        ts = [t for t in S[j1:j2] if t.page == p]
        parts.append(pages[p][ts[0].start:ts[-1].end])
    return _clean(" ".join(parts))


def _page_text(md):
    return "\n>\n".join("> " + x for x in (_clean(p) for p in re.split(r"\n\s*\n", md)) if x)


def _locate(md, P, i):
    """Where a missing passage goes: (position, in_table). End of the paragraph that holds the guide word before
    the gap; after the whole table when that word is in a table; the start of the text when the gap is at the start."""
    if i <= 0 or not P:
        return 0, False
    pos = P[i - 1].end
    a, z = md.rfind("<table", 0, pos), md.find("</table>", pos)
    if a != -1 and z != -1 and md.find("</table>", a, pos) == -1:
        return z + len("</table>"), True
    if md[md.rfind("\n", 0, pos) + 1:].lstrip().startswith("|"):
        k = pos
        while True:
            nl = md.find("\n", k)
            if nl == -1:
                return len(md), True
            if not md[nl + 1:].lstrip().startswith("|"):
                return nl, True
            k = nl + 1
    nn = md.find("\n\n", pos)
    return (len(md) if nn == -1 else nn), False


def _page_anchor(S, ops, page):
    """Guide position after which a page that the guide lacks would go."""
    j0 = next(j for j, t in enumerate(S) if t.page == page)
    return max((o.i2 for o in ops if o.tag == "equal" and o.j2 <= j0), default=0)


def _repeated(keys):
    """Share of a passage's word trigrams that occur more than once in it: a reading that writes a merged table
    cell on every column (Docling) repeats a whole question, and a set of trigrams does not see it."""
    c = Counter(tuple(keys[k:k + 3]) for k in range(len(keys) - 2))
    tot = sum(c.values())
    return sum(n for n in c.values() if n > 1) / tot if tot else 0.0


def _representative(g):
    """The reading of a passage most like the others (ties: PRIORITY), among the copies with the least internal
    repetition."""
    order = _sort({c["name"] for c in g})
    repeats = [_repeated(c["keys"]) for c in g]
    chosen = [c for c, r in zip(g, repeats) if r <= min(repeats) + 0.1]

    def points(c):
        others_ = [x for x in g if x is not c]
        return sum(_similar(c["keys"], x["keys"]) for x in others_) / max(1, len(others_))
    return max(chosen, key=lambda c: (round(points(c), 6), -order.index(c["name"])))


def _r1(md, P, L, Q, U, thresholds):
    """-> (passages to add [(i, Addition, pos, in_tab)], seen by one reading [Addition])."""
    failed = {}
    for name, quote in Q.items():
        for p, (hit, tot) in quote.items():
            if tot >= 2 * thresholds["min_words"] and hit / tot < thresholds["missing_page"]:
                failed.setdefault(p, []).append(name)
    failed = {p: n for p, n in failed.items() if len(n) >= 2}
    add, single = [], []
    for p, names in sorted(failed.items()):
        name = _sort(names)[0]
        S, ops, pages = L[name]
        i = _page_anchor(S, ops, p)
        pos, tab = _locate(md, P, i)
        add.append((i, Addition(p, _page_text(pages[p]), tuple(sorted(names)), tab), pos, "page"))
    for g in _groups([c for c in _candidates(L, thresholds, U) if c["page"] not in failed], thresholds):
        rep = _representative(g)
        if present(rep["keys"], P, thresholds["elsewhere"]):
            continue
        S, _ops, pages = L[rep["name"]]
        text = _span_text(pages, S, rep["j1"], rep["j2"])
        names = tuple(sorted({c["name"] for c in g}))
        if len(names) < 2:
            single.append(Addition(rep["page"], text, names, False))
            continue
        pos, tab = _locate(md, P, rep["i"])
        add.append((rep["i"], Addition(rep["page"], text, names, tab), pos, "passage"))
    return add, single


def _block(addition, stretch_kind):
    if stretch_kind == "page":
        return f"> **Page {addition.page} not read by the guide text: text from {_sort(addition.readings)[0]}**\n>\n{addition.text}"
    if addition.in_table:
        return f"> **Row missing from the table above** (read by {', '.join(addition.readings)}, p. {addition.page}): {addition.text}"
    return f"> **Missing passage added** (read by {', '.join(addition.readings)}, p. {addition.page}): {addition.text}"


def _r2(md, P, L, A, fig, page_info):
    """-> [(token index, Correction)] for accents and single letters confirmed by two readings."""
    counts = Counter(t.norm for t in P if t.kind == "word")
    out = []
    for i, t in enumerate(P):
        if t.kind != "word" or fig[i] or "$" in md[t.start:t.end]:
            continue
        alt = {}
        for name, m in A.items():
            j = m.get(i)
            s = L[name][0][j] if j is not None else None
            if s is not None and s.kind == "word" and s.norm != t.norm:
                alt.setdefault(s.norm, (s, []))[1].append(name)
        for norm, (s, names) in alt.items():
            if len(names) < 2:
                continue
            accent = (t.base == t.norm and s.base == t.base and s.norm != s.base
                       and t.norm not in HOMOGRAPHS and norm not in HOMOGRAPHS)
            letter = (len(t.norm) >= 4 and t.norm.isalpha() and norm.isalpha() and _one_letter(t.norm, norm)
                       and counts[norm] >= 1 and counts[t.norm] == 1)
            if accent or letter:
                before = md[t.start:t.end]
                out.append((i, Correction(page_info[i], before, _capitals(before, norm), tuple(sorted(names)))))
                break
    return out


def _r4(P, L, sup, fig, thresholds):
    """Spans (lists of guide token indices) that no reading confirms, anywhere."""
    spans, cur = [], []
    for i, t in enumerate(P):
        if t.kind == "reference":
            continue
        if not sup[i] and not fig[i]:
            cur.append(i)
        elif cur:
            spans.append(cur)
            cur = []
    if cur:
        spans.append(cur)
    out = []
    for s in spans:
        if sum(P[i].kind == "word" for i in s) < thresholds["min_words"]:
            continue
        keys = [word_key(P[i]) for i in s]
        if not any(present(keys, S, thresholds["elsewhere"]) for S, _o, _p in L.values()):
            out.append(s)
    return out


def _r3(P, L, A, sup, fig, skip):
    """-> [(i, readings)] numbers and symbols that no reading confirms or two readings read otherwise."""
    out, last = [], None
    for i, t in enumerate(P):
        if t.kind not in ("number", "symbol") or fig[i] or i in skip or (t.start, t.end) == last:
            continue
        readings, different = {}, Counter()
        for name in _sort(A):
            j = A[name].get(i)
            s = L[name][0][j] if j is not None else None
            readings[name] = s.text if s is not None else "—"
            if s is not None and s.kind == t.kind and s.norm != t.norm:
                different[s.norm] += 1
        if not sup[i] or (different and max(different.values()) >= 2):
            out.append((i, readings))
            last = (t.start, t.end)   # one mark per formula: its tokens share one span
    return out


def _apply(md, edits):
    """Apply (pos, order, end_idx, text) edits from the end of the text, so that earlier positions stay valid."""
    for pos, _o, end_idx, text in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        md = md[:pos] + text + md[end_idx:]
    return md


def reconcile(md, readings, mode="flag", thresholds=None, first_mark=1):
    """Guide Markdown + {reading: {page: Markdown}} -> Outcome(md, marks, corrections, additions, seen_once, agreement).
    first_mark: number of the first mark (a document read in several stretches keeps one numbering)."""
    thresholds = dict(THRESHOLDS, **(thresholds or {}))
    P = tokens(md)
    L = _readings(P, readings)
    if not P or not L:
        return Outcome(md, [], [], [], [], {})
    M = _maps(P, L)
    A, U = {n: m[1] for n, m in M.items()}, {n: m[0] for n, m in M.items()}
    sup = [frozenset(n for n in U if i in U[n]) for i in range(len(P))]
    Q = _quote(L, U)
    per = {}
    for quote in Q.values():
        for p, (hit, tot) in quote.items():
            per.setdefault(p, []).append(hit / tot)
    agreement = {p: median(v) for p, v in per.items()}
    zone = [(m.start(), m.end()) for m in FIGURE.finditer(md)]
    fig = [any(a <= t.start < b for a, b in zone) for t in P]
    page_info = _guide_pages(len(P), L, A)
    edits, signs, additions, corrections = [], [], [], []
    add, single = _r1(md, P, L, Q, U, thresholds) if thresholds["r1"] else ([], [])
    for i, addition, pos, stretch_kind in add:
        if mode == "fix":
            additions.append(addition)
            block = _block(addition, stretch_kind)
            edits.append((pos, 1, pos, block + "\n\n" if pos == 0 else "\n\n" + block))
        else:
            at = P[i - 1].end if i > 0 else 0
            signs.append((at, "page missing" if stretch_kind == "page" else "missing", addition.page,
                          _context(md, at, at), "", {n: addition.text[:300] for n in addition.readings}))
    for i, c in (_r2(md, P, L, A, fig, page_info) if thresholds["r2"] else []):
        corrections.append(c)
        if mode == "fix":
            edits.append((P[i].start, 0, P[i].end, c.after))
    spans = _r4(P, L, sup, fig, thresholds) if thresholds["r4"] else []
    for s in spans:
        a, b = P[s[0]].start, P[s[-1]].end
        signs.append((b, "unconfirmed", page_info[s[-1]], _context(md, a, b, 0), _clean(md[a:b]), {}))
    for i, readings_ in (_r3(P, L, A, sup, fig, {i for s in spans for i in s}) if thresholds["r3"] else []):
        t = P[i]
        signs.append((t.end, "number", page_info[i], _context(md, t.start, t.end), md[t.start:t.end], readings_))
    marks = []
    for n, (pos, kind, page, context, guide, readings_) in enumerate(sorted(signs, key=lambda v: v[0]), first_mark):
        marks.append(Mark(n, kind, page, context, guide, readings_))
        edits.append((pos, 0, pos, f"⚠{n}"))
    return Outcome(_apply(md, edits), marks, corrections, additions, single, agreement)
