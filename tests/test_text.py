import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from text import norm_number, tokens  # noqa: E402


class TestText(unittest.TestCase):
    def test_html_removed_positions_kept(self):
        md = "<td>Età</td>"
        t = tokens(md)
        self.assertEqual([x.norm for x in t], ["età"])
        self.assertEqual(md[t[0].start:t[0].end], "Età")

    def test_latex_superscript_and_reference(self):
        self.assertEqual([(x.norm, x.kind) for x in tokens("al$^{48}$")], [("al", "word"), ("48", "reference")])

    def test_latex_subscript(self):
        self.assertEqual([x.norm for x in tokens("$VO_{2}$ max")], ["vo2", "max"])

    def test_hyphenation_rejoined(self):
        self.assertEqual([x.norm for x in tokens("rec-\nreational")], ["recreational"])

    def test_symbols_separated(self):
        self.assertEqual([x.kind for x in tokens("≥130 ms")], ["symbol", "number", "word"])

    def test_base_without_accents(self):
        self.assertEqual(tokens("Attività")[0].base, "attivita")

    def test_norm_number(self):
        self.assertEqual(norm_number("0,05"), "0.05")
        self.assertEqual(norm_number("1–3"), "1-3")

    def test_base64_images_ignored(self):
        self.assertEqual(tokens("![](data:image/png;base64,AAAA)"), [])

    def test_page_kept(self):
        self.assertEqual([x.page for x in tokens("uno due", page=3)], [3, 3])

    def test_decimal_is_one_number(self):
        self.assertEqual([(x.norm, x.kind) for x in tokens("p 0,05")], [("p", "word"), ("0.05", "number")])

    def test_markdown_markers_ignored(self):
        md = "# Titolo\n> citazione\n- voce\n1. primo\n| a | b |\n|---|---|"
        self.assertEqual([x.norm for x in tokens(md)], ["titolo", "citazione", "voce", "primo", "a", "b"])

    def test_number_attached_to_word(self):
        self.assertEqual([x.norm for x in tokens("3–6months 130ms")], ["3-6", "months", "130", "ms"])

    def test_latex_command_without_dollars(self):
        self.assertEqual([(x.norm, x.kind) for x in tokens("\\geq2 PVB")],
                         [("≥", "symbol"), ("2", "number"), ("pvb", "word")])

    def test_image_placeholder_with_word_image(self):
        """LightOnOCR through Docling writes '<!-- image -->' and then 'image' alone on its line for each picture."""
        md = "Caption ends here.\n\n<!-- image -->\n\nimage\n\nThe image shows the ECG."
        self.assertEqual([t.text for t in tokens(md)], ["Caption", "ends", "here", "The", "image", "shows", "the", "ECG"])

    def test_html_entities(self):
        self.assertEqual([(x.norm, x.kind) for x in tokens("&gt;5")], [(">", "symbol"), ("5", "number")])


if __name__ == "__main__":
    unittest.main()
