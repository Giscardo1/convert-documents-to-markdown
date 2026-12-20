"""Text inside the figures of the guide, read by up to three engines (RapidOCR blocks written by mineru_post,
LightOnOCR-2 and Marker on the saved crop): the reading most in agreement with the others is kept and the numbers
the engines read differently are listed under the figure. Standard library only (Python 3.9)."""
import os
import re
from collections import Counter, namedtuple

from allinea import chiave
from testo import tokens

Blocco = namedtuple("Blocco", "n img inizio fine testo")
VoceFig = namedtuple("VoceFig", "figura lettura letture numeri")
IMG = re.compile(r"!\[Figure (\d+)\]\(([^)]+)\)")
TESTA = re.compile(r"\n\n> \*(?:Text inside figure|Testo dentro la figura) \d+[^\n]*(?:\n>[^\n]*)*")
PRIORITA = ("lightonocr", "marker", "rapidocr")
NOMI = {"lightonocr": "LightOnOCR-2", "marker": "Marker", "rapidocr": "RapidOCR"}
MIN_PAROLE = 8   # as mineru_post: with fewer words (photos, logos, axes) nothing is written
CONCORDE = 0.3   # word F1 the chosen reading must reach with at least one other readable reading


def blocchi(md):
    """[Blocco(n, img, inizio, fine, testo)] for every figure link; inizio = fine = end of the link if no text."""
    out = []
    for m in IMG.finditer(md):
        t = TESTA.match(md, m.end())
        if t:
            righe = t.group().strip("\n").split("\n")[1:]
            testo = "\n".join(r[2:] if r.startswith("> ") else r.lstrip(">") for r in righe)
            out.append(Blocco(int(m.group(1)), m.group(2), t.start(), t.end(), testo))
        else:
            out.append(Blocco(int(m.group(1)), m.group(2), m.end(), m.end(), ""))
    return out


def _borsa(testo):
    return Counter(chiave(t) for t in tokens(testo) if t.kind in ("parola", "numero"))


def _f1(a, b):
    comune = sum((a & b).values())
    if not comune:
        return 0.0
    p, r = comune / sum(b.values()), comune / sum(a.values())
    return 2 * p * r / (p + r)


def _plausibile(testo):
    """At least MIN_PAROLE different words of three or more Latin letters, once image links, comments and LaTeX are
    removed: OCR garbage of photos and ECG traces, and a model repeating itself, are not plausible."""
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)|<!--.*?-->|\$[^$]*\$|\\[A-Za-z]+", " ", testo or "", flags=re.S)
    return len({w.casefold() for w in re.findall(r"\b[A-Za-zÀ-ÿ]{3,}\b", t)}) >= MIN_PAROLE


def _ordine(nomi):
    return sorted(nomi, key=lambda n: (PRIORITA.index(n) if n in PRIORITA else len(PRIORITA), n))


def scegli(letture):
    """(name, text) of the plausible reading with the highest mean word F1 against the others (ties: PRIORITA);
    (None, "") when no reading is plausible."""
    valide = {n: t for n, t in letture.items() if _plausibile(t)}
    if not valide:
        return None, ""
    ordine = _ordine(valide)
    if len(ordine) == 1:
        return ordine[0], valide[ordine[0]]
    borse = {n: _borsa(t) for n, t in valide.items()}

    def punti(n):
        return sum(_f1(borse[n], borse[x]) for x in borse if x != n) / (len(borse) - 1)
    best = max(ordine, key=lambda n: (round(punti(n), 6), -ordine.index(n)))
    return best, valide[best]


def numeri_discordi(letture):
    """Numbers that some plausible readings have and others do not (sorted)."""
    insiemi = [{t.norm for t in tokens(x) if t.kind == "numero"} for x in letture.values() if _plausibile(x)]
    if len(insiemi) < 2:
        return []
    diversi = set.union(*insiemi) - set.intersection(*insiemi)

    def valore(s):
        try:
            return (0, float(s.split("-")[0]), s)
        except ValueError:
            return (1, 0.0, s)
    return sorted(diversi, key=valore)


def _righe(testo):
    testo = re.sub(r"<!--.*?-->", " ", testo, flags=re.S)
    out = []
    for r in testo.split("\n"):
        r = re.sub(r":?-{3,}:?", " ", r.strip().lstrip("#").strip())
        r = re.sub(r"(?:\|\s*){2,}", "| ", " ".join(r.replace("|", " | ").split())).strip(" |")
        if r:
            out.append(r)
    return out


def aggiorna(md, letture_fig):
    """Replace (or add) the text block of every figure with the most concordant reading.
    letture_fig = {img path as in the link, or its file name: {reading: text}} -> (md, [VoceFig])."""
    voci, edits = [], []
    for b in blocchi(md):
        letture = dict(letture_fig.get(b.img) or letture_fig.get(os.path.basename(b.img)) or {})
        if b.testo:
            letture["rapidocr"] = b.testo
        nome, testo = scegli(letture)
        valide = [n for n, t in letture.items() if _plausibile(t)]
        if not nome or len(valide) < 2:   # one readable reading alone never adds or replaces a block (it may invent)
            continue
        if max(_f1(_borsa(testo), _borsa(letture[n])) for n in valide if n != nome) < CONCORDE:
            continue   # the chosen reading must be confirmed in good part by another one
        numeri = numeri_discordi({n: letture[n] for n in valide})
        quale = f"lettura di {NOMI.get(nome, nome)}, la più concorde fra {len(valide)}"
        blocco = (f"\n\n> *Testo dentro la figura {b.n} ({quale}; controllare sulla figura):*\n"
                  + "\n".join("> " + r for r in _righe(testo)))
        if numeri:
            blocco += f"\n> *Numeri letti in modo diverso dai motori: {', '.join(numeri)}.*"
        edits.append((b.inizio, b.fine, blocco))
        voci.append(VoceFig(b.n, nome, len(valide), numeri))
    for a, z, t in reversed(edits):
        md = md[:a] + t + md[z:]
    return md, voci
