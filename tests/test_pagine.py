import os
import shutil
import subprocess
import sys
import tempfile
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "scripts"))
from pagine import classifica, estrai, tratti, unisci  # noqa: E402

FIX = os.path.join(QUI, "fixture")
VENV = os.path.join(QUI, "..", ".venv", "bin", "python")


def setUpModule():
    if not os.path.exists(os.path.join(FIX, "pagina.png")):
        subprocess.run([VENV, os.path.join(QUI, "genera_fixture.py")], check=True)


def F(nome):
    return os.path.join(FIX, nome)


class TestPagine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_classifica_digitale(self):
        self.assertEqual([p.tipo for p in classifica(F("digitale.pdf"))], ["testo", "testo"])

    def test_classifica_scansione(self):
        self.assertEqual({p.tipo for p in classifica(F("scansione.pdf"))}, {"scansione"})

    def test_classifica_ocr_esistente(self):
        self.assertEqual(classifica(F("scansione_ocr.pdf"))[0].tipo, "scansione_ocr")

    def test_tratti_misto(self):
        self.assertEqual(tratti(classifica(F("misto.pdf")), "accurata"), [("testo", [1]), ("ocr", [2]), ("testo", [3])])

    def test_ocr_esistente_dipende_dal_livello(self):
        p = classifica(F("scansione_ocr.pdf"))
        self.assertEqual(tratti(p, "veloce")[0][0], "testo")
        self.assertEqual(tratti(p, "massima")[0][0], "ocr")

    def test_estrai_pagine(self):
        out = estrai(F("misto.pdf"), [2], os.path.join(self.tmp, "p2.pdf"))
        self.assertEqual([p.tipo for p in classifica(out)], ["scansione"])

    def test_unisci_in_ordine(self):
        self.assertEqual(unisci(["A", "B"]), "A\n\nB\n")


if __name__ == "__main__":
    unittest.main()
