"""Word-by-word alignment of the guide text (MinerU) with another OCR reading, and which readings confirm each word.

Keys ignore case and accents for words, and the spelling of numbers ("0,05" = "0.05"), so that a confirmation is
not lost to a difference that does not change the meaning. Standard library only (Python 3.9).
"""
from collections import Counter, namedtuple
from difflib import SequenceMatcher

Op = namedtuple("Op", "tag i1 i2 j1 j2")


def chiave(t):
    """Comparison key of a Tok: words without accents and case, numbers in one spelling, symbols as they are."""
    return t.base if t.kind == "parola" else t.norm


def allinea(prim, sec):
    """difflib opcodes between the keys of two token lists (i on prim, j on sec)."""
    sm = SequenceMatcher(None, [chiave(t) for t in prim], [chiave(t) for t in sec], autojunk=False)
    return [Op(*o) for o in sm.get_opcodes()]


def supporto(n_prim, letture):
    """letture = {nome: (sec_toks, ops)} -> for each word of the guide, the frozenset of readings that confirm it."""
    sets = [set() for _ in range(n_prim)]
    for nome, (_sec, ops) in letture.items():
        for o in ops:
            if o.tag == "equal":
                for i in range(o.i1, o.i2):
                    sets[i].add(nome)
    return [frozenset(s) for s in sets]


def _trigrammi(keys):
    return {tuple(keys[k:k + 3]) for k in range(len(keys) - 2)} or {tuple(keys)}


def presente(chiavi, toks, soglia):
    """True if at least `soglia` of the distinct word trigrams of the passage occur in the token list: a passage
    moved elsewhere by a different reading order, or repeated by a reading, still counts as present; scattered
    common words do not."""
    if not chiavi:
        return True
    mine = _trigrammi(list(chiavi))
    theirs = _trigrammi([chiave(t) for t in toks])
    return len(mine & theirs) >= soglia * len(mine)


def coppie(prim, sec, ops, min_len=6):
    """-> (uguali, uno_a_uno): {i: j} for guide words with the same key in the reading, and for words aligned one to
    one (different words too). Guide passages of at least min_len tokens that the global alignment leaves unmatched
    are looked for elsewhere in the reading (votes of word trigrams) and aligned there: a different reading order
    still confirms them."""
    ug, uno = {}, {}

    def aggiungi(lista, di=0, dj=0):
        for o in lista:
            if o.tag == "equal" or (o.tag == "replace" and o.i2 - o.i1 == o.j2 - o.j1):
                for k in range(o.i2 - o.i1):
                    i, j = di + o.i1 + k, dj + o.j1 + k
                    uno.setdefault(i, j)
                    if o.tag == "equal":
                        ug.setdefault(i, j)

    aggiungi(ops)
    kp, ks = [chiave(t) for t in prim], [chiave(t) for t in sec]
    indice = {}
    for j in range(len(ks) - 2):
        indice.setdefault(tuple(ks[j:j + 3]), []).append(j)
    for o in ops:
        n = o.i2 - o.i1
        if o.tag not in ("delete", "replace") or n < min_len:
            continue
        voti = Counter()
        for k in range(o.i1, o.i2 - 2):
            for j in indice.get(tuple(kp[k:k + 3]), ())[:50]:
                voti[j - (k - o.i1)] += 1
        if not voti:
            continue
        off, quanti = voti.most_common(1)[0]
        if quanti < max(2, 0.3 * (n - 2)):
            continue
        a, b = max(0, off - 5), min(len(ks), off + n + 5)
        sm = SequenceMatcher(None, kp[o.i1:o.i2], ks[a:b], autojunk=False)
        aggiungi([Op(*x) for x in sm.get_opcodes()], o.i1, a)
    return ug, uno
