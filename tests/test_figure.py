import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from figure import update_figures, blocks, disagreeing_numbers, choose  # noqa: E402

IMG1, IMG2 = "doc_figure/figure_01.webp", "doc_figure/figure_02.webp"
RAPID = "SOGLIA 120 mmHg pressione arteriosa sistolica massima durante lo sforzo"
MD = (f"Testo prima.\n\n![Figure 1]({IMG1})\n\n> *Text inside figure 1 (automatic OCR, one line per box; check it "
      f"on the figure):*\n> {RAPID}\n> seconda riga\n\nTesto in mezzo.\n\n![Figure 2]({IMG2})\n\nTesto dopo.")


class TestFigure(unittest.TestCase):
    def test_blocks_from_mineru_post(self):
        b = blocks(MD)
        self.assertEqual([(x.n, x.img) for x in b], [(1, IMG1), (2, IMG2)])
        self.assertEqual(b[0].text, RAPID + "\nseconda riga")
        self.assertEqual(b[1].text, "")

    def test_choose_most_agreeing(self):
        t = "Ecocardiogramma normale con frazione di eiezione sessanta per cento conservata a riposo"
        name, text = choose({"rapidocr": t, "lightonocr": t.replace("riposo", "rlposo"),
                              "marker": "ال لمسالر N N N m m n M A N"})
        self.assertEqual(name, "lightonocr")

    def test_disagreeing_numbers(self):
        tail = " mmHg di pressione arteriosa sistolica durante lo sforzo massimale"
        self.assertEqual(disagreeing_numbers({"a": "soglia 120 e 80" + tail, "b": "soglia 126 e 80" + tail}),
                         ["120", "126"])

    def test_update_replaces_block_and_lists_numbers(self):
        readings = {IMG1: {"lightonocr": RAPID.replace("120", "126").capitalize(), "marker": RAPID.capitalize()}}
        md, marks = update_figures(MD, readings)
        self.assertIn("> *Text inside figure 1 (reading by ", md)
        self.assertIn("> *Numbers read differently by the engines: 120, 126.*", md)
        self.assertNotIn("automatic OCR", md)   # RapidOCR's own block was replaced
        self.assertEqual(marks[0].numbers, ["120", "126"])

    def test_discards_repeated_text_or_images(self):
        self.assertEqual(choose({"lightonocr": "$\\mathbb{D}$\n\n" * 30,
                                 "marker": "| ![image](image_1.png) | ![image](image_2.png) |" * 5}), (None, ""))

    def test_new_block_only_with_two_readings(self):
        t = "Diagramma di flusso per la valutazione degli atleti con extrasistoli ventricolari frequenti"
        md = update_figures(MD, {IMG2: {"lightonocr": t}})[0]
        self.assertNotIn("figure 2", md)
        self.assertEqual(md.split(f"![Figure 2]({IMG2})")[1], "\n\nTesto dopo.")

    def test_single_readable_reading_does_not_replace(self):
        """R_EHJS on the bench: on an ECG trace only LightOnOCR's text looked readable, and it described a photograph
        of a rock that is not there; one reading alone never replaces MinerU's block."""
        md = MD.replace(RAPID + "\n> seconda riga", "8e0\n> m11 h jrrrt\n> 508=")
        invented = ("Note: The image on the right side of the document is a black-and-white photograph of a rock "
                     "with a small red mark near the top right corner")
        out, marks = update_figures(md, {IMG1: {"lightonocr": invented, "marker": "ال لمسالر N N N m m n M A N"}})
        self.assertEqual((out, marks), (md, []))

    def test_two_disagreeing_readings_do_not_replace(self):
        """Two readable readings that share almost nothing confirm nothing: MinerU's block stays."""
        invented = ("Note: The image on the right side of the document is a black-and-white photograph of a rock "
                     "with a small red mark near the top right corner")
        other = "Diagramma di flusso per la valutazione degli atleti con extrasistoli ventricolari frequenti"
        out, marks = update_figures(MD, {IMG1: {"lightonocr": invented, "marker": other}})
        self.assertEqual(marks, [])
        self.assertNotIn("photograph", out)

    def test_update_creates_block_if_missing(self):
        t = "Diagramma di flusso per la valutazione degli atleti con extrasistoli ventricolari frequenti"
        md, marks = update_figures(MD, {IMG2: {"lightonocr": t, "marker": t}})
        self.assertLess(md.index(f"![Figure 2]({IMG2})"), md.index("> *Text inside figure 2"))
        self.assertLess(md.index("> *Text inside figure 2"), md.index("Testo dopo."))


if __name__ == "__main__":
    unittest.main()
