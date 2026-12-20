import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "scripts"))
import lettori  # noqa: E402
import massima  # noqa: E402
from riconcilia import Agg, Corr, Esito, Voce  # noqa: E402
from scheda import scheda  # noqa: E402

FIX = os.path.join(QUI, "fixture")
P1 = "Il paziente pratica nuoto da dieci anni."
P2 = "Nessun sintomo durante lo sforzo massimale."
PASSO = "Riferisce palpitazioni sporadiche dopo il caffè del mattino."
GUIDA, CON = P1 + "\n\n" + P2, P1 + " " + PASSO + "\n\n" + P2


def setUpModule():
    if not os.path.exists(os.path.join(FIX, "pagina.png")):
        subprocess.run([os.path.join(QUI, "..", ".venv", "bin", "python"), os.path.join(QUI, "genera_fixture.py")],
                       check=True)


def finte(cartella, senza=()):
    """Recorded readings: the guide lacks PASSO, rapidocr and lightonocr have it."""
    os.makedirs(cartella, exist_ok=True)
    dati = {"mineru": {"md": GUIDA}, "rapidocr": {"pagine": {"1": CON}}, "lightonocr": {"pagine": {"1": CON}},
            "marker": {"pagine": {"1": GUIDA}}}
    for nome, d in dati.items():
        if nome not in senza:
            with open(os.path.join(cartella, nome + ".json"), "w", encoding="utf-8") as f:
                json.dump(d, f)
    return cartella


class TestScheda(unittest.TestCase):
    def test_scheda_conteggi_e_tabella(self):
        e = Esito("x", [Voce(1, "numero", 2, "frequenza 58 battiti", "58", {"rapidocr": "68", "marker": "68"})],
                  [Corr(3, "attivita", "attività", ("lightonocr", "rapidocr"))],
                  [Agg(2, "Riferisce palpitazioni", ("lightonocr", "rapidocr"), False)],
                  [Agg(4, "passo di una sola lettura", ("marker",), False)], {1: 0.95, 2: 0.6})
        s = scheda({"motori": {"mineru": "MinerU 4.4.6"}, "mancanti": [], "secondi": 125, "modo": "correggi",
                    "pagine": [1, 2], "guida": "mineru"}, e, [])
        self.assertTrue(s.startswith("## Scheda di controllo"))
        self.assertIn("| 1 | 2 | numero | 58 |", s)
        self.assertRegex(s, r"accordo basso[^\n]*: 2\b")
        self.assertNotRegex(s, r",\s+e\s")
        self.assertTrue(s.endswith("\n---\n"))

    def test_scheda_una_pagina_e_passo_assente(self):
        e = Esito("x", [Voce(1, "mancante", 1, "nuoto da dieci anni.", "", {"rapidocr": "Riferisce palpitazioni"})],
                  [], [], [], {1: 0.9})
        s = scheda({"motori": {"mineru": "MinerU 4.4.6"}, "mancanti": [], "secondi": 3, "modo": "segnala",
                    "pagine": [1], "guida": "mineru"}, e, [])
        self.assertIn("Lettura massima di 1 pagina in", s)
        self.assertIn("| 1 | 1 | mancante | assente · intorno: nuoto da dieci anni. |", s)

    def test_scheda_marker_non_installato(self):
        e = Esito("x", [], [], [], [], {1: 0.95})
        s = scheda({"motori": {"mineru": "MinerU 4.4.6", "rapidocr": "R", "lightonocr": "L"}, "mancanti": [],
                    "esclusi": ["marker"], "secondi": 3, "modo": "correggi", "pagine": [1], "guida": "mineru"}, e, [])
        self.assertIn("letture di controllo RapidOCR, LightOnOCR-2 (Marker non installato).", s)
        self.assertNotIn("Letture non riuscite", s)


class TestMassima(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(os.environ.pop, "OCR_MASSIMA_LETTURE_FINTE", None)

    def _leggi(self, senza=()):
        d = tempfile.mkdtemp(dir=self.tmp)   # each call its own folder: the reading cache belongs to one run
        os.environ["OCR_MASSIMA_LETTURE_FINTE"] = finte(os.path.join(d, "finte"), senza)
        return massima.leggi(os.path.join(FIX, "scansione.pdf"), os.path.join(d, "out.md"), d, modo="correggi")

    def test_massima_con_letture_finte(self):
        md, info = self._leggi()
        self.assertIn("## Scheda di controllo", md)
        self.assertIn("> **Passo mancante aggiunto**", md)
        self.assertEqual((info["mancanti"], info["guida"], info["aggiunte"]), ([], "mineru", 1))

    def test_massima_lettore_mancante(self):
        md, info = self._leggi(senza=("marker",))
        self.assertEqual(info["mancanti"], ["marker"])
        self.assertIn("Marker", md.split("---")[0])

    def test_massima_senza_marker_per_scelta(self):
        # installed with SENZA_MARKER=1 (Marker's model licence): three readings, none missing, the sheet says so
        flag = os.path.join(self.tmp, ".senza-marker")
        open(flag, "w").close()
        vecchio, lettori.SENZA_MARKER = lettori.SENZA_MARKER, flag
        self.addCleanup(setattr, lettori, "SENZA_MARKER", vecchio)
        md, info = self._leggi()   # Marker's recorded reading is there but is not read
        self.assertEqual((info["mancanti"], info["esclusi"]), ([], ["marker"]))
        testa = md.split("\n---\n")[0]
        self.assertIn("confrontato con RapidOCR, LightOnOCR-2;", testa)
        self.assertIn("(Marker non installato)", testa)

    def test_ripiego_testo_guida(self):
        md, info = self._leggi(senza=("mineru",))
        self.assertEqual(info["guida"], "lightonocr")
        self.assertIn("testo guida LightOnOCR-2 al posto di MinerU;", md)
        md, info = self._leggi(senza=("mineru", "lightonocr"))
        self.assertEqual(info["guida"], "rapidocr")
        self.assertIn("testo guida RapidOCR al posto di MinerU e LightOnOCR-2;", md)

    def test_primo_segno_e_senza_testo_figure(self):
        d = tempfile.mkdtemp(dir=self.tmp)
        cart = finte(os.path.join(d, "finte"))
        fig = ("![Figure 1](out_figure/figure_01.png)\n\n> *Text inside figure 1 (automatic OCR, one line per box; "
               "check it on the figure):*\n> FREQUENZA CARDIACA\n> SOGLIA")
        with open(os.path.join(cart, "mineru.json"), "w", encoding="utf-8") as f:
            json.dump({"md": GUIDA + "\n\n" + fig}, f)
        os.environ["OCR_MASSIMA_LETTURE_FINTE"] = cart
        md, info = massima.leggi(os.path.join(FIX, "scansione.pdf"), os.path.join(d, "out.md"), d, modo="segnala",
                                 primo=7, testo_figure=False)
        self.assertIn("⚠7", md)
        self.assertNotIn("⚠1", md)
        self.assertIn("![Figure 1](out_figure/figure_01.png)", md)
        self.assertNotIn("Text inside figure", md)
        self.assertNotIn("SOGLIA", md)


if __name__ == "__main__":
    unittest.main()
