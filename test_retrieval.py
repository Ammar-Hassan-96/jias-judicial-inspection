import unittest, bench_retrieval as B, retrieval as R
class T(unittest.TestCase):
    def test_improves_and_never_worse(self):
        h1o, h3o, h1n, h3n, h4n, n = B.main()
        self.assertGreaterEqual(h3n, h3o); self.assertGreaterEqual(h1n, h1o); self.assertGreaterEqual(h3n / n, 0.9)
    def test_unrelated_query_returns_nothing(self):
        self.assertEqual(R.rank(B.LIB, "وصفة كعك بالشوكولاتة والفانيليا", 4), [])
    def test_only_given_passages_are_returned(self):
        for i, _ in R.rank(B.LIB, "التقادم", 4): self.assertLess(i, len(B.LIB))
if __name__ == "__main__": unittest.main()
