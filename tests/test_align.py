import os
import random
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from align import align, word_key, word_pairs, present, support  # noqa: E402
from text import tokens  # noqa: E402


def T(s):
    return tokens(s)


def K(s):
    return [word_key(t) for t in tokens(s)]


class TestAlign(unittest.TestCase):
    def test_identical_one_equal(self):
        self.assertEqual([o.tag for o in align(T("a b c d"), T("a b c d"))], ["equal"])

    def test_insertion(self):
        ops = align(T("uno due tre"), T("uno x1 x2 x3 x4 x5 x6 x7 due tre"))
        self.assertIn(("insert", 7), [(o.tag, o.j2 - o.j1) for o in ops])

    def test_accent_counts_as_support(self):
        s = support(1, {"r": (T("attività"), align(T("attivita"), T("attività")))})
        self.assertEqual(s[0], {"r"})

    def test_number_written_differently_counts_as_support(self):
        s = support(1, {"r": (T("0.05"), align(T("0,05"), T("0.05")))})
        self.assertEqual(s[0], {"r"})

    def test_swapped_paragraphs_found(self):
        self.assertTrue(present(K("gamma delta epsilon zeta eta theta"),
                                 T("alfa beta gamma delta epsilon zeta eta theta"), 0.8))

    def test_scattered_words_not_enough(self):
        fill_in = " ".join(f"r{i}" for i in range(50))
        sparse = " ".join(f"{w} {fill_in}" for w in "uno due tre quattro cinque sei".split())
        self.assertFalse(present(K("uno due tre quattro cinque sei"), T(sparse), 0.8))

    def test_present_with_repetitions(self):
        d = "hai mai avuto perdita dei sensi durante lo sforzo fisico"
        self.assertTrue(present(K(" ".join([d] * 3)), T("testo prima " + d + " testo dopo"), 0.8))

    def test_pairs_find_moved_paragraph(self):
        x, y = "alfa beta gamma delta epsilon zeta eta", "uno due tre quattro cinque sei sette otto"
        p, s = T(x + " " + y), T(y + " " + x)
        ug, one = word_pairs(p, s, align(p, s))
        self.assertEqual(sorted(ug), list(range(len(p))))

    def test_performance_10000_words(self):
        rnd = random.Random(1)
        voc = [f"p{i}" for i in range(3000)]
        a = [rnd.choice(voc) for _ in range(10000)]
        b = [w if rnd.random() > 0.05 else rnd.choice(voc) for w in a]
        b = b[:4000] + b[6000:8000] + b[4000:6000] + b[8000:]   # one block moved
        t0 = time.time()
        ops = align(T(" ".join(a)), T(" ".join(b)))
        self.assertLess(time.time() - t0, 30)
        self.assertTrue(any(o.tag == "equal" for o in ops))


if __name__ == "__main__":
    unittest.main()
