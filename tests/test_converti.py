import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(QUI)
CONV = os.path.join(SKILL, "scripts", "converti.py")
FIX = os.path.join(QUI, "fixture")
INSTALLATA = os.path.expanduser("~/.claude/skills/convert-documents-to-markdown/scripts/converti.py")
LENTI = os.environ.get("OCR_LENTI") == "1"
sys.path.insert(0, QUI)
from test_massima import finte, setUpModule  # noqa: E402,F401  (same fixtures, same recorded readings)


def esegui(*args, env=None, script=CONV):
    return subprocess.run([sys.executable, script, *args], capture_output=True, text=True,
                          env=dict(os.environ, CONVERTI_NO_DIALOG="1", **(env or {})))


class TestConverti(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_analizza_json(self):
        attesi = {"digitale.pdf": ([], [], [1, 2]), "scansione.pdf": ([1, 2], [], []),
                  "misto.pdf": ([2], [], [1, 3]), "scansione_ocr.pdf": ([], [1], [])}
        for nome, (ocr, esistente, testo) in attesi.items():
            r = esegui("--analizza", os.path.join(FIX, nome))
            self.assertEqual(r.returncode, 0, r.stderr)
            d = json.loads(r.stdout)
            self.assertEqual((d["file"], d["tipo"], d["pagine"], d["pagine_ocr"], d["pagine_ocr_esistente"],
                              d["pagine_testo"]), (nome, "pdf", len(ocr + esistente + testo), ocr, esistente, testo))
        stime = {"digitale.pdf": (0, 0, 0), "scansione.pdf": (10, 105, 245), "scansione_ocr.pdf": (0, 75, 145)}
        for nome, (v, a, m) in stime.items():
            d = json.loads(esegui("--analizza", os.path.join(FIX, nome)).stdout)
            self.assertEqual(d["stima_secondi"], {"veloce": v, "accurata": a, "massima": m}, nome)
        d = json.loads(esegui("--analizza", os.path.join(FIX, "pagina.png")).stdout)
        self.assertEqual((d["tipo"], d["pagine"], d["pagine_ocr"]), ("immagine", 1, [1]))

    def _massima(self, senza=()):
        out = os.path.join(self.tmp, "out.md")
        r = esegui(os.path.join(FIX, "scansione.pdf"), "-o", out, "--livello", "massima", "--modo", "correggi",
                   env={"OCR_MASSIMA_LETTURE_FINTE": finte(os.path.join(self.tmp, "finte"), senza)})
        with open(out, encoding="utf-8") as f:
            return r, f.read()

    def test_codice_5_se_manca_un_lettore(self):
        r, md = self._massima(senza=("marker",))
        self.assertEqual(r.returncode, 5, r.stderr)
        self.assertIn("## Scheda di controllo", md)
        self.assertIn("Marker", md.split("\n---\n")[0])

    def test_massima_completa_codice_0(self):
        r, md = self._massima()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("> **Passo mancante aggiunto**", md)

    def test_unione_dei_tratti(self):
        sys.path.insert(0, os.path.join(SKILL, "scripts"))
        import argparse
        import converti
        testa = "<!-- c -->\n\n## Scheda di controllo\n\nx\n---\n\n"
        t1 = ({"numeri": [1], "genere": "testo"}, (0, "Testo uno.\n", "docling"))
        t2 = ({"numeri": [2, 3], "genere": "ocr", "massima": {"info": {"testa": testa}}, "missing": [(3, "passo")]},
              (5, testa + "Scansione⚠1.\n", "massima"))
        t3 = ({"numeri": [4], "genere": "testo"}, (1, None, "failed"))
        a = argparse.Namespace(livello="massima")
        code, md, _note = converti.assemble([t1, t2, t3], a)
        self.assertEqual(code, 4)
        self.assertTrue(md.startswith(testa))
        self.assertEqual(md.count("## Scheda di controllo"), 1)
        idx = [md.index(x) for x in ("<!-- Pagina 1:", "Testo uno", "<!-- Pagine 2-3:", "Scansione⚠1",
                                     "<!-- Pagina 4: conversione non riuscita")]
        self.assertEqual(idx, sorted(idx))
        self.assertTrue(md.rstrip().endswith("- page 3: passo"))
        self.assertEqual(converti.assemble([t1, t2], a)[0], 5)

    def test_veloce_e_livello_insieme_errore_2(self):
        r = esegui(os.path.join(FIX, "digitale.pdf"), "--veloce", "--livello", "massima")
        self.assertEqual(r.returncode, 2)

    @unittest.skipUnless(LENTI, "lenta: OCR_LENTI=1")
    def test_misto_in_ordine(self):
        out = os.path.join(self.tmp, "misto.md")
        r = esegui(os.path.join(FIX, "misto.pdf"), "-o", out, "--livello", "veloce")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out, encoding="utf-8") as f:
            md = f.read()
        i1, i2, i3 = md.find("Prova di conversione"), md.find("agonistico", md.find("Pagina 2")), md.find("Seconda pagina")
        self.assertTrue(0 <= i1 < i2 < i3, md)
        self.assertIn("<!-- Pagina 2:", md)

    @unittest.skipUnless(LENTI, "lenta: OCR_LENTI=1")
    def test_strato_ocr_dello_scanner_al_livello_veloce(self):
        # spec: at the fast level the scanner's OCR layer is used as it is; AnyDoc refuses such a page (found in
        # Task 10: exit 3 and "the file is corrupt" for a short scanned page)
        out = os.path.join(self.tmp, "scanner.md")
        r = esegui(os.path.join(FIX, "scansione_ocr.pdf"), "-o", out, "--livello", "veloce")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("no OCR", r.stderr)
        with open(out, encoding="utf-8") as f:
            self.assertIn("nuoto agonistico", f.read())

    @unittest.skipUnless(LENTI and os.path.exists(INSTALLATA), "lenta: OCR_LENTI=1 e skill installata")
    def test_digitale_identico_a_prima(self):
        nuovo, vecchio = os.path.join(self.tmp, "nuovo.md"), os.path.join(self.tmp, "vecchio.md")
        self.assertEqual(esegui(os.path.join(FIX, "digitale.pdf"), "-o", nuovo).returncode, 0)
        self.assertEqual(esegui(os.path.join(FIX, "digitale.pdf"), "-o", vecchio, script=INSTALLATA).returncode, 0)
        with open(nuovo, "rb") as f, open(vecchio, "rb") as g:
            self.assertEqual(f.read(), g.read())

    @unittest.skipUnless(LENTI and sys.platform == "darwin", "lenta, solo macOS: OCR_LENTI=1")
    def test_heic_convertita_in_png(self):
        heic, out = os.path.join(self.tmp, "foto.heic"), os.path.join(self.tmp, "foto.md")
        subprocess.run(["sips", "-s", "format", "heic", os.path.join(FIX, "pagina.png"), "--out", heic],
                       check=True, capture_output=True)
        r = esegui(heic, "-o", out, "--livello", "veloce")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("PNG", r.stderr)
        with open(out, encoding="utf-8") as f:
            self.assertIn("agonistico", f.read())


if __name__ == "__main__":
    unittest.main()
