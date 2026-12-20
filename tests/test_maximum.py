import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import readers  # noqa: E402
import maximum  # noqa: E402
from reconcile import Addition, Correction, Outcome, Mark  # noqa: E402
from control_sheet import control_sheet  # noqa: E402

FIX = os.path.join(HERE, "fixture")
P1 = "Il paziente pratica nuoto da dieci anni."
P2 = "Nessun sintomo durante lo sforzo massimale."
PASSAGE = "Riferisce palpitazioni sporadiche dopo il caffè del mattino."
GUIDE_TEXT, WITH_PASSAGE = P1 + "\n\n" + P2, P1 + " " + PASSAGE + "\n\n" + P2


def setUpModule():
    if not os.path.exists(os.path.join(FIX, "page.png")):
        subprocess.run([os.path.join(HERE, "..", ".venv", "bin", "python"), os.path.join(HERE, "make_fixtures.py")],
                       check=True)


def fake(folder_, without=()):
    """Recorded readings: the guide lacks PASSAGE, rapidocr and lightonocr have it."""
    os.makedirs(folder_, exist_ok=True)
    readings_data = {"mineru": {"md": GUIDE_TEXT}, "rapidocr": {"pages": {"1": WITH_PASSAGE}}, "lightonocr": {"pages": {"1": WITH_PASSAGE}},
            "marker": {"pages": {"1": GUIDE_TEXT}}}
    for name, d in readings_data.items():
        if name not in without:
            with open(os.path.join(folder_, name + ".json"), "w", encoding="utf-8") as f:
                json.dump(d, f)
    return folder_


class TestControlSheet(unittest.TestCase):
    def test_sheet_counts_and_table(self):
        e = Outcome("x", [Mark(1, "number", 2, "frequenza 58 battiti", "58", {"rapidocr": "68", "marker": "68"})],
                  [Correction(3, "attivita", "attività", ("lightonocr", "rapidocr"))],
                  [Addition(2, "Riferisce palpitazioni", ("lightonocr", "rapidocr"), False)],
                  [Addition(4, "passo di una sola lettura", ("marker",), False)], {1: 0.95, 2: 0.6})
        s = control_sheet({"engines": {"mineru": "MinerU 4.4.6"}, "failed": [], "seconds": 125, "mode": "fix",
                    "pages": [1, 2], "guide": "mineru"}, e, [])
        self.assertTrue(s.startswith("## Control sheet"))
        self.assertIn("| 1 | 2 | number | 58 |", s)
        self.assertRegex(s, r"low agreement[^\n]*: 2\b")
        self.assertNotRegex(s, r",\s+e\s")
        self.assertTrue(s.endswith("\n---\n"))

    def test_sheet_one_page_and_missing_passage(self):
        e = Outcome("x", [Mark(1, "missing", 1, "nuoto da dieci anni.", "", {"rapidocr": "Riferisce palpitazioni"})],
                  [], [], [], {1: 0.9})
        s = control_sheet({"engines": {"mineru": "MinerU 4.4.6"}, "failed": [], "seconds": 3, "mode": "flag",
                    "pages": [1], "guide": "mineru"}, e, [])
        self.assertIn("Maximum-level reading of 1 page in", s)
        self.assertIn("| 1 | 1 | missing | missing · around: nuoto da dieci anni. |", s)

    def test_sheet_marker_not_installed(self):
        e = Outcome("x", [], [], [], [], {1: 0.95})
        s = control_sheet({"engines": {"mineru": "MinerU 4.4.6", "rapidocr": "R", "lightonocr": "L"}, "failed": [],
                    "excluded": ["marker"], "seconds": 3, "mode": "fix", "pages": [1], "guide": "mineru"}, e, [])
        self.assertIn("check readings RapidOCR, LightOnOCR-2 (Marker not installed).", s)
        self.assertNotIn("Readings that failed", s)


class TestMaximum(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(os.environ.pop, "OCR_MAXIMUM_FAKE_READINGS", None)

    def _read(self, without=()):
        d = tempfile.mkdtemp(dir=self.tmp)   # each call its own folder: the reading cache belongs to one run
        os.environ["OCR_MAXIMUM_FAKE_READINGS"] = fake(os.path.join(d, "fake"), without)
        return maximum.read(os.path.join(FIX, "scan.pdf"), os.path.join(d, "out.md"), d, mode="fix")

    def test_maximum_with_fake_readings(self):
        md, info = self._read()
        self.assertIn("## Control sheet", md)
        self.assertIn("> **Missing passage added**", md)
        self.assertEqual((info["failed"], info["guide"], info["additions"]), ([], "mineru", 1))

    def test_maximum_reader_missing(self):
        md, info = self._read(without=("marker",))
        self.assertEqual(info["failed"], ["marker"])
        self.assertIn("Marker", md.split("---")[0])

    def test_maximum_without_marker_by_choice(self):
        # installed with NO_MARKER=1 (Marker's model licence): three readings, none missing, the sheet says so
        flag = os.path.join(self.tmp, ".no-marker")
        open(flag, "w").close()
        old, readers.NO_MARKER = readers.NO_MARKER, flag
        self.addCleanup(setattr, readers, "NO_MARKER", old)
        md, info = self._read()   # Marker's recorded reading is there but is not read
        self.assertEqual((info["failed"], info["excluded"]), ([], ["marker"]))
        head = md.split("\n---\n")[0]
        self.assertIn("compared with RapidOCR, LightOnOCR-2;", head)
        self.assertIn("(Marker not installed)", head)

    def test_guide_text_fallback(self):
        md, info = self._read(without=("mineru",))
        self.assertEqual(info["guide"], "lightonocr")
        self.assertIn("guide text LightOnOCR-2 instead of MinerU;", md)
        md, info = self._read(without=("mineru", "lightonocr"))
        self.assertEqual(info["guide"], "rapidocr")
        self.assertIn("guide text RapidOCR instead of MinerU and LightOnOCR-2;", md)

    def test_first_mark_and_no_figure_text(self):
        d = tempfile.mkdtemp(dir=self.tmp)
        folder = fake(os.path.join(d, "fake"))
        fig = ("![Figure 1](out_figure/figure_01.png)\n\n> *Text inside figure 1 (automatic OCR, one line per box; "
               "check it on the figure):*\n> FREQUENZA CARDIACA\n> SOGLIA")
        with open(os.path.join(folder, "mineru.json"), "w", encoding="utf-8") as f:
            json.dump({"md": GUIDE_TEXT + "\n\n" + fig}, f)
        os.environ["OCR_MAXIMUM_FAKE_READINGS"] = folder
        md, info = maximum.read(os.path.join(FIX, "scan.pdf"), os.path.join(d, "out.md"), d, mode="flag",
                                 first_mark=7, figure_text=False)
        self.assertIn("⚠7", md)
        self.assertNotIn("⚠1", md)
        self.assertIn("![Figure 1](out_figure/figure_01.png)", md)
        self.assertNotIn("Text inside figure", md)
        self.assertNotIn("SOGLIA", md)


if __name__ == "__main__":
    unittest.main()
