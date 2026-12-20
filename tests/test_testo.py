import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from testo import norm_numero, tokens  # noqa: E402


class TestTesto(unittest.TestCase):
    def test_html_tolto_posizioni_giuste(self):
        md = "<td>Età</td>"
        t = tokens(md)
        self.assertEqual([x.norm for x in t], ["età"])
        self.assertEqual(md[t[0].start:t[0].end], "Età")

    def test_apice_latex_e_richiamo(self):
        self.assertEqual([(x.norm, x.kind) for x in tokens("al$^{48}$")], [("al", "parola"), ("48", "richiamo")])

    def test_pedice_latex(self):
        self.assertEqual([x.norm for x in tokens("$VO_{2}$ max")], ["vo2", "max"])

    def test_sillabazione_ricomposta(self):
        self.assertEqual([x.norm for x in tokens("rec-\nreational")], ["recreational"])

    def test_simboli_separati(self):
        self.assertEqual([x.kind for x in tokens("≥130 ms")], ["simbolo", "numero", "parola"])

    def test_base_senza_accenti(self):
        self.assertEqual(tokens("Attività")[0].base, "attivita")

    def test_norm_numero(self):
        self.assertEqual(norm_numero("0,05"), "0.05")
        self.assertEqual(norm_numero("1–3"), "1-3")

    def test_immagini_base64_ignorate(self):
        self.assertEqual(tokens("![](data:image/png;base64,AAAA)"), [])

    def test_pagina_conservata(self):
        self.assertEqual([x.page for x in tokens("uno due", page=3)], [3, 3])

    def test_decimale_un_solo_numero(self):
        self.assertEqual([(x.norm, x.kind) for x in tokens("p 0,05")], [("p", "parola"), ("0.05", "numero")])

    def test_marcatori_markdown_ignorati(self):
        md = "# Titolo\n> citazione\n- voce\n1. primo\n| a | b |\n|---|---|"
        self.assertEqual([x.norm for x in tokens(md)], ["titolo", "citazione", "voce", "primo", "a", "b"])

    def test_numero_attaccato_a_parola(self):
        self.assertEqual([x.norm for x in tokens("3–6months 130ms")], ["3-6", "months", "130", "ms"])

    def test_comando_latex_senza_dollari(self):
        self.assertEqual([(x.norm, x.kind) for x in tokens("\\geq2 PVB")],
                         [("≥", "simbolo"), ("2", "numero"), ("pvb", "parola")])

    def test_segnaposto_immagine_con_parola_image(self):
        """LightOnOCR through Docling writes '<!-- image -->' and then 'image' alone on its line for each picture."""
        md = "Caption ends here.\n\n<!-- image -->\n\nimage\n\nThe image shows the ECG."
        self.assertEqual([t.text for t in tokens(md)], ["Caption", "ends", "here", "The", "image", "shows", "the", "ECG"])

    def test_entita_html(self):
        self.assertEqual([(x.norm, x.kind) for x in tokens("&gt;5")], [(">", "simbolo"), ("5", "numero")])


if __name__ == "__main__":
    unittest.main()
