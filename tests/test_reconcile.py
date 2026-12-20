import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from reconcile import reconcile  # noqa: E402

P1 = "Il paziente pratica nuoto da dieci anni."
P2 = "Nessun sintomo durante lo sforzo massimale."
PASSAGE = "Riferisce palpitazioni sporadiche dopo il caffè del mattino."
GUIDE_TEXT = P1 + "\n\n" + P2
WITH_PASSAGE = P1 + " " + PASSAGE + "\n\n" + P2


def two(text, page=2, third=None):
    """Two readings that agree on text; the third (marker) reads third (the guide's text by default)."""
    return {"rapidocr": {page: text}, "lightonocr": {page: text}, "marker": {page: third or GUIDE_TEXT}}


def digits(md):
    md = re.sub(r"⚠\d+", "", md)
    md = "\n".join(l for l in md.split("\n") if not l.startswith("> **"))
    return re.findall(r"\d+", md)


class TestR1(unittest.TestCase):
    def test_r1_inserts_passage_seen_by_two(self):
        e = reconcile(GUIDE_TEXT, two(WITH_PASSAGE), mode="fix")
        self.assertIn("> **Missing passage added** (read by lightonocr, rapidocr, p. 2): Riferisce palpitazioni", e.md)
        self.assertLess(e.md.index("Missing passage"), e.md.index("Nessun sintomo"))
        self.assertEqual(len(e.additions), 1)

    def test_r1_single_reading_only_in_sheet(self):
        readings = {"rapidocr": {2: WITH_PASSAGE}, "lightonocr": {2: GUIDE_TEXT}, "marker": {2: GUIDE_TEXT}}
        e = reconcile(GUIDE_TEXT, readings, mode="fix")
        self.assertEqual((e.md, e.additions, len(e.seen_once)), (GUIDE_TEXT, [], 1))

    def test_r1_no_duplicate_if_elsewhere(self):
        guide = P1 + "\n\n" + P2 + "\n\n" + PASSAGE
        e = reconcile(guide, two(WITH_PASSAGE, third=WITH_PASSAGE), mode="fix")
        self.assertEqual((e.additions, [v.kind for v in e.marks]), ([], []))

    def test_r1_table_row_after_the_table(self):
        guide = "<table><tr><td>Domanda uno sul dolore toracico</td><td>NO</td></tr></table>\n\nTesto dopo."
        reading = ("| Domanda uno sul dolore toracico | NO |\n"
                   "| Hai un familiare morto improvvisamente prima dei cinquanta anni | NO |\n\nTesto dopo.")
        e = reconcile(guide, two(reading, third=guide), mode="fix")
        self.assertIn("> **Row missing from the table above** (read by lightonocr, rapidocr, p. 2)", e.md)
        self.assertGreater(e.md.index("Row missing"), e.md.index("</table>"))
        self.assertTrue(e.additions[0].in_table)

    def test_r1_missing_page_inserted_whole(self):
        p2 = ("Seconda pagina del referto con la descrizione completa del test da sforzo massimale eseguito su "
              "cicloergometro con incrementi di venticinque watt ogni due minuti fino all'esaurimento.")
        readings = {n: {1: GUIDE_TEXT, 2: p2} for n in ("rapidocr", "lightonocr", "marker")}
        e = reconcile(GUIDE_TEXT, readings, mode="fix")
        self.assertEqual([a.page for a in e.additions], [2])
        self.assertIn("> **Page 2 not read by the guide text: text from lightonocr**", e.md)

    def test_r1_running_heads_ignored(self):
        head = "Protocolli cardiologici per il giudizio di idoneità COCIS 2023 pagina"
        readings = {n: {1: head + " 3\n\n" + P1, 2: head + " 4\n\n" + P2} for n in ("rapidocr", "lightonocr")}
        e = reconcile(GUIDE_TEXT, readings, mode="fix")
        self.assertEqual((e.additions, e.seen_once), ([], []))

    def test_r1_text_from_most_agreeing_reading(self):
        noise = "Risposte | | |\n|---|---|\n"
        readings = {"rapidocr": {2: WITH_PASSAGE}, "marker": {2: WITH_PASSAGE}, "lightonocr": {2: P1 + "\n\n" + noise + PASSAGE + "\n\n" + P2}}
        e = reconcile(GUIDE_TEXT, readings, mode="fix")
        self.assertNotIn("---", e.md)
        self.assertIn("Riferisce palpitazioni", e.md)

    def test_r1_only_the_missing_part(self):
        cap = "Figura 6 Algoritmo proposto per la valutazione degli atleti con extrasistoli ventricolari."
        remark = "Il monitoraggio Holter dovrebbe avere preferibilmente dodici derivazioni con una seduta di allenamento."
        g = cap + "\n\n" + P2 + "\n\n" + P1
        e = reconcile(g, two(P2 + "\n\n" + P1 + "\n\n" + cap + " " + remark, third=g), mode="fix")
        self.assertIn("p. 2): Il monitoraggio Holter", e.md)

    def test_r1_repeated_headers_not_inserted(self):
        h = "Pattern comuni negli atleti allenati"
        g = h + "\n\n" + P1 + "\n\n" + P2
        r = " | ".join([h] * 4) + "\n\n" + P1 + "\n\n" + P2
        e = reconcile(g, two(r, third=g), mode="fix")
        self.assertEqual(e.additions, [])

    def test_r1_flag_mode_only_marks(self):
        e = reconcile(GUIDE_TEXT, two(WITH_PASSAGE), mode="flag")
        self.assertNotIn("Missing passage", e.md)
        self.assertIn("⚠1", e.md)
        self.assertEqual(e.marks[0].kind, "missing")


def three(guide, reading):
    """rapidocr and lightonocr read `reading`, marker reads the guide."""
    return {"rapidocr": {1: reading}, "lightonocr": {1: reading}, "marker": {1: guide}}


class TestR1Cells(unittest.TestCase):
    def test_r1_representative_without_repeated_cell(self):
        """Docling writes a merged table cell on every column: that copy must not be the one inserted."""
        head = "| Domande | Risposte |\n|---|---|\n| Prima domanda della scheda sulla salute del cuore | NO |\n"
        d_a = "Hai mai avuto dolore al petto o palpitazioni car- diache durante uno sforzo fisico intenso o una gara?"
        d_b = "Hai mai avuto dolore al petto o palpitazioni cardiache durante uno sforzo fisico intenso o una gara?"
        readings = {"rapidocr": {1: head + f"| {d_a} | {d_a} |"}, "marker": {1: head + f"| {d_a} | NO Si |"},
                   "lightonocr": {1: head + f"| {d_b} | NO |"}}
        e = reconcile(head, readings, mode="fix")
        self.assertEqual(len(e.additions), 1)
        self.assertEqual(e.additions[0].text.count("dolore al petto"), 1, e.additions[0].text)

    def test_r1_does_not_cut_mid_sentence(self):
        """COCIS p. 27: the skipped question begins like the next one; its first words must not be cut off because
        the guide has them in the next question."""
        head = "| Domande | Risposte |\n|---|---|\n"
        q2 = "| Hai un qualsiasi membro della famiglia o parente con qualche problema cardiaco invalidante? | NO |\n"
        q1 = ("| Hai un qualsiasi membro della famiglia o parente morto per problemi cardiaci prima dei 50 anni "
              "di età? | NO |\n")
        e = reconcile(head + q2, {n: {1: head + q1 + q2} for n in ("rapidocr", "lightonocr", "marker")},
                       mode="fix")
        self.assertEqual(len(e.additions), 1)
        self.assertTrue(e.additions[0].text.startswith("Hai un qualsiasi membro della famiglia o parente morto"),
                        e.additions[0].text)

    def test_r1_start_taken_from_another_line(self):
        """COCIS p. 27 on the bench: the next row is garbled in the readings, so the alignment pairs the skipped
        question's first words with the next question of the guide; the passage must still begin at its cell."""
        head = "| Domande | Risposte |\n|---|---|\n"
        g = head + "| Hai un qualsiasi membro della famiglia o parente con qualche problema cardiaco invalidante? | NO |\n"
        q1 = ("| Hai un qualsiasi membro della famiglia o parente morto per problemi cardiaci prima dei 50 anni "
              "di età? | NO |\n")
        q2 = ("| Hai un qualsiasi inspiegabili svenimenti crisi convulsive membro della fami- glia o parente con "
              "qualche problema invalidante | NO |\n")
        e = reconcile(g, {n: {1: head + q1 + q2} for n in ("rapidocr", "lightonocr", "marker")}, mode="fix")
        self.assertTrue(e.additions, e.md)
        self.assertTrue(e.additions[0].text.startswith("Hai un qualsiasi membro della famiglia o parente morto"),
                        e.additions[0].text)

    def test_r1_no_passage_from_one_extra_symbol(self):
        """JAHA on the bench: the readings write β where MinerU's LaTeX has \\beta; a one-symbol insertion must not
        grow into the whole sentence and be inserted again."""
        g = ("The univariate regression analysis demonstrated that $V_{O2peak index}$ was significantly correlated "
             "with being active ( $\\beta=0.47, P<0.001$ ), weekly metabolic equivalent of task scores of training.")
        r = ("The univariate regression analysis demonstrated that Vo2peakindex was significantly correlated with "
             "being active (β=0.47, P<0.001), weekly metabolic equivalent of task scores of training.")
        e = reconcile(g, {n: {1: r} for n in ("rapidocr", "lightonocr", "marker")}, mode="fix")
        self.assertEqual(e.additions, [], e.md)

    def test_r1_caption_moved_with_running_head(self):
        """R_EHJS on the bench: LightOnOCR writes '<!-- image -->' then a lone 'image' after each picture; with the
        running head above it, a caption the guide has elsewhere was inserted again."""
        head = "Diagnostic and prognostic ECG features in HCM"
        caption = ("Figure 5 Elite male athlete, 28 years old, with sarcomeric HCM (MYBPC3 and TTN2). ECG: isolated "
                  "T-wave inversion in aVL (arrow). Echo: septal and lateral maximal wall thickness 17 mm.")
        c1 = "Body text of page one about athletes and hypertrophic cardiomyopathy screening protocols in clinics."
        c2 = "More body text on page two describing electrocardiogram findings in detail for the whole cohort."
        g = c1 + "\n\n" + c2 + "\n\n![Figure 1](x_figure/figure_01.png)\n\n" + caption
        p1 = f"{head}\n\nC176\n\n{c1}"
        p2 = f"{head}\n\nC177\n\n<!-- image -->\n\nimage\n\n{caption}\n\n<!-- image -->\n\nimage\n\n{c2}"
        e = reconcile(g, {n: {1: p1, 2: p2} for n in ("rapidocr", "lightonocr", "marker")}, mode="fix")
        self.assertEqual(e.additions, [], e.md)

    def test_passage_extended_to_sentence_boundaries(self):
        """A passage that starts inside a sentence starts with it; one that spills into the next cell stops before."""
        from reconcile import _to_boundaries
        from text import tokens
        a = ("| Hai un qualsiasi membro della famiglia o parente morto per problemi cardiaci prima dei 50 anni? | NO "
             "| Hai un qualsiasi inspiegabili svenimenti")
        S = tokens(a, page=1)
        texts = [t.text for t in S]
        end_idx, second_hai_idx = texts.index("inspiegabili"), len(texts) - 1 - texts[::-1].index("Hai")
        self.assertEqual(_to_boundaries(S, {1: a}, texts.index("morto"), end_idx, 6), (0, second_hai_idx))
        b = "Il paziente riferisce palpitazioni. Durante lo sforzo massimale non compaiono sintomi."
        S = tokens(b, page=1)
        i = [t.text for t in S].index("Durante")
        self.assertEqual(_to_boundaries(S, {1: b}, i, len(S), 6), (i, len(S)))

    def test_representative_avoids_repeated_copy(self):
        """COCIS p. 27 on the bench: RapidOCR's copy held the question twice, yet its trigram set was the most
        like the others."""
        from reconcile import _representative
        tail = "parente morto per problemi car diaci o che ha avuto una morte improvvisa inaspettata prima dei 50 anni"
        lighton = ("risposte hai un qualsiasi membro della famiglia o " + tail.replace("car diaci", "cardiaci")
                + " no si").split()
        rapid = ("o " + tail + " hai un qualsiasi membro della famiglia o " + tail
                  + " no si hai un qualsiasi membro della fami glia").split()
        marker_keys = (tail.split(" ", 1)[1] + " no si hai un qualsiasi").split()
        g = [{"name": "lightonocr", "keys": lighton}, {"name": "rapidocr", "keys": rapid},
             {"name": "marker", "keys": marker_keys}]
        self.assertNotEqual(_representative(g)["name"], "rapidocr")


class TestR2(unittest.TestCase):
    def test_r2_adds_accent_with_two(self):
        e = reconcile("La attivita fisica regolare", three("La attivita fisica regolare", "La attività fisica regolare"),
                       mode="fix")
        self.assertEqual((e.md, len(e.corrections)), ("La attività fisica regolare", 1))

    def test_r2_never_remove_accent(self):
        g = "Risposta SÌ alla domanda"
        self.assertEqual(reconcile(g, three(g, "Risposta SI alla domanda"), mode="fix").md, g)

    def test_r2_homographs_untouched(self):
        g = "Il cuore e sano"
        self.assertEqual(reconcile(g, three(g, "Il cuore è sano"), mode="fix").md, g)

    def test_r2_letter_only_if_form_elsewhere(self):
        g = "Il pazlente riferisce dolore. Il paziente sta bene."
        e = reconcile(g, three(g, g.replace("pazlente", "paziente")), mode="fix")
        self.assertEqual(e.md, "Il paziente riferisce dolore. Il paziente sta bene.")
        g2 = "Il pazlente riferisce dolore."
        self.assertEqual(reconcile(g2, three(g2, "Il paziente riferisce dolore."), mode="fix").md, g2)

    def test_r2_flag_mode_only_proposal(self):
        g = "La attivita fisica regolare"
        e = reconcile(g, three(g, "La attività fisica regolare"), mode="flag")
        self.assertEqual((e.md, len(e.corrections)), (g, 1))


class TestR3R4(unittest.TestCase):
    def test_r3_unconfirmed_number_marked(self):
        g = "Frequenza 58 battiti al minuto"
        e = reconcile(g, three("Frequenza 68 battiti al minuto", "Frequenza 68 battiti al minuto"), mode="fix")
        self.assertIn("58⚠1", e.md)
        self.assertEqual(e.marks[0].kind, "number")

    def test_r3_form_variants_without_mark(self):
        g = "p 0,05 e intervallo 1–3 con soglia ≥ 130 ms"
        e = reconcile(g, three(g, "p 0.05 e intervallo 1-3 con soglia ≥130 ms"), mode="fix")
        self.assertNotIn("⚠", e.md)

    def test_r3_reference_marks_ignored(self):
        g = "come descritto da Rossi$^{12}$ nel lavoro"
        e = reconcile(g, three("come descritto da Rossi nel lavoro", "come descritto da Rossi nel lavoro"), mode="fix")
        self.assertNotIn("⚠", e.md)

    def test_r3_formula_one_mark(self):
        g = "soglia $\\geq2$ battiti"
        e = reconcile(g, three("soglia 22 battiti", "soglia 22 battiti"), mode="fix")
        self.assertEqual(e.md.count("⚠"), 1)

    def test_r3_numbers_of_moved_paragraph(self):
        x = "Ulteriori esami sono indicati quando si registrano ≥2 extrasistoli nel tracciato a riposo."
        y = ("Il paziente pratica nuoto da dieci anni senza alcun sintomo riferito durante lo sforzo e senza "
             "nessuna limitazione funzionale.")
        e = reconcile(x + "\n\n" + y, three(y + "\n\n" + x, y + "\n\n" + x), mode="fix")
        self.assertNotIn("⚠", e.md)

    def test_r4_unconfirmed_passage_marked(self):
        g = "Testo comune a tutti. Frase inventata dal modello senza alcun riscontro reale qui. Fine comune."
        r = "Testo comune a tutti. Fine comune."
        e = reconcile(g, {"rapidocr": {1: r}, "lightonocr": {1: r}, "marker": {1: r}}, mode="fix")
        self.assertIn("⚠1", e.md)
        self.assertEqual(e.marks[0].kind, "unconfirmed")

    def test_r4_no_mark_if_elsewhere(self):
        g = "Testo comune a tutti. Frase spostata dal modello in un altro punto della pagina. Fine comune."
        r = "Testo comune a tutti. Fine comune. Frase spostata dal modello in un altro punto della pagina."
        e = reconcile(g, {"rapidocr": {1: r}, "lightonocr": {1: r}, "marker": {1: r}}, mode="fix")
        self.assertNotIn("⚠", e.md)

    def test_agreement_per_page(self):
        g = "a1 a2 a3 a4 a5 a6 a7 a8"
        e = reconcile(g, {n: {3: "a1 a2 a3 a4 b5 b6 b7 b8"} for n in ("rapidocr", "lightonocr")}, mode="flag")
        self.assertLess(e.agreement[3], 0.85)

    def test_numbers_never_changed(self):
        cases = [(GUIDE_TEXT, two(WITH_PASSAGE)), ("Frequenza 58 battiti al minuto", three("x", "Frequenza 68 battiti al minuto")),
                ("p 0,05 e 1–3", three("x", "p 0.06 e 1-4")), ("La attivita fisica 12", three("x", "La attività fisica 12"))]
        for g, readings in cases:
            self.assertEqual(digits(reconcile(g, readings, mode="fix").md), digits(g), g)

    def test_rules_switched_off_by_thresholds(self):
        e = reconcile(GUIDE_TEXT, two(WITH_PASSAGE), mode="fix", thresholds={"r1": False})
        self.assertEqual((e.md, e.additions, e.marks), (GUIDE_TEXT, [], []))
        g = "La attivita fisica regolare"
        self.assertEqual(reconcile(g, three(g, "La attività fisica regolare"), mode="fix",
                                    thresholds={"r2": False}).md, g)
        g = "Frequenza 58 battiti al minuto durante la prova"
        self.assertEqual(reconcile(g, three(g, g.replace("58", "68")), mode="flag", thresholds={"r3": False}).marks, [])
        g = "Testo comune a tutti. Frase inventata dal modello senza alcun riscontro reale qui. Fine comune."
        r = "Testo comune a tutti. Fine comune."
        readings = {"rapidocr": {1: r}, "lightonocr": {1: r}, "marker": {1: r}}
        self.assertEqual([v.kind for v in reconcile(g, readings, mode="flag").marks], ["unconfirmed"])
        self.assertEqual(reconcile(g, readings, mode="flag", thresholds={"r4": False}).marks, [])

    def test_numbering_from_first(self):
        e = reconcile(GUIDE_TEXT, two(WITH_PASSAGE), mode="flag", first_mark=4)
        self.assertEqual([v.n for v in e.marks], [4])
        self.assertIn("⚠4", e.md)
        self.assertNotIn("⚠1", e.md)


if __name__ == "__main__":
    unittest.main()
