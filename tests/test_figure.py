import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from figure import aggiorna, blocchi, numeri_discordi, scegli  # noqa: E402

IMG1, IMG2 = "doc_figure/figure_01.webp", "doc_figure/figure_02.webp"
RAPID = "SOGLIA 120 mmHg pressione arteriosa sistolica massima durante lo sforzo"
MD = (f"Testo prima.\n\n![Figure 1]({IMG1})\n\n> *Text inside figure 1 (automatic OCR, one line per box; check it "
      f"on the figure):*\n> {RAPID}\n> seconda riga\n\nTesto in mezzo.\n\n![Figure 2]({IMG2})\n\nTesto dopo.")


class TestFigure(unittest.TestCase):
    def test_blocchi_da_mineru_post(self):
        b = blocchi(MD)
        self.assertEqual([(x.n, x.img) for x in b], [(1, IMG1), (2, IMG2)])
        self.assertEqual(b[0].testo, RAPID + "\nseconda riga")
        self.assertEqual(b[1].testo, "")

    def test_scegli_la_piu_concorde(self):
        t = "Ecocardiogramma normale con frazione di eiezione sessanta per cento conservata a riposo"
        nome, testo = scegli({"rapidocr": t, "lightonocr": t.replace("riposo", "rlposo"),
                              "marker": "ال لمسالر N N N m m n M A N"})
        self.assertEqual(nome, "lightonocr")

    def test_numeri_discordi(self):
        coda = " mmHg di pressione arteriosa sistolica durante lo sforzo massimale"
        self.assertEqual(numeri_discordi({"a": "soglia 120 e 80" + coda, "b": "soglia 126 e 80" + coda}),
                         ["120", "126"])

    def test_aggiorna_sostituisce_blocco_e_elenca_numeri(self):
        letture = {IMG1: {"lightonocr": RAPID.replace("120", "126").capitalize(), "marker": RAPID.capitalize()}}
        md, voci = aggiorna(MD, letture)
        self.assertIn("> *Testo dentro la figura 1 (lettura di ", md)
        self.assertIn("> *Numeri letti in modo diverso dai motori: 120, 126.*", md)
        self.assertNotIn("Text inside figure 1", md)
        self.assertEqual(voci[0].numeri, ["120", "126"])

    def test_scarta_testo_ripetuto_o_immagini(self):
        self.assertEqual(scegli({"lightonocr": "$\\mathbb{D}$\n\n" * 30,
                                 "marker": "| ![image](image_1.png) | ![image](image_2.png) |" * 5}), (None, ""))

    def test_nuovo_blocco_solo_con_due_letture(self):
        t = "Diagramma di flusso per la valutazione degli atleti con extrasistoli ventricolari frequenti"
        md = aggiorna(MD, {IMG2: {"lightonocr": t}})[0]
        self.assertNotIn("figura 2", md)
        self.assertEqual(md.split(f"![Figure 2]({IMG2})")[1], "\n\nTesto dopo.")

    def test_una_sola_lettura_leggibile_non_sostituisce(self):
        """R_EHJS on the bench: on an ECG trace only LightOnOCR's text looked readable, and it described a photograph
        of a rock that is not there; one reading alone never replaces MinerU's block."""
        md = MD.replace(RAPID + "\n> seconda riga", "8e0\n> m11 h jrrrt\n> 508=")
        inventato = ("Note: The image on the right side of the document is a black-and-white photograph of a rock "
                     "with a small red mark near the top right corner")
        out, voci = aggiorna(md, {IMG1: {"lightonocr": inventato, "marker": "ال لمسالر N N N m m n M A N"}})
        self.assertEqual((out, voci), (md, []))

    def test_due_letture_che_non_concordano_non_sostituiscono(self):
        """Two readable readings that share almost nothing confirm nothing: MinerU's block stays."""
        inventato = ("Note: The image on the right side of the document is a black-and-white photograph of a rock "
                     "with a small red mark near the top right corner")
        altro = "Diagramma di flusso per la valutazione degli atleti con extrasistoli ventricolari frequenti"
        out, voci = aggiorna(MD, {IMG1: {"lightonocr": inventato, "marker": altro}})
        self.assertEqual(voci, [])
        self.assertNotIn("photograph", out)

    def test_aggiorna_crea_blocco_se_mancava(self):
        t = "Diagramma di flusso per la valutazione degli atleti con extrasistoli ventricolari frequenti"
        md, voci = aggiorna(MD, {IMG2: {"lightonocr": t, "marker": t}})
        self.assertLess(md.index(f"![Figure 2]({IMG2})"), md.index("> *Testo dentro la figura 2"))
        self.assertLess(md.index("> *Testo dentro la figura 2"), md.index("Testo dopo."))


if __name__ == "__main__":
    unittest.main()
