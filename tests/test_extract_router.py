import unittest

from localllm.extract import extract_choice, extract_math, fmt_num
from localllm.router import route


class TestExtract(unittest.TestCase):
    def test_math(self):
        self.assertEqual(extract_math("x = 1,234\nAnswer: $1,250"), 1250.0)
        self.assertEqual(extract_math("計算すると\n答え：１２"), 12.0)  # full-width digits are normalized
        self.assertEqual(extract_math("#### 7"), 7.0)
        self.assertEqual(extract_math("\\boxed{42}"), 42.0)
        self.assertEqual(extract_math("first 3, then 5"), 5.0)  # falls back to the last number
        self.assertIsNone(extract_math("no number"))
        self.assertIsNone(extract_math(""))

    def test_choice(self):
        self.assertEqual(extract_choice("so (D)"), "D")
        self.assertEqual(extract_choice("Answer: (b)"), "B")
        self.assertEqual(extract_choice("Answer: C"), "C")
        self.assertIsNone(extract_choice("Answer: (E)", letters="ABCD"))
        self.assertIsNone(extract_choice(None))

    def test_fmt(self):
        self.assertEqual(fmt_num(8.0), "8")
        self.assertEqual(fmt_num(2.5), "2.5")


class TestRoute(unittest.TestCase):
    def test_routes(self):
        self.assertEqual(route("Tom has 3 apples and buys 5 more. How many apples does he have?"), "math")
        self.assertEqual(route("りんごが3個あり、5個もらった。全部でいくつ？"), "math")
        self.assertEqual(route("On a shelf, there are three books.\nOptions:\n(A) x\n(B) y"), "logic")
        self.assertEqual(route("日本の首都はどこ？\nA. 大阪\nB. 東京\nC. 京都"), "choice")
        self.assertEqual(route("Pythonでフィボナッチを書いて"), "chat")
        self.assertEqual(route("Which is first?\nA. Ken\nB. Yui"), "logic")


if __name__ == "__main__":
    unittest.main()
