"""Word-by-word alignment of the guide text (MinerU) with another OCR reading, and which readings confirm each word.

Keys ignore case and accents for words, and the spelling of numbers ("0,05" = "0.05"), so that a confirmation is
not lost to a difference that does not change the meaning. Standard library only (Python 3.9).
"""
from collections import Counter, namedtuple
from difflib import SequenceMatcher

Op = namedtuple("Op", "tag i1 i2 j1 j2")


def word_key(t):
    """Comparison key of a Tok: words without accents and case, numbers in one spelling, symbols as they are."""
    return t.base if t.kind == "word" else t.norm


def align(prim, sec):
    """difflib opcodes between the keys of two token lists (i on prim, j on sec)."""
    sm = SequenceMatcher(None, [word_key(t) for t in prim], [word_key(t) for t in sec], autojunk=False)
    return [Op(*o) for o in sm.get_opcodes()]


def support(n_prim, readings):
    """readings = {name: (sec_toks, ops)} -> for each word of the guide, the frozenset of readings that confirm it."""
    sets = [set() for _ in range(n_prim)]
    for name, (_sec, ops) in readings.items():
        for o in ops:
            if o.tag == "equal":
                for i in range(o.i1, o.i2):
                    sets[i].add(name)
    return [frozenset(s) for s in sets]


def _trigrams(keys):
    return {tuple(keys[k:k + 3]) for k in range(len(keys) - 2)} or {tuple(keys)}


def present(word_keys, toks, threshold):
    """True if at least `threshold` of the distinct word trigrams of the passage occur in the token list: a passage
    moved elsewhere by a different reading order, or repeated by a reading, still counts as present; scattered
    common words do not."""
    if not word_keys:
        return True
    mine = _trigrams(list(word_keys))
    theirs = _trigrams([word_key(t) for t in toks])
    return len(mine & theirs) >= threshold * len(mine)


def word_pairs(prim, sec, ops, min_len=6):
    """-> (same, one_to_one): {i: j} for guide words with the same key in the reading, and for words aligned one to
    one (different words too). Guide passages of at least min_len tokens that the global alignment leaves unmatched
    are looked for elsewhere in the reading (votes of word trigrams) and aligned there: a different reading order
    still confirms them."""
    ug, one = {}, {}

    def add_ops(items_, di=0, dj=0):
        for o in items_:
            if o.tag == "equal" or (o.tag == "replace" and o.i2 - o.i1 == o.j2 - o.j1):
                for k in range(o.i2 - o.i1):
                    i, j = di + o.i1 + k, dj + o.j1 + k
                    one.setdefault(i, j)
                    if o.tag == "equal":
                        ug.setdefault(i, j)

    add_ops(ops)
    kp, ks = [word_key(t) for t in prim], [word_key(t) for t in sec]
    index_ = {}
    for j in range(len(ks) - 2):
        index_.setdefault(tuple(ks[j:j + 3]), []).append(j)
    for o in ops:
        n = o.i2 - o.i1
        if o.tag not in ("delete", "replace") or n < min_len:
            continue
        votes = Counter()
        for k in range(o.i1, o.i2 - 2):
            for j in index_.get(tuple(kp[k:k + 3]), ())[:50]:
                votes[j - (k - o.i1)] += 1
        if not votes:
            continue
        off, how_many = votes.most_common(1)[0]
        if how_many < max(2, 0.3 * (n - 2)):
            continue
        a, b = max(0, off - 5), min(len(ks), off + n + 5)
        sm = SequenceMatcher(None, kp[o.i1:o.i2], ks[a:b], autojunk=False)
        add_ops([Op(*x) for x in sm.get_opcodes()], o.i1, a)
    return ug, one
