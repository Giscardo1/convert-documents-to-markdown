"""Maximum level for one stretch of pages to read by OCR (a PDF or an image): four readings one after the other,
cautious reconciliation (riconcilia), text inside the figures from three readings (figure), control sheet at the top
(scheda). Standard library only (Python 3.9); the engines run in their own environments (lettori)."""
import os
import re
import time

import figure as figure_mod
import lettori
from lettori import LetturaFallita
from pagine import unisci
from riconcilia import riconcilia
from scheda import ORDINE_GUIDA as GUIDE   # guide text: MinerU, else LightOnOCR-2, else Docling + RapidOCR
from scheda import NOMI, scheda

TESTO_FIGURA = re.compile(r"\n\n> \*(?:Text inside figure|Testo dentro la figura) \d+[^\n]*(?:\n>[^\n]*)*")


def _cartella(dst, tmp, tieni):
    if tieni and dst:
        return os.path.splitext(dst)[0] + "_letture"
    return os.path.join(tmp, "letture")


def _rimappa(pagine_lettura, pagine_doc):
    """Pages 1..k of the stretch -> the document's page numbers."""
    if not pagine_doc:
        return pagine_lettura
    return {(pagine_doc[k - 1] if 0 < k <= len(pagine_doc) else k): v for k, v in pagine_lettura.items()}


def _testo_guida(nome, r):
    return r["md"] if nome == "mineru" else unisci([r["pagine"][p] for p in sorted(r["pagine"])])


def leggi(src, dst, tmp, modo="segnala", tieni_letture=False, figure=True, pagine=None, primo=1, testo_figure=True):
    """-> (Markdown with the control sheet at the top, info). Raises LetturaFallita if no guide text can be read.
    pagine: the document's page numbers of this stretch (None: the whole document); primo: number of the first mark;
    testo_figure False: no text read inside the figures. info["testa"] is the part above the text (comment and sheet)."""
    t0 = time.time()
    cart = _cartella(dst, tmp, tieni_letture)
    figdir = os.path.splitext(dst)[0] + "_figure" if figure and dst else None
    letture, mancanti, versioni, esclusi = {}, [], {}, list(lettori.esclusi())
    for nome in lettori.LETTORI:   # one after the other: two models together would not fit in 16 GB
        if nome in esclusi:
            continue
        try:
            letture[nome] = lettori.leggi(nome, src, cart, tmp, figure_dir=figdir if nome == "mineru" else None)
            versioni[nome] = letture[nome].get("versione") or NOMI.get(nome, nome)
        except LetturaFallita:
            mancanti.append(nome)
    guida = next((n for n in GUIDE if n in letture and (letture[n].get("md") or letture[n].get("pagine"))), None)
    if guida is None:
        raise LetturaFallita("massima", "no reading of the guide text succeeded")
    secondarie = {n: _rimappa(r["pagine"], pagine) for n, r in letture.items() if n != guida and r.get("pagine")}
    esito = riconcilia(_testo_guida(guida, letture[guida]), secondarie, modo=modo, primo=primo)
    md, voci_fig = esito.md, []
    figs = (letture["mineru"].get("figure") or []) if guida == "mineru" and testo_figure else []
    if figs:
        lf = {}
        for nome in ("lightonocr", "marker"):
            if nome not in letture:
                continue
            try:
                for img, t in lettori.leggi_immagini(nome, figs, tmp).items():
                    lf.setdefault(os.path.basename(img), {})[nome] = t
            except LetturaFallita:
                pass
        md, voci_fig = figure_mod.aggiorna(md, lf)
    if not testo_figure:
        md = TESTO_FIGURA.sub("", md)
    secondi = time.time() - t0
    pag = sorted(pagine) if pagine else sorted({p for r in secondarie.values() for p in r}) or [1]
    meta = {"motori": versioni, "mancanti": mancanti, "esclusi": esclusi, "secondi": secondi, "modo": modo,
            "pagine": pag, "guida": guida}
    altri = ", ".join(v for n, v in versioni.items() if n != guida) or "nessuna altra lettura"
    testa = (f"<!-- Pagine scansionate lette al livello massimo su questo Mac: testo guida {versioni[guida]}, "
             f"confrontato con {altri}; nulla è uscito dal Mac. Controllare numeri, dosi e simboli sull'originale. "
             "-->\n\n" + scheda(meta, esito, voci_fig) + "\n")
    info = {"mancanti": mancanti, "esclusi": esclusi, "secondi": round(secondi, 1), "voci": len(esito.voci),
            "guida": guida, "correzioni": len(esito.correzioni), "aggiunte": len(esito.aggiunte),
            "figure": len(voci_fig), "testa": testa}
    return testa + md, info
