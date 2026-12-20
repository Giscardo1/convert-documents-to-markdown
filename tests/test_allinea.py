import os
import random
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from allinea import allinea, chiave, coppie, presente, supporto  # noqa: E402
from testo import tokens  # noqa: E402


def T(s):
    return tokens(s)


def K(s):
    return [chiave(t) for t in tokens(s)]


class TestAllinea(unittest.TestCase):
    def test_uguali_un_solo_equal(self):
        self.assertEqual([o.tag for o in allinea(T("a b c d"), T("a b c d"))], ["equal"])

    def test_inserzione(self):
        ops = allinea(T("uno due tre"), T("uno x1 x2 x3 x4 x5 x6 x7 due tre"))
        self.assertIn(("insert", 7), [(o.tag, o.j2 - o.j1) for o in ops])

    def test_accento_conta_come_sostegno(self):
        s = supporto(1, {"r": (T("attività"), allinea(T("attivita"), T("attività")))})
        self.assertEqual(s[0], {"r"})

    def test_numero_scritto_diverso_conta_come_sostegno(self):
        s = supporto(1, {"r": (T("0.05"), allinea(T("0,05"), T("0.05")))})
        self.assertEqual(s[0], {"r"})

    def test_paragrafi_scambiati_trovati(self):
        self.assertTrue(presente(K("gamma delta epsilon zeta eta theta"),
                                 T("alfa beta gamma delta epsilon zeta eta theta"), 0.8))

    def test_parole_sparse_non_bastano(self):
        riempi = " ".join(f"r{i}" for i in range(50))
        sparse = " ".join(f"{w} {riempi}" for w in "uno due tre quattro cinque sei".split())
        self.assertFalse(presente(K("uno due tre quattro cinque sei"), T(sparse), 0.8))

    def test_presente_con_ripetizioni(self):
        d = "hai mai avuto perdita dei sensi durante lo sforzo fisico"
        self.assertTrue(presente(K(" ".join([d] * 3)), T("testo prima " + d + " testo dopo"), 0.8))

    def test_coppie_trova_paragrafo_spostato(self):
        x, y = "alfa beta gamma delta epsilon zeta eta", "uno due tre quattro cinque sei sette otto"
        p, s = T(x + " " + y), T(y + " " + x)
        ug, uno = coppie(p, s, allinea(p, s))
        self.assertEqual(sorted(ug), list(range(len(p))))

    def test_prestazioni_10000_parole(self):
        rnd = random.Random(1)
        voc = [f"p{i}" for i in range(3000)]
        a = [rnd.choice(voc) for _ in range(10000)]
        b = [w if rnd.random() > 0.05 else rnd.choice(voc) for w in a]
        b = b[:4000] + b[6000:8000] + b[4000:6000] + b[8000:]   # one block moved
        t0 = time.time()
        ops = allinea(T(" ".join(a)), T(" ".join(b)))
        self.assertLess(time.time() - t0, 30)
        self.assertTrue(any(o.tag == "equal" for o in ops))


if __name__ == "__main__":
    unittest.main()
