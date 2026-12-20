"""Control sheet written at the top of a document read at the maximum level: what was read with what, what was
corrected, where to look. Italian text. Standard library only (Python 3.9)."""
from riconcilia import SOGLIE

NOMI = {"mineru": "MinerU", "rapidocr": "RapidOCR", "lightonocr": "LightOnOCR-2", "marker": "Marker"}
ORDINE_GUIDA = ("mineru", "lightonocr", "rapidocr")   # the same order as massima.GUIDE


def _n(nome):
    return NOMI.get(nome, nome)


def _cella(s, n=120):
    s = " ".join(str(s).split()).replace("|", "\\|")
    return s if len(s) <= n else s[:n - 1] + "…"


def _durata(sec):
    sec = int(round(sec or 0))
    return f"{sec // 60} min {sec % 60} s" if sec >= 60 else f"{sec} s"


def _pagine(lista):
    return ", ".join(str(p) for p in lista) if lista else "nessuna"


def scheda(meta, esito, voci_fig):
    """meta: motori, mancanti, esclusi (left out at installation), secondi, modo, pagine, guida. Returns Markdown
    ending with a '---' line."""
    corr = "applicate" if meta.get("modo") == "correggi" else "proposte, testo non cambiato"
    controllo = [_n(n) for n in meta.get("motori", {}) if n != meta.get("guida")]
    n_pag = len(meta.get("pagine") or [])
    guida = meta.get("guida")
    prima = ORDINE_GUIDA[:ORDINE_GUIDA.index(guida)] if guida in ORDINE_GUIDA else ()
    ripiego = f" al posto di {' e '.join(_n(g) for g in prima)}" if prima else ""
    esclusi = "".join(f" ({_n(x)} non installato)" for x in meta.get("esclusi") or ())
    righe = ["## Scheda di controllo", "",
             f"*Lettura massima di {n_pag} {'pagina' if n_pag == 1 else 'pagine'} in {_durata(meta.get('secondi'))}, "
             f"modo «{'correggi' if meta.get('modo') == 'correggi' else 'solo segnalazioni'}»: testo guida "
             f"{_n(guida)}{ripiego}; letture di controllo {', '.join(controllo) or 'nessuna'}{esclusi}. "
             "Tutto letto su questo Mac.*", ""]
    if meta.get("mancanti"):
        righe += [f"**Letture non riuscite**: {', '.join(_n(m) for m in meta['mancanti'])}: le correzioni richiedono "
                  "comunque due letture concordi.", ""]
    basse = sorted(p for p, q in esito.accordo.items() if q < SOGLIE["pagina_bassa"])
    righe += [f"- Passi aggiunti: {len(esito.aggiunte)} · correzioni di accenti e lettere ({corr}): "
              f"{len(esito.correzioni)} · segni «⚠» nel testo: {len(esito.voci)}",
              f"- Pagine con accordo basso fra i motori, da ricontrollare per intero: {_pagine(basse)}",
              f"- Passi letti da una sola lettura di controllo, non inseriti: {len(esito.solo_una)}", ""]
    if esito.voci:
        righe += ["### Segni nel testo", "", "| ⚠ | Pagina | Tipo | Nel testo | Altre letture |", "|---|---|---|---|---|"]
        for v in esito.voci:
            altre = " · ".join(f"{_n(k)}: {x}" for k, x in v.letture.items()) or "nessuna lettura lo conferma"
            nel = v.guida or (f"assente · intorno: {v.contesto}" if v.tipo.endswith("mancante") else v.contesto)
            righe.append(f"| {v.n} | {v.pagina or '?'} | {v.tipo} | {_cella(nel)} | {_cella(altre)} |")
        righe.append("")
    for titolo, lista in (("Passi aggiunti", esito.aggiunte), ("Passi letti da una sola lettura", esito.solo_una)):
        if lista:
            righe += [f"### {titolo}", ""]
            righe += [f"- p. {a.pagina} ({', '.join(_n(x) for x in a.letture)}): «{_cella(a.testo, 200)}»" for a in lista]
            righe.append("")
    if esito.correzioni:
        righe += [f"### Correzioni {corr}", ""]
        righe += [f"- p. {c.pagina}: {c.prima} → {c.dopo} ({', '.join(_n(x) for x in c.letture)})" for c in esito.correzioni]
        righe.append("")
    if voci_fig:
        righe += ["### Figure", ""]
        for f in voci_fig:
            num = ", ".join(f.numeri) if f.numeri else "nessuno"
            righe.append(f"- Figura {f.figura}: testo di {_n(f.lettura)} ({f.letture} letture leggibili); "
                         f"numeri letti in modo diverso: {num}")
        righe.append("")
    return "\n".join(righe) + "\n---\n"
