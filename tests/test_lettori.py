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
from lettori import LetturaFallita, dividi_marker, leggi  # noqa: E402

FIX = os.path.join(QUI, "fixture")
LENTI = os.environ.get("OCR_LENTI") == "1"


def setUpModule():
    if not os.path.exists(os.path.join(FIX, "pagina.png")):
        subprocess.run([os.path.join(QUI, "..", ".venv", "bin", "python"), os.path.join(QUI, "genera_fixture.py")],
                       check=True)


def F(nome):
    return os.path.join(FIX, nome)


class TestLettori(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for v in ("OCR_MASSIMA_GUASTO", "OCR_MASSIMA_LETTURE_FINTE"):
            self.addCleanup(os.environ.pop, v, None)
            os.environ.pop(v, None)
        self.addCleanup(setattr, lettori, "_esegui", lettori._esegui)

    def _cache(self, nome, sha):
        with open(os.path.join(self.tmp, nome + ".json"), "w") as f:
            json.dump({"pagine": {"1": "uno due tre"}, "secondi": 1.0, "versione": "x", "sha256": sha}, f)

    def test_cache_evitata_se_sha_uguale(self):
        self._cache("rapidocr", lettori.sha256(F("scansione.pdf")))

        def vietato(*a, **k):
            raise AssertionError("the reader must not run when the cache matches")
        lettori._esegui = vietato
        self.assertEqual(leggi("rapidocr", F("scansione.pdf"), self.tmp, self.tmp)["pagine"], {1: "uno due tre"})

    def test_cache_rifatta_se_sha_diverso(self):
        self._cache("rapidocr", "0" * 64)
        chiamate = []
        lettori._esegui = lambda nome, src, tmp, figure_dir=None: chiamate.append(nome) or {"pagine": {1: "nuovo"}}
        r = leggi("rapidocr", F("scansione.pdf"), self.tmp, self.tmp)
        self.assertEqual((chiamate, r["pagine"]), (["rapidocr"], {1: "nuovo"}))
        with open(os.path.join(self.tmp, "rapidocr.json")) as f:
            self.assertEqual(json.load(f)["sha256"], lettori.sha256(F("scansione.pdf")))

    def test_dividi_marker(self):
        md = "{0}" + "-" * 48 + "\n\nuno\n\n{1}" + "-" * 48 + "\n\ndue"
        self.assertEqual(dividi_marker(md), {1: "uno", 2: "due"})

    def test_guasto_simulato(self):
        os.environ["OCR_MASSIMA_GUASTO"] = "marker"
        with self.assertRaises(LetturaFallita):
            leggi("marker", F("scansione.pdf"), self.tmp, self.tmp)

    def test_letture_finte(self):
        d = os.path.join(self.tmp, "finte")
        os.makedirs(d)
        with open(os.path.join(d, "lightonocr.json"), "w") as f:
            json.dump({"pagine": {"2": "due"}}, f)
        os.environ["OCR_MASSIMA_LETTURE_FINTE"] = d
        self.assertEqual(leggi("lightonocr", F("scansione.pdf"), self.tmp, self.tmp)["pagine"], {2: "due"})
        with self.assertRaises(LetturaFallita):
            leggi("marker", F("scansione.pdf"), self.tmp, self.tmp)

    def test_leggi_immagini_senza_uscita(self):
        # a reader that exits 0 without writing its JSON is a failed reading, not the end of the whole conversion
        vecchio = lettori._run
        lettori._run = lambda nome, cmd, timeout=None: None
        self.addCleanup(setattr, lettori, "_run", vecchio)
        with self.assertRaises(LetturaFallita):
            lettori.leggi_immagini("marker", [F("pagina.png")], self.tmp)

    def test_errore_inatteso_di_un_lettore(self):
        # any other failure inside one reader (a file it did not write, a parse error) is a missing reading
        vecchio = lettori._esegui

        def rotto(*a, **k):
            raise OSError("file not written")
        lettori._esegui = rotto
        self.addCleanup(setattr, lettori, "_esegui", vecchio)
        with self.assertRaises(LetturaFallita):
            leggi("mineru", F("scansione.pdf"), os.path.join(self.tmp, "cache"), self.tmp)

    def test_lightonocr_revisione_fissata(self):
        # LightOnOCR-2 is loaded by commit, not by "main": a later upload to Hugging Face cannot change the reader
        skill = os.path.join(QUI, "..")
        with open(os.path.join(skill, "scripts", "vlm_pagine.py"), encoding="utf-8") as f:
            m = re.search(r'^REVISIONE = "([0-9a-f]{40})"', f.read(), re.M)
        self.assertIsNotNone(m)
        with open(os.path.join(skill, "installa.command"), encoding="utf-8") as f:
            self.assertIn(f"revision='{m.group(1)}'", f.read())

    @unittest.skipUnless(LENTI, "slow tests: OCR_LENTI=1")
    def test_quattro_lettori_su_scansione(self):
        for nome in lettori.LETTORI:
            fig = os.path.join(self.tmp, "out_figure") if nome == "mineru" else None
            r = leggi(nome, F("scansione.pdf"), os.path.join(self.tmp, "cache"), self.tmp, figure_dir=fig)
            testo = r["md"] if nome == "mineru" else r["pagine"][1]
            self.assertGreaterEqual(len(testo.split()), 20, nome)

    @unittest.skipUnless(LENTI, "slow tests: OCR_LENTI=1")
    def test_leggi_immagini(self):
        for nome in ("lightonocr", "marker"):
            r = lettori.leggi_immagini(nome, [F("pagina.png")], self.tmp)
            self.assertGreaterEqual(len(r[F("pagina.png")].split()), 20, nome)


if __name__ == "__main__":
    unittest.main()
