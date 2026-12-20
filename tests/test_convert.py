import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
CONV = os.path.join(SKILL, "scripts", "convert.py")
FIX = os.path.join(HERE, "fixture")
INSTALLED = os.path.expanduser("~/.claude/skills/convert-documents-to-markdown/scripts/convert.py")
SLOW = os.environ.get("OCR_SLOW_TESTS") == "1"
sys.path.insert(0, HERE)
from test_maximum import fake, setUpModule  # noqa: E402,F401  (same fixtures, same recorded readings)


def execute(*args, env=None, script=CONV):
    return subprocess.run([sys.executable, script, *args], capture_output=True, text=True,
                          env=dict(os.environ, CONVERT_NO_DIALOG="1", **(env or {})))


class TestConvert(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_analyze_json(self):
        expected = {"born_digital.pdf": ([], [], [1, 2]), "scan.pdf": ([1, 2], [], []),
                  "mixed.pdf": ([2], [], [1, 3]), "scan_ocr.pdf": ([], [1], [])}
        for name, (ocr, existing, text) in expected.items():
            r = execute("--analyze", os.path.join(FIX, name))
            self.assertEqual(r.returncode, 0, r.stderr)
            d = json.loads(r.stdout)
            self.assertEqual((d["file"], d["kind"], d["pages"], d["ocr_pages"], d["existing_ocr_pages"],
                              d["text_pages"]), (name, "pdf", len(ocr + existing + text), ocr, existing, text))
        stime = {"born_digital.pdf": (0, 0, 0), "scan.pdf": (10, 105, 245), "scan_ocr.pdf": (0, 75, 145)}
        for name, (v, a, m) in stime.items():
            d = json.loads(execute("--analyze", os.path.join(FIX, name)).stdout)
            self.assertEqual(d["estimate_seconds"], {"fast": v, "accurate": a, "maximum": m}, name)
        d = json.loads(execute("--analyze", os.path.join(FIX, "page.png")).stdout)
        self.assertEqual((d["kind"], d["pages"], d["ocr_pages"]), ("image", 1, [1]))

    def _maximum(self, without=()):
        out = os.path.join(self.tmp, "out.md")
        r = execute(os.path.join(FIX, "scan.pdf"), "-o", out, "--level", "maximum", "--mode", "fix",
                   env={"OCR_MAXIMUM_FAKE_READINGS": fake(os.path.join(self.tmp, "fake"), without)})
        with open(out, encoding="utf-8") as f:
            return r, f.read()

    def test_exit_code_5_if_a_reader_is_missing(self):
        r, md = self._maximum(without=("marker",))
        self.assertEqual(r.returncode, 5, r.stderr)
        self.assertIn("## Control sheet", md)
        self.assertIn("Marker", md.split("\n---\n")[0])

    def test_maximum_complete_exit_0(self):
        r, md = self._maximum()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("> **Missing passage added**", md)

    def test_stretches_merged(self):
        sys.path.insert(0, os.path.join(SKILL, "scripts"))
        import argparse
        import convert
        head = "<!-- c -->\n\n## Control sheet\n\nx\n---\n\n"
        t1 = ({"numbers": [1], "stretch_kind": "text"}, (0, "Text one.\n", "docling"))
        t2 = ({"numbers": [2, 3], "stretch_kind": "ocr", "maximum": {"info": {"head": head}}, "missing": [(3, "passage")]},
              (5, head + "Scan⚠1.\n", "maximum"))
        t3 = ({"numbers": [4], "stretch_kind": "text"}, (1, None, "failed"))
        a = argparse.Namespace(level="maximum")
        code, md, _note = convert.assemble([t1, t2, t3], a)
        self.assertEqual(code, 4)
        self.assertTrue(md.startswith(head))
        self.assertEqual(md.count("## Control sheet"), 1)
        idx = [md.index(x) for x in ("<!-- Page 1:", "Text one", "<!-- Pages 2-3:", "Scan⚠1",
                                     "<!-- Page 4: conversion failed")]
        self.assertEqual(idx, sorted(idx))
        self.assertTrue(md.rstrip().endswith("- page 3: passage"))
        self.assertEqual(convert.assemble([t1, t2], a)[0], 5)

    def test_fast_and_level_together_exit_2(self):
        r = execute(os.path.join(FIX, "born_digital.pdf"), "--fast", "--level", "maximum")
        self.assertEqual(r.returncode, 2)

    @unittest.skipUnless(SLOW, "slow: OCR_SLOW_TESTS=1")
    def test_mixed_in_order(self):
        out = os.path.join(self.tmp, "mixed.md")
        r = execute(os.path.join(FIX, "mixed.pdf"), "-o", out, "--level", "fast")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out, encoding="utf-8") as f:
            md = f.read()
        i1, i2, i3 = md.find("Prova di conversione"), md.find("agonistico", md.find("Page 2")), md.find("Seconda pagina")
        self.assertTrue(0 <= i1 < i2 < i3, md)
        self.assertIn("<!-- Page 2:", md)

    @unittest.skipUnless(SLOW, "slow: OCR_SLOW_TESTS=1")
    def test_scanner_ocr_layer_at_fast_level(self):
        # spec: at the fast level the scanner's OCR layer is used as it is; AnyDoc refuses such a page (found in
        # Task 10: exit 3 and "the file is corrupt" for a short scanned page)
        out = os.path.join(self.tmp, "scanner.md")
        r = execute(os.path.join(FIX, "scan_ocr.pdf"), "-o", out, "--level", "fast")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("no OCR", r.stderr)
        with open(out, encoding="utf-8") as f:
            self.assertIn("nuoto agonistico", f.read())

    @unittest.skipUnless(SLOW and os.path.exists(INSTALLED), "slow: OCR_SLOW_TESTS=1 and the skill installed")
    def test_born_digital_same_as_before(self):
        new_md, old = os.path.join(self.tmp, "new.md"), os.path.join(self.tmp, "old.md")
        self.assertEqual(execute(os.path.join(FIX, "born_digital.pdf"), "-o", new_md).returncode, 0)
        self.assertEqual(execute(os.path.join(FIX, "born_digital.pdf"), "-o", old, script=INSTALLED).returncode, 0)
        with open(new_md, "rb") as f, open(old, "rb") as g:
            self.assertEqual(f.read(), g.read())

    @unittest.skipUnless(SLOW and sys.platform == "darwin", "slow, macOS only: OCR_SLOW_TESTS=1")
    def test_heic_converted_to_png(self):
        heic, out = os.path.join(self.tmp, "photo.heic"), os.path.join(self.tmp, "photo.md")
        subprocess.run(["sips", "-s", "format", "heic", os.path.join(FIX, "page.png"), "--out", heic],
                       check=True, capture_output=True)
        r = execute(heic, "-o", out, "--level", "fast")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("PNG", r.stderr)
        with open(out, encoding="utf-8") as f:
            self.assertIn("agonistico", f.read())


if __name__ == "__main__":
    unittest.main()
