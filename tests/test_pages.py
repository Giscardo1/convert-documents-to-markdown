import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from pages import classify, extract, stretches, merge  # noqa: E402

FIX = os.path.join(HERE, "fixture")
VENV = os.path.join(HERE, "..", ".venv", "bin", "python")


def setUpModule():
    if not os.path.exists(os.path.join(FIX, "page.png")):
        subprocess.run([VENV, os.path.join(HERE, "make_fixtures.py")], check=True)


def F(name):
    return os.path.join(FIX, name)


class TestPages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_classify_born_digital(self):
        self.assertEqual([p.kind for p in classify(F("born_digital.pdf"))], ["text", "text"])

    def test_classify_scan(self):
        self.assertEqual({p.kind for p in classify(F("scan.pdf"))}, {"scan"})

    def test_classify_existing_ocr(self):
        self.assertEqual(classify(F("scan_ocr.pdf"))[0].kind, "scan_ocr")

    def test_stretches_mixed(self):
        self.assertEqual(stretches(classify(F("mixed.pdf")), "accurate"), [("text", [1]), ("ocr", [2]), ("text", [3])])

    def test_existing_ocr_depends_on_level(self):
        p = classify(F("scan_ocr.pdf"))
        self.assertEqual(stretches(p, "fast")[0][0], "text")
        self.assertEqual(stretches(p, "maximum")[0][0], "ocr")

    def test_extract_pages(self):
        out = extract(F("mixed.pdf"), [2], os.path.join(self.tmp, "p2.pdf"))
        self.assertEqual([p.kind for p in classify(out)], ["scan"])

    def test_merge_in_order(self):
        self.assertEqual(merge(["A", "B"]), "A\n\nB\n")


if __name__ == "__main__":
    unittest.main()
