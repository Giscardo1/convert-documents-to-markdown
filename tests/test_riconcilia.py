import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from riconcilia import riconcilia  # noqa: E402

P1 = "Il paziente pratica nuoto da dieci anni."
P2 = "Nessun sintomo durante lo sforzo massimale."
PASSO = "Riferisce palpitazioni sporadiche dopo il caffè del mattino."
GUIDA = P1 + "\n\n" + P2
CON = P1 + " " + PASSO + "\n\n" + P2


def due(testo, pagina=2, terzo=None):
    """Two readings that agree on testo; the third (marker) reads terzo (the guide's text by default)."""
    return {"rapidocr": {pagina: testo}, "lightonocr": {pagina: testo}, "marker": {pagina: terzo or GUIDA}}


def cifre(md):
    md = re.sub(r"⚠\d+", "", md)
    md = "\n".join(l for l in md.split("\n") if not l.startswith("> **"))
    return re.findall(r"\d+", md)


class TestR1(unittest.TestCase):
    def test_r1_inserisce_passo_visto_da_due(self):
        e = riconcilia(GUIDA, due(CON), modo="correggi")
        self.assertIn("> **Passo mancante aggiunto** (letto da lightonocr, rapidocr, p. 2): Riferisce palpitazioni", e.md)
        self.assertLess(e.md.index("Passo mancante"), e.md.index("Nessun sintomo"))
        self.assertEqual(len(e.aggiunte), 1)

    def test_r1_una_sola_lettura_solo_scheda(self):
        letture = {"rapidocr": {2: CON}, "lightonocr": {2: GUIDA}, "marker": {2: GUIDA}}
        e = riconcilia(GUIDA, letture, modo="correggi")
        self.assertEqual((e.md, e.aggiunte, len(e.solo_una)), (GUIDA, [], 1))

    def test_r1_nessun_doppione_se_altrove(self):
        guida = P1 + "\n\n" + P2 + "\n\n" + PASSO
        e = riconcilia(guida, due(CON, terzo=CON), modo="correggi")
        self.assertEqual((e.aggiunte, [v.tipo for v in e.voci]), ([], []))

    def test_r1_riga_tabella_dopo_la_tabella(self):
        guida = "<table><tr><td>Domanda uno sul dolore toracico</td><td>NO</td></tr></table>\n\nTesto dopo."
        lettura = ("| Domanda uno sul dolore toracico | NO |\n"
                   "| Hai un familiare morto improvvisamente prima dei cinquanta anni | NO |\n\nTesto dopo.")
        e = riconcilia(guida, due(lettura, terzo=guida), modo="correggi")
        self.assertIn("> **Riga mancante nella tabella sopra** (letta da lightonocr, rapidocr, p. 2)", e.md)
        self.assertGreater(e.md.index("Riga mancante"), e.md.index("</table>"))
        self.assertTrue(e.aggiunte[0].in_tabella)

    def test_r1_pagina_mancante_inserita_intera(self):
        p2 = ("Seconda pagina del referto con la descrizione completa del test da sforzo massimale eseguito su "
              "cicloergometro con incrementi di venticinque watt ogni due minuti fino all'esaurimento.")
        letture = {n: {1: GUIDA, 2: p2} for n in ("rapidocr", "lightonocr", "marker")}
        e = riconcilia(GUIDA, letture, modo="correggi")
        self.assertEqual([a.pagina for a in e.aggiunte], [2])
        self.assertIn("> **Pagina 2 non letta dal testo guida: testo di lightonocr**", e.md)

    def test_r1_testatine_ignorate(self):
        testa = "Protocolli cardiologici per il giudizio di idoneità COCIS 2023 pagina"
        letture = {n: {1: testa + " 3\n\n" + P1, 2: testa + " 4\n\n" + P2} for n in ("rapidocr", "lightonocr")}
        e = riconcilia(GUIDA, letture, modo="correggi")
        self.assertEqual((e.aggiunte, e.solo_una), ([], []))

    def test_r1_testo_della_lettura_piu_concorde(self):
        rumore = "Risposte | | |\n|---|---|\n"
        letture = {"rapidocr": {2: CON}, "marker": {2: CON}, "lightonocr": {2: P1 + "\n\n" + rumore + PASSO + "\n\n" + P2}}
        e = riconcilia(GUIDA, letture, modo="correggi")
        self.assertNotIn("---", e.md)
        self.assertIn("Riferisce palpitazioni", e.md)

    def test_r1_solo_la_parte_mancante(self):
        cap = "Figura 6 Algoritmo proposto per la valutazione degli atleti con extrasistoli ventricolari."
        nota = "Il monitoraggio Holter dovrebbe avere preferibilmente dodici derivazioni con una seduta di allenamento."
        g = cap + "\n\n" + P2 + "\n\n" + P1
        e = riconcilia(g, due(P2 + "\n\n" + P1 + "\n\n" + cap + " " + nota, terzo=g), modo="correggi")
        self.assertIn("p. 2): Il monitoraggio Holter", e.md)

    def test_r1_intestazioni_ripetute_non_inserite(self):
        h = "Pattern comuni negli atleti allenati"
        g = h + "\n\n" + P1 + "\n\n" + P2
        r = " | ".join([h] * 4) + "\n\n" + P1 + "\n\n" + P2
        e = riconcilia(g, due(r, terzo=g), modo="correggi")
        self.assertEqual(e.aggiunte, [])

    def test_r1_modo_segnala_solo_segno(self):
        e = riconcilia(GUIDA, due(CON), modo="segnala")
        self.assertNotIn("Passo mancante", e.md)
        self.assertIn("⚠1", e.md)
        self.assertEqual(e.voci[0].tipo, "mancante")


def tre(guida, lettura):
    """rapidocr and lightonocr read `lettura`, marker reads the guide."""
    return {"rapidocr": {1: lettura}, "lightonocr": {1: lettura}, "marker": {1: guida}}


class TestR1Celle(unittest.TestCase):
    def test_r1_rappresentante_senza_cella_ripetuta(self):
        """Docling writes a merged table cell on every column: that copy must not be the one inserted."""
        testa = "| Domande | Risposte |\n|---|---|\n| Prima domanda della scheda sulla salute del cuore | NO |\n"
        d_a = "Hai mai avuto dolore al petto o palpitazioni car- diache durante uno sforzo fisico intenso o una gara?"
        d_b = "Hai mai avuto dolore al petto o palpitazioni cardiache durante uno sforzo fisico intenso o una gara?"
        letture = {"rapidocr": {1: testa + f"| {d_a} | {d_a} |"}, "marker": {1: testa + f"| {d_a} | NO Si |"},
                   "lightonocr": {1: testa + f"| {d_b} | NO |"}}
        e = riconcilia(testa, letture, modo="correggi")
        self.assertEqual(len(e.aggiunte), 1)
        self.assertEqual(e.aggiunte[0].testo.count("dolore al petto"), 1, e.aggiunte[0].testo)

    def test_r1_non_taglia_a_meta_frase(self):
        """COCIS p. 27: the skipped question begins like the next one; its first words must not be cut off because
        the guide has them in the next question."""
        testa = "| Domande | Risposte |\n|---|---|\n"
        q2 = "| Hai un qualsiasi membro della famiglia o parente con qualche problema cardiaco invalidante? | NO |\n"
        q1 = ("| Hai un qualsiasi membro della famiglia o parente morto per problemi cardiaci prima dei 50 anni "
              "di età? | NO |\n")
        e = riconcilia(testa + q2, {n: {1: testa + q1 + q2} for n in ("rapidocr", "lightonocr", "marker")},
                       modo="correggi")
        self.assertEqual(len(e.aggiunte), 1)
        self.assertTrue(e.aggiunte[0].testo.startswith("Hai un qualsiasi membro della famiglia o parente morto"),
                        e.aggiunte[0].testo)

    def test_r1_inizio_rubato_da_un_altra_riga(self):
        """COCIS p. 27 on the bench: the next row is garbled in the readings, so the alignment pairs the skipped
        question's first words with the next question of the guide; the passage must still begin at its cell."""
        testa = "| Domande | Risposte |\n|---|---|\n"
        g = testa + "| Hai un qualsiasi membro della famiglia o parente con qualche problema cardiaco invalidante? | NO |\n"
        q1 = ("| Hai un qualsiasi membro della famiglia o parente morto per problemi cardiaci prima dei 50 anni "
              "di età? | NO |\n")
        q2 = ("| Hai un qualsiasi inspiegabili svenimenti crisi convulsive membro della fami- glia o parente con "
              "qualche problema invalidante | NO |\n")
        e = riconcilia(g, {n: {1: testa + q1 + q2} for n in ("rapidocr", "lightonocr", "marker")}, modo="correggi")
        self.assertTrue(e.aggiunte, e.md)
        self.assertTrue(e.aggiunte[0].testo.startswith("Hai un qualsiasi membro della famiglia o parente morto"),
                        e.aggiunte[0].testo)

    def test_r1_nessun_passo_da_un_simbolo_in_piu(self):
        """JAHA on the bench: the readings write β where MinerU's LaTeX has \\beta; a one-symbol insertion must not
        grow into the whole sentence and be inserted again."""
        g = ("The univariate regression analysis demonstrated that $V_{O2peak index}$ was significantly correlated "
             "with being active ( $\\beta=0.47, P<0.001$ ), weekly metabolic equivalent of task scores of training.")
        r = ("The univariate regression analysis demonstrated that Vo2peakindex was significantly correlated with "
             "being active (β=0.47, P<0.001), weekly metabolic equivalent of task scores of training.")
        e = riconcilia(g, {n: {1: r} for n in ("rapidocr", "lightonocr", "marker")}, modo="correggi")
        self.assertEqual(e.aggiunte, [], e.md)

    def test_r1_didascalia_spostata_con_testatina(self):
        """R_EHJS on the bench: LightOnOCR writes '<!-- image -->' then a lone 'image' after each picture; with the
        running head above it, a caption the guide has elsewhere was inserted again."""
        testa = "Diagnostic and prognostic ECG features in HCM"
        didasc = ("Figure 5 Elite male athlete, 28 years old, with sarcomeric HCM (MYBPC3 and TTN2). ECG: isolated "
                  "T-wave inversion in aVL (arrow). Echo: septal and lateral maximal wall thickness 17 mm.")
        c1 = "Body text of page one about athletes and hypertrophic cardiomyopathy screening protocols in clinics."
        c2 = "More body text on page two describing electrocardiogram findings in detail for the whole cohort."
        g = c1 + "\n\n" + c2 + "\n\n![Figure 1](x_figure/figure_01.png)\n\n" + didasc
        p1 = f"{testa}\n\nC176\n\n{c1}"
        p2 = f"{testa}\n\nC177\n\n<!-- image -->\n\nimage\n\n{didasc}\n\n<!-- image -->\n\nimage\n\n{c2}"
        e = riconcilia(g, {n: {1: p1, 2: p2} for n in ("rapidocr", "lightonocr", "marker")}, modo="correggi")
        self.assertEqual(e.aggiunte, [], e.md)

    def test_passo_portato_ai_confini_della_frase(self):
        """A passage that starts inside a sentence starts with it; one that spills into the next cell stops before."""
        from riconcilia import _a_confini
        from testo import tokens
        a = ("| Hai un qualsiasi membro della famiglia o parente morto per problemi cardiaci prima dei 50 anni? | NO "
             "| Hai un qualsiasi inspiegabili svenimenti")
        S = tokens(a, page=1)
        testi = [t.text for t in S]
        fine, secondo_hai = testi.index("inspiegabili"), len(testi) - 1 - testi[::-1].index("Hai")
        self.assertEqual(_a_confini(S, {1: a}, testi.index("morto"), fine, 6), (0, secondo_hai))
        b = "Il paziente riferisce palpitazioni. Durante lo sforzo massimale non compaiono sintomi."
        S = tokens(b, page=1)
        i = [t.text for t in S].index("Durante")
        self.assertEqual(_a_confini(S, {1: b}, i, len(S), 6), (i, len(S)))

    def test_rappresentante_evita_la_copia_ripetuta(self):
        """COCIS p. 27 on the bench: RapidOCR's copy held the question twice, yet its trigram set was the most
        like the others."""
        from riconcilia import _rappresentante
        coda = "parente morto per problemi car diaci o che ha avuto una morte improvvisa inaspettata prima dei 50 anni"
        luce = ("risposte hai un qualsiasi membro della famiglia o " + coda.replace("car diaci", "cardiaci")
                + " no si").split()
        rapido = ("o " + coda + " hai un qualsiasi membro della famiglia o " + coda
                  + " no si hai un qualsiasi membro della fami glia").split()
        marcatore = (coda.split(" ", 1)[1] + " no si hai un qualsiasi").split()
        g = [{"nome": "lightonocr", "keys": luce}, {"nome": "rapidocr", "keys": rapido},
             {"nome": "marker", "keys": marcatore}]
        self.assertNotEqual(_rappresentante(g)["nome"], "rapidocr")


class TestR2(unittest.TestCase):
    def test_r2_aggiunge_accento_con_due(self):
        e = riconcilia("La attivita fisica regolare", tre("La attivita fisica regolare", "La attività fisica regolare"),
                       modo="correggi")
        self.assertEqual((e.md, len(e.correzioni)), ("La attività fisica regolare", 1))

    def test_r2_mai_togliere_accento(self):
        g = "Risposta SÌ alla domanda"
        self.assertEqual(riconcilia(g, tre(g, "Risposta SI alla domanda"), modo="correggi").md, g)

    def test_r2_omografi_intatti(self):
        g = "Il cuore e sano"
        self.assertEqual(riconcilia(g, tre(g, "Il cuore è sano"), modo="correggi").md, g)

    def test_r2_lettera_solo_se_forma_altrove(self):
        g = "Il pazlente riferisce dolore. Il paziente sta bene."
        e = riconcilia(g, tre(g, g.replace("pazlente", "paziente")), modo="correggi")
        self.assertEqual(e.md, "Il paziente riferisce dolore. Il paziente sta bene.")
        g2 = "Il pazlente riferisce dolore."
        self.assertEqual(riconcilia(g2, tre(g2, "Il paziente riferisce dolore."), modo="correggi").md, g2)

    def test_r2_modo_segnala_solo_proposta(self):
        g = "La attivita fisica regolare"
        e = riconcilia(g, tre(g, "La attività fisica regolare"), modo="segnala")
        self.assertEqual((e.md, len(e.correzioni)), (g, 1))


class TestR3R4(unittest.TestCase):
    def test_r3_numero_non_confermato_segnato(self):
        g = "Frequenza 58 battiti al minuto"
        e = riconcilia(g, tre("Frequenza 68 battiti al minuto", "Frequenza 68 battiti al minuto"), modo="correggi")
        self.assertIn("58⚠1", e.md)
        self.assertEqual(e.voci[0].tipo, "numero")

    def test_r3_varianti_di_forma_senza_segno(self):
        g = "p 0,05 e intervallo 1–3 con soglia ≥ 130 ms"
        e = riconcilia(g, tre(g, "p 0.05 e intervallo 1-3 con soglia ≥130 ms"), modo="correggi")
        self.assertNotIn("⚠", e.md)

    def test_r3_richiami_ignorati(self):
        g = "come descritto da Rossi$^{12}$ nel lavoro"
        e = riconcilia(g, tre("come descritto da Rossi nel lavoro", "come descritto da Rossi nel lavoro"), modo="correggi")
        self.assertNotIn("⚠", e.md)

    def test_r3_formula_un_solo_segno(self):
        g = "soglia $\\geq2$ battiti"
        e = riconcilia(g, tre("soglia 22 battiti", "soglia 22 battiti"), modo="correggi")
        self.assertEqual(e.md.count("⚠"), 1)

    def test_r3_numeri_di_un_paragrafo_spostato(self):
        x = "Ulteriori esami sono indicati quando si registrano ≥2 extrasistoli nel tracciato a riposo."
        y = ("Il paziente pratica nuoto da dieci anni senza alcun sintomo riferito durante lo sforzo e senza "
             "nessuna limitazione funzionale.")
        e = riconcilia(x + "\n\n" + y, tre(y + "\n\n" + x, y + "\n\n" + x), modo="correggi")
        self.assertNotIn("⚠", e.md)

    def test_r4_passo_non_confermato_segnato(self):
        g = "Testo comune a tutti. Frase inventata dal modello senza alcun riscontro reale qui. Fine comune."
        r = "Testo comune a tutti. Fine comune."
        e = riconcilia(g, {"rapidocr": {1: r}, "lightonocr": {1: r}, "marker": {1: r}}, modo="correggi")
        self.assertIn("⚠1", e.md)
        self.assertEqual(e.voci[0].tipo, "non confermato")

    def test_r4_nessun_segno_se_altrove(self):
        g = "Testo comune a tutti. Frase spostata dal modello in un altro punto della pagina. Fine comune."
        r = "Testo comune a tutti. Fine comune. Frase spostata dal modello in un altro punto della pagina."
        e = riconcilia(g, {"rapidocr": {1: r}, "lightonocr": {1: r}, "marker": {1: r}}, modo="correggi")
        self.assertNotIn("⚠", e.md)

    def test_accordo_per_pagina(self):
        g = "a1 a2 a3 a4 a5 a6 a7 a8"
        e = riconcilia(g, {n: {3: "a1 a2 a3 a4 b5 b6 b7 b8"} for n in ("rapidocr", "lightonocr")}, modo="segnala")
        self.assertLess(e.accordo[3], 0.85)

    def test_numeri_mai_cambiati(self):
        casi = [(GUIDA, due(CON)), ("Frequenza 58 battiti al minuto", tre("x", "Frequenza 68 battiti al minuto")),
                ("p 0,05 e 1–3", tre("x", "p 0.06 e 1-4")), ("La attivita fisica 12", tre("x", "La attività fisica 12"))]
        for g, letture in casi:
            self.assertEqual(cifre(riconcilia(g, letture, modo="correggi").md), cifre(g), g)

    def test_regole_spente_dalle_soglie(self):
        e = riconcilia(GUIDA, due(CON), modo="correggi", soglie={"r1": False})
        self.assertEqual((e.md, e.aggiunte, e.voci), (GUIDA, [], []))
        g = "La attivita fisica regolare"
        self.assertEqual(riconcilia(g, tre(g, "La attività fisica regolare"), modo="correggi",
                                    soglie={"r2": False}).md, g)
        g = "Frequenza 58 battiti al minuto durante la prova"
        self.assertEqual(riconcilia(g, tre(g, g.replace("58", "68")), modo="segnala", soglie={"r3": False}).voci, [])
        g = "Testo comune a tutti. Frase inventata dal modello senza alcun riscontro reale qui. Fine comune."
        r = "Testo comune a tutti. Fine comune."
        letture = {"rapidocr": {1: r}, "lightonocr": {1: r}, "marker": {1: r}}
        self.assertEqual([v.tipo for v in riconcilia(g, letture, modo="segnala").voci], ["non confermato"])
        self.assertEqual(riconcilia(g, letture, modo="segnala", soglie={"r4": False}).voci, [])

    def test_numerazione_da_primo(self):
        e = riconcilia(GUIDA, due(CON), modo="segnala", primo=4)
        self.assertEqual([v.n for v in e.voci], [4])
        self.assertIn("⚠4", e.md)
        self.assertNotIn("⚠1", e.md)


if __name__ == "__main__":
    unittest.main()
