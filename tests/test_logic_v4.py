import unittest

from localllm import logic_v4


class TestLogicV4(unittest.TestCase):
    def test_fewshot_examples_solve_to_their_answers(self):
        for q, a, gold in logic_v4.FEWSHOT:
            ans, diag = logic_v4.translate_and_solve(q, a)
            self.assertEqual(ans, gold, diag)

    def test_split_question_strips_bbh_preamble(self):
        q = ("The following paragraphs each describe a set of three objects arranged in a fixed order. "
             "The statements are logically consistent within each paragraph. In a race, there were three cars. "
             "The red car finished first.\nOptions:\n(A) x\n(B) y\n(C) z")
        sents, opts = logic_v4.split_question(q)
        self.assertEqual(sents, ["In a race, there were three cars.", "The red car finished first."])
        self.assertEqual(list(opts), ["A", "B", "C"])

    def test_unsafe_expression_is_rejected(self):
        q, a, _ = logic_v4.FEWSHOT[2]
        bad = a.replace('pos["red lamp"] == n - 2', '__import__("os").system("echo hi")')
        ans, diag = logic_v4.translate_and_solve(q, bad)
        self.assertIsNone(ans)
        self.assertIn("error", diag)
        for expr in ['open("x")', "pos.__class__", "[1][0]", "1.5 > 0"]:
            with self.assertRaises(ValueError):
                logic_v4.compile_expr(expr, ["red lamp"])

    def test_missing_statement_line_gives_no_answer(self):
        q, a, _ = logic_v4.FEWSHOT[2]
        ans, diag = logic_v4.translate_and_solve(q, a.replace("S3 = ", "X3 = "))
        self.assertIsNone(ans)
        self.assertIn("statement lines", diag["error"])

    def test_several_orderings_give_no_answer(self):
        q, a, _ = logic_v4.FEWSHOT[0]
        ans, diag = logic_v4.translate_and_solve(q, a.replace('S4 = pos["Mia"] == 1', "S4 = True"))
        self.assertIsNone(ans)
        self.assertGreater(diag["n_solutions"], 1)

    def test_item_names_match_loosely(self):
        q, a, gold = logic_v4.FEWSHOT[1]
        ans, _ = logic_v4.translate_and_solve(q, a.replace('pos["jam"]', 'pos["the jam"]'))
        self.assertEqual(ans, gold)


if __name__ == "__main__":
    unittest.main()
