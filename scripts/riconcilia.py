"""Cautious reconciliation of the guide text (MinerU) with the other OCR readings: rules R1-R4.

R1 a passage of at least min_parole words that two readings agree on and the guide lacks: inserted as a marked block
   (modo "correggi") or marked ⚠N (modo "segnala"); seen by one reading only: listed for the control sheet.
R2 accents and single letters, always with two readings in agreement: an accent is only added (never removed, never on
   the pairs the accent distinguishes); one letter only if the other form occurs elsewhere in the document and the
   guide's form does not. In modo "segnala" they are proposals and the text is unchanged.
R3 numbers, units and symbols are never changed: ⚠N when no reading confirms them or two readings agree on another value.
R4 a passage of at least min_parole words that no reading confirms: ⚠N, never removed.
Text quoted under figures is left to figure.py. Standard library only (Python 3.9).
"""
import re
from collections import Counter, namedtuple
from statistics import median

from allinea import allinea, chiave, coppie, presente
from testo import tokens

SOGLIE = {"min_parole": 6, "accordo_passo": 0.5, "altrove": 0.8, "pagina_mancante": 0.2, "pagina_bassa": 0.85,
          "r1": True, "r2": True, "r3": True, "r4": True}   # r1-r4: each rule can be switched off (tuning)
OMOGRAFI = {"e", "è", "si", "sì", "se", "sé", "da", "dà", "la", "là", "li", "lì", "ne", "né", "te", "tè", "di", "dì"}
PRIORITA = ("lightonocr", "rapidocr", "marker")   # whose text is copied when several readings agree
Voce = namedtuple("Voce", "n tipo pagina contesto guida letture")
Corr = namedtuple("Corr", "pagina prima dopo letture")
Agg = namedtuple("Agg", "pagina testo letture in_tabella")
Esito = namedtuple("Esito", "md voci correzioni aggiunte solo_una accordo")
FIGURA = re.compile(r"^> \*(?:Text inside figure|Testo dentro la figura) \d+[^\n]*(?:\n>[^\n]*)*", re.M)
TAG = re.compile(r"</?[A-Za-z][^<>]*>")


def _ordina(nomi):
    return sorted(nomi, key=lambda n: (PRIORITA.index(n) if n in PRIORITA else len(PRIORITA), n))


def _trigrammi(keys):
    c = Counter(tuple(keys[k:k + 3]) for k in range(len(keys) - 2))
    return c or Counter([tuple(keys)])


def _concordi(a, b):
    """Share of the trigrams of the shorter passage that occur in the longer one."""
    ta, tb = _trigrammi(a), _trigrammi(b)
    if sum(ta.values()) > sum(tb.values()):
        ta, tb = tb, ta
    return sum(min(v, tb[k]) for k, v in ta.items()) / max(1, sum(ta.values()))


def _simili(a, b):
    """Symmetric likeness of two passages: shared distinct trigrams over all distinct trigrams."""
    ta, tb = set(_trigrammi(a)), set(_trigrammi(b))
    return len(ta & tb) / max(1, len(ta | tb))


def _pulisci(s):
    s = re.sub(r":?-{3,}:?", " ", TAG.sub(" ", s)).replace("|", " | ")
    return re.sub(r"(?:\|\s*){2,}", "| ", " ".join(s.split())).strip(" |")


def _contesto(md, a, b, margine=60):
    return _pulisci(md[max(0, a - margine):min(len(md), b + margine)])


def _una_lettera(a, b):
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    lungo, corto = (a, b) if len(a) > len(b) else (b, a)
    return any(lungo[:k] + lungo[k + 1:] == corto for k in range(len(lungo)))


def _maiuscole(modello, parola):
    if modello.isupper():
        return parola.upper()
    return parola[:1].upper() + parola[1:] if modello[:1].isupper() else parola


def _letture(P, letture):
    """{nome: (S, ops, pages)} for the readings that have text; S holds the page of every token."""
    out = {}
    for nome, pages in letture.items():
        S = []
        for p in sorted(pages):
            S += tokens(pages[p] or "", p)
        if S:
            out[nome] = (S, allinea(P, S), pages)
    return out


def _mappe(P, L):
    """{nome: (uguali, uno_a_uno)}: guide words confirmed by the reading, guide words aligned one to one with it
    (also where the reading has them in another place)."""
    return {nome: coppie(P, S, ops) for nome, (S, ops, _p) in L.items()}


def _pagine_guida(n, L, A):
    """Page of each guide token, from the readings aligned to it (the nearest known page where none is)."""
    pag = [None] * n
    for nome in _ordina(L):
        S = L[nome][0]
        for i, j in A[nome].items():
            if pag[i] is None:
                pag[i] = S[j].page
    last = next((p for p in pag if p is not None), None)
    for i in range(n):
        pag[i] = last = pag[i] if pag[i] is not None else last
    return pag


def _quote(L, U):
    """{nome: {page: (tokens confirmed by the guide, tokens)}} of each reading."""
    out = {}
    for nome, (S, _ops, _p) in L.items():
        ok = set(U[nome].values())
        tot, hit = Counter(), Counter()
        for j, t in enumerate(S):
            tot[t.page] += 1
            hit[t.page] += j in ok
        out[nome] = {p: (hit[p], tot[p]) for p in tot}
    return out


def _compatta(keys):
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


FINE = re.compile(r"[.?!;:|]|\n")   # a sentence or a table cell ends here


def _confine(S, pagine, k):
    """True when a sentence or a cell ends between the tokens k-1 and k of a reading (or the text is unknown)."""
    if pagine is None or k <= 0 or k >= len(S) or S[k - 1].page != S[k].page:
        return True
    return bool(FINE.search((pagine.get(S[k].page) or "")[S[k - 1].end:S[k].start]))


def _taglia(j1, j2, confermati):
    """Drop from both ends of a reading's passage the words that the guide has in another place (found by the
    realignment of coppie): only the missing part is kept."""
    while j1 < j2 and j1 in confermati:
        j1 += 1
    while j2 > j1 and j2 - 1 in confermati:
        j2 -= 1
    return j1, j2


def _a_confini(S, pagine, j1, j2, minimo, passi=15):
    """A passage that begins in the middle of a sentence starts where that sentence or cell starts (the alignment
    may have paired its first words with another place of the guide); one that ends inside the next sentence stops
    where its own ends, if at least minimo words remain. At most passi words each way."""
    if not _confine(S, pagine, j1):
        k = next((k for k in range(j1 - 1, max(-1, j1 - passi - 1), -1) if _confine(S, pagine, k)), None)
        if k is not None:
            j1 = k
    if not _confine(S, pagine, j2):
        k = next((k for k in range(j2 - 1, max(j1, j2 - passi - 1), -1) if _confine(S, pagine, k)), None)
        if k is not None and sum(1 for t in S[j1:k] if t.kind == "parola") >= minimo:
            j2 = k
    return j1, j2


def _candidati(L, soglie, U):
    """Passages a reading has and the guide lacks (insertions, or replacements three times longer), trimmed to the
    missing part. A passage the same reading has on another page too, numbers aside, is a running head or foot."""
    out = []
    for nome, (S, ops, pagine) in L.items():
        parole, confermati = {}, set(U[nome].values())
        for t in S:
            if t.kind == "parola":
                parole.setdefault(t.page, []).append(t)
        for o in ops:
            if o.tag not in ("insert", "replace") or (o.tag == "replace" and (o.i2 - o.i1) * 3 > (o.j2 - o.j1)):
                continue
            j1, j2 = _taglia(o.j1, o.j2, confermati)
            if sum(1 for t in S[j1:j2] if t.kind == "parola") >= soglie["min_parole"]:   # never grow a fragment
                e1, e2 = _a_confini(S, pagine, j1, j2, soglie["min_parole"])
                j1, j2 = (e1 if j1 == o.j1 else j1), (e2 if j2 == o.j2 else j2)   # ends set by the alignment alone
            span = S[j1:j2]
            senza_numeri = [chiave(t) for t in span if t.kind == "parola"]
            if len(senza_numeri) < soglie["min_parole"]:
                continue
            if any(presente(senza_numeri, toks, 0.8) for p, toks in parole.items() if p != span[0].page):
                continue
            out.append({"nome": nome, "i": o.i1, "j1": j1, "j2": j2, "pagina": span[0].page,
                        "keys": _compatta([chiave(t) for t in span])})
    return out


def _gruppi(cand, soglie):
    """Candidates of different readings that tell the same passage at nearly the same place."""
    gruppi = []
    for c in sorted(cand, key=lambda c: (c["i"], c["nome"])):
        for g in gruppi:
            if c["nome"] not in {x["nome"] for x in g} and any(
                    abs(c["i"] - x["i"]) <= 30 and _concordi(c["keys"], x["keys"]) >= soglie["accordo_passo"]
                    for x in g):
                g.append(c)
                break
        else:
            gruppi.append([c])
    return gruppi


def _testo_span(pages, S, j1, j2):
    parts = []
    for p in sorted({t.page for t in S[j1:j2]}):
        ts = [t for t in S[j1:j2] if t.page == p]
        parts.append(pages[p][ts[0].start:ts[-1].end])
    return _pulisci(" ".join(parts))


def _testo_pagina(md):
    return "\n>\n".join("> " + x for x in (_pulisci(p) for p in re.split(r"\n\s*\n", md)) if x)


def _dove(md, P, i):
    """Where a missing passage goes: (position, in_tabella). End of the paragraph that holds the guide word before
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


def _ancora_pagina(S, ops, pagina):
    """Guide position after which a page that the guide lacks would go."""
    j0 = next(j for j, t in enumerate(S) if t.page == pagina)
    return max((o.i2 for o in ops if o.tag == "equal" and o.j2 <= j0), default=0)


def _ripetuti(keys):
    """Share of a passage's word trigrams that occur more than once in it: a reading that writes a merged table
    cell on every column (Docling) repeats a whole question, and a set of trigrams does not see it."""
    c = Counter(tuple(keys[k:k + 3]) for k in range(len(keys) - 2))
    tot = sum(c.values())
    return sum(n for n in c.values() if n > 1) / tot if tot else 0.0


def _rappresentante(g):
    """The reading of a passage most like the others (ties: PRIORITA), among the copies with the least internal
    repetition."""
    ordine = _ordina({c["nome"] for c in g})
    rip = [_ripetuti(c["keys"]) for c in g]
    scelte = [c for c, r in zip(g, rip) if r <= min(rip) + 0.1]

    def punti(c):
        altri = [x for x in g if x is not c]
        return sum(_simili(c["keys"], x["keys"]) for x in altri) / max(1, len(altri))
    return max(scelte, key=lambda c: (round(punti(c), 6), -ordine.index(c["nome"])))


def _r1(md, P, L, Q, U, soglie):
    """-> (passages to add [(i, Agg, pos, in_tab)], seen by one reading [Agg])."""
    mancanti = {}
    for nome, quote in Q.items():
        for p, (hit, tot) in quote.items():
            if tot >= 2 * soglie["min_parole"] and hit / tot < soglie["pagina_mancante"]:
                mancanti.setdefault(p, []).append(nome)
    mancanti = {p: n for p, n in mancanti.items() if len(n) >= 2}
    add, sola = [], []
    for p, nomi in sorted(mancanti.items()):
        nome = _ordina(nomi)[0]
        S, ops, pages = L[nome]
        i = _ancora_pagina(S, ops, p)
        pos, tab = _dove(md, P, i)
        add.append((i, Agg(p, _testo_pagina(pages[p]), tuple(sorted(nomi)), tab), pos, "pagina"))
    for g in _gruppi([c for c in _candidati(L, soglie, U) if c["pagina"] not in mancanti], soglie):
        rep = _rappresentante(g)
        if presente(rep["keys"], P, soglie["altrove"]):
            continue
        S, _ops, pages = L[rep["nome"]]
        testo = _testo_span(pages, S, rep["j1"], rep["j2"])
        nomi = tuple(sorted({c["nome"] for c in g}))
        if len(nomi) < 2:
            sola.append(Agg(rep["pagina"], testo, nomi, False))
            continue
        pos, tab = _dove(md, P, rep["i"])
        add.append((rep["i"], Agg(rep["pagina"], testo, nomi, tab), pos, "passo"))
    return add, sola


def _blocco(agg, genere):
    if genere == "pagina":
        return f"> **Pagina {agg.pagina} non letta dal testo guida: testo di {_ordina(agg.letture)[0]}**\n>\n{agg.testo}"
    if agg.in_tabella:
        return f"> **Riga mancante nella tabella sopra** (letta da {', '.join(agg.letture)}, p. {agg.pagina}): {agg.testo}"
    return f"> **Passo mancante aggiunto** (letto da {', '.join(agg.letture)}, p. {agg.pagina}): {agg.testo}"


def _r2(md, P, L, A, fig, pag):
    """-> [(token index, Corr)] for accents and single letters confirmed by two readings."""
    conta = Counter(t.norm for t in P if t.kind == "parola")
    out = []
    for i, t in enumerate(P):
        if t.kind != "parola" or fig[i] or "$" in md[t.start:t.end]:
            continue
        alt = {}
        for nome, m in A.items():
            j = m.get(i)
            s = L[nome][0][j] if j is not None else None
            if s is not None and s.kind == "parola" and s.norm != t.norm:
                alt.setdefault(s.norm, (s, []))[1].append(nome)
        for norm, (s, nomi) in alt.items():
            if len(nomi) < 2:
                continue
            accento = (t.base == t.norm and s.base == t.base and s.norm != s.base
                       and t.norm not in OMOGRAFI and norm not in OMOGRAFI)
            lettera = (len(t.norm) >= 4 and t.norm.isalpha() and norm.isalpha() and _una_lettera(t.norm, norm)
                       and conta[norm] >= 1 and conta[t.norm] == 1)
            if accento or lettera:
                prima = md[t.start:t.end]
                out.append((i, Corr(pag[i], prima, _maiuscole(prima, norm), tuple(sorted(nomi)))))
                break
    return out


def _r4(P, L, sup, fig, soglie):
    """Spans (lists of guide token indices) that no reading confirms, anywhere."""
    spans, cur = [], []
    for i, t in enumerate(P):
        if t.kind == "richiamo":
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
        if sum(P[i].kind == "parola" for i in s) < soglie["min_parole"]:
            continue
        keys = [chiave(P[i]) for i in s]
        if not any(presente(keys, S, soglie["altrove"]) for S, _o, _p in L.values()):
            out.append(s)
    return out


def _r3(P, L, A, sup, fig, salta):
    """-> [(i, letture)] numbers and symbols that no reading confirms or two readings read otherwise."""
    out, ultimo = [], None
    for i, t in enumerate(P):
        if t.kind not in ("numero", "simbolo") or fig[i] or i in salta or (t.start, t.end) == ultimo:
            continue
        letture, diversi = {}, Counter()
        for nome in _ordina(A):
            j = A[nome].get(i)
            s = L[nome][0][j] if j is not None else None
            letture[nome] = s.text if s is not None else "—"
            if s is not None and s.kind == t.kind and s.norm != t.norm:
                diversi[s.norm] += 1
        if not sup[i] or (diversi and max(diversi.values()) >= 2):
            out.append((i, letture))
            ultimo = (t.start, t.end)   # one mark per formula: its tokens share one span
    return out


def _applica(md, edits):
    """Apply (pos, ordine, fine, testo) edits from the end of the text, so that earlier positions stay valid."""
    for pos, _o, fine, testo in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        md = md[:pos] + testo + md[fine:]
    return md


def riconcilia(md, letture, modo="segnala", soglie=None, primo=1):
    """Guide Markdown + {reading: {page: Markdown}} -> Esito(md, voci, correzioni, aggiunte, solo_una, accordo).
    primo: number of the first mark (a document read in several stretches keeps one numbering)."""
    soglie = dict(SOGLIE, **(soglie or {}))
    P = tokens(md)
    L = _letture(P, letture)
    if not P or not L:
        return Esito(md, [], [], [], [], {})
    M = _mappe(P, L)
    A, U = {n: m[1] for n, m in M.items()}, {n: m[0] for n, m in M.items()}
    sup = [frozenset(n for n in U if i in U[n]) for i in range(len(P))]
    Q = _quote(L, U)
    per = {}
    for quote in Q.values():
        for p, (hit, tot) in quote.items():
            per.setdefault(p, []).append(hit / tot)
    accordo = {p: median(v) for p, v in per.items()}
    zone = [(m.start(), m.end()) for m in FIGURA.finditer(md)]
    fig = [any(a <= t.start < b for a, b in zone) for t in P]
    pag = _pagine_guida(len(P), L, A)
    edits, segni, aggiunte, correzioni = [], [], [], []
    add, sola = _r1(md, P, L, Q, U, soglie) if soglie["r1"] else ([], [])
    for i, agg, pos, genere in add:
        if modo == "correggi":
            aggiunte.append(agg)
            blocco = _blocco(agg, genere)
            edits.append((pos, 1, pos, blocco + "\n\n" if pos == 0 else "\n\n" + blocco))
        else:
            at = P[i - 1].end if i > 0 else 0
            segni.append((at, "pagina mancante" if genere == "pagina" else "mancante", agg.pagina,
                          _contesto(md, at, at), "", {n: agg.testo[:300] for n in agg.letture}))
    for i, c in (_r2(md, P, L, A, fig, pag) if soglie["r2"] else []):
        correzioni.append(c)
        if modo == "correggi":
            edits.append((P[i].start, 0, P[i].end, c.dopo))
    spans = _r4(P, L, sup, fig, soglie) if soglie["r4"] else []
    for s in spans:
        a, b = P[s[0]].start, P[s[-1]].end
        segni.append((b, "non confermato", pag[s[-1]], _contesto(md, a, b, 0), _pulisci(md[a:b]), {}))
    for i, lett in (_r3(P, L, A, sup, fig, {i for s in spans for i in s}) if soglie["r3"] else []):
        t = P[i]
        segni.append((t.end, "numero", pag[i], _contesto(md, t.start, t.end), md[t.start:t.end], lett))
    voci = []
    for n, (pos, tipo, pagina, contesto, guida, lett) in enumerate(sorted(segni, key=lambda v: v[0]), primo):
        voci.append(Voce(n, tipo, pagina, contesto, guida, lett))
        edits.append((pos, 0, pos, f"⚠{n}"))
    return Esito(_applica(md, edits), voci, correzioni, aggiunte, sola, accordo)
