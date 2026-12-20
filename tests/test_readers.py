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
from readers import ReadingFailed, split_marker, read  # noqa: E402

FIX = os.path.join(HERE, "fixture")
SLOW = os.environ.get("OCR_SLOW_TESTS") == "1"


def setUpModule():
    if not os.path.exists(os.path.join(FIX, "page.png")):
        subprocess.run([os.path.join(HERE, "..", ".venv", "bin", "python"), os.path.join(HERE, "make_fixtures.py")],
                       check=True)


def F(name):
    return os.path.join(FIX, name)


class TestReaders(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for v in ("OCR_MAXIMUM_FAILURE", "OCR_MAXIMUM_FAKE_READINGS"):
            self.addCleanup(os.environ.pop, v, None)
            os.environ.pop(v, None)
        self.addCleanup(setattr, readers, "_execute", readers._execute)

    def _cache(self, name, sha):
        with open(os.path.join(self.tmp, name + ".json"), "w") as f:
            json.dump({"pages": {"1": "uno due tre"}, "seconds": 1.0, "version": "x", "sha256": sha}, f)

    def test_cache_skipped_if_same_sha(self):
        self._cache("rapidocr", readers.sha256(F("scan.pdf")))

        def forbidden(*a, **k):
            raise AssertionError("the reader must not run when the cache matches")
        readers._execute = forbidden
        self.assertEqual(read("rapidocr", F("scan.pdf"), self.tmp, self.tmp)["pages"], {1: "uno due tre"})

    def test_cache_redone_if_sha_differs(self):
        self._cache("rapidocr", "0" * 64)
        calls = []
        readers._execute = lambda name, src, tmp, figure_dir=None: calls.append(name) or {"pages": {1: "nuovo"}}
        r = read("rapidocr", F("scan.pdf"), self.tmp, self.tmp)
        self.assertEqual((calls, r["pages"]), (["rapidocr"], {1: "nuovo"}))
        with open(os.path.join(self.tmp, "rapidocr.json")) as f:
            self.assertEqual(json.load(f)["sha256"], readers.sha256(F("scan.pdf")))

    def test_cache_of_version_2_0_read_again(self):
        # version 2.0 wrote Italian keys ("pagine", "figure"): such a cache is read again, never used half-empty
        sha = readers.sha256(F("scan.pdf"))
        for name, old in (("rapidocr", {"pagine": {"1": "vecchio"}}), ("mineru", {"md": "vecchio", "figure": []})):
            with open(os.path.join(self.tmp, name + ".json"), "w") as f:
                json.dump(dict(old, secondi=1.0, versione="x", sha256=sha), f)
        calls = []
        readers._execute = lambda name, src, tmp, figure_dir=None: calls.append(name) or (
            {"md": "fresh", "figures": []} if name == "mineru" else {"pages": {1: "fresh"}})
        self.assertEqual(read("rapidocr", F("scan.pdf"), self.tmp, self.tmp)["pages"], {1: "fresh"})
        self.assertEqual(read("mineru", F("scan.pdf"), self.tmp, self.tmp)["md"], "fresh")
        self.assertEqual(calls, ["rapidocr", "mineru"])

    def test_split_marker(self):
        md = "{0}" + "-" * 48 + "\n\nuno\n\n{1}" + "-" * 48 + "\n\ndue"
        self.assertEqual(split_marker(md), {1: "uno", 2: "due"})

    def test_simulated_failure(self):
        os.environ["OCR_MAXIMUM_FAILURE"] = "marker"
        with self.assertRaises(ReadingFailed):
            read("marker", F("scan.pdf"), self.tmp, self.tmp)

    def test_fake_readings(self):
        d = os.path.join(self.tmp, "fake")
        os.makedirs(d)
        with open(os.path.join(d, "lightonocr.json"), "w") as f:
            json.dump({"pages": {"2": "due"}}, f)
        os.environ["OCR_MAXIMUM_FAKE_READINGS"] = d
        self.assertEqual(read("lightonocr", F("scan.pdf"), self.tmp, self.tmp)["pages"], {2: "due"})
        with self.assertRaises(ReadingFailed):
            read("marker", F("scan.pdf"), self.tmp, self.tmp)

    def test_read_images_without_output(self):
        # a reader that exits 0 without writing its JSON is a failed reading, not the end of the whole conversion
        old = readers._run
        readers._run = lambda name, cmd, timeout=None: None
        self.addCleanup(setattr, readers, "_run", old)
        with self.assertRaises(ReadingFailed):
            readers.read_images("marker", [F("page.png")], self.tmp)

    def test_unexpected_reader_error(self):
        # any other failure inside one reader (a file it did not write, a parse error) is a missing reading
        old = readers._execute

        def broken(*a, **k):
            raise OSError("file not written")
        readers._execute = broken
        self.addCleanup(setattr, readers, "_execute", old)
        with self.assertRaises(ReadingFailed):
            read("mineru", F("scan.pdf"), os.path.join(self.tmp, "cache"), self.tmp)

    def test_lightonocr_revision_pinned(self):
        # LightOnOCR-2 is loaded by commit, not by "main": a later upload to Hugging Face cannot change the reader
        skill = os.path.join(HERE, "..")
        with open(os.path.join(skill, "scripts", "vlm_pages.py"), encoding="utf-8") as f:
            m = re.search(r'^REVISION = "([0-9a-f]{40})"', f.read(), re.M)
        self.assertIsNotNone(m)
        with open(os.path.join(skill, "install.command"), encoding="utf-8") as f:
            self.assertIn(f"revision='{m.group(1)}'", f.read())

    @unittest.skipUnless(SLOW, "slow tests: OCR_SLOW_TESTS=1")
    def test_four_readers_on_scan(self):
        for name in readers.READERS:
            fig = os.path.join(self.tmp, "out_figure") if name == "mineru" else None
            r = read(name, F("scan.pdf"), os.path.join(self.tmp, "cache"), self.tmp, figure_dir=fig)
            text = r["md"] if name == "mineru" else r["pages"][1]
            self.assertGreaterEqual(len(text.split()), 20, name)

    @unittest.skipUnless(SLOW, "slow tests: OCR_SLOW_TESTS=1")
    def test_read_images(self):
        for name in ("lightonocr", "marker"):
            r = readers.read_images(name, [F("page.png")], self.tmp)
            self.assertGreaterEqual(len(r[F("page.png")].split()), 20, name)


if __name__ == "__main__":
    unittest.main()
