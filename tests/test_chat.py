"""Interactive mode: how much of the conversation is remembered."""
import io
import unittest
from unittest import mock

from localllm import chat, config, server, solvers


class TestTrim(unittest.TestCase):
    def test_budget(self):
        self.assertEqual(config.BUDGET, 7040)

    def test_trim(self):
        h = [({"role": "user"}, 1000), ({"role": "assistant"}, 2000)] * 2  # 6000 tokens
        self.assertEqual(chat.trim(h, 1000), (h, 0))
        self.assertEqual(chat.trim(h, 1100), (h[2:], 1))
        self.assertEqual(chat.trim(h, 7000), ([], 2))


class TestRepl(unittest.TestCase):
    def run_repl(self, inputs, reply="あ" * 3000):
        sent = []

        def fake_answer(q, mode, out=None, history=None):
            sent.append((q, mode, [m["content"] for m in (history or [])]))
            return {"text": reply, "mode": mode}

        buf, it = io.StringIO(), iter(inputs)
        with mock.patch.object(solvers, "answer", fake_answer), mock.patch.object(server, "start", lambda r, wait=0: None):
            chat.repl(counter=len, inp=lambda p: next(it), out=buf)  # counter=len: one character = one token
        return sent, buf.getvalue()

    def test_remembers_and_reports(self):
        sent, log = self.run_repl(["こんにちは", "続き", "さらに", "/mem", "/reset", "/mem", "/quit"])
        self.assertEqual(sent[0][2], [])
        self.assertEqual(sent[1][2], ["こんにちは", "あ" * 3000])
        self.assertEqual(sent[2][2][0], "こんにちは")  # 6039 + 11 tokens still fit
        self.assertNotIn("（古い会話", log)
        self.assertIn("覚えている会話: 3 往復", log)
        self.assertIn("覚えている会話: 0 往復", log)

    def test_forgets_the_oldest_turn(self):
        sent, log = self.run_repl(["一", "二", "三", "四", "/quit"])
        self.assertIn("（古い会話を 1 往復分忘れた）", log)
        self.assertEqual(sent[3][2][0], "二")
        self.assertEqual(len(sent[3][2]), 4)

    def test_rejects_a_question_that_cannot_fit(self):
        sent, log = self.run_repl(["x" * 8000, "/quit"])
        self.assertEqual(sent, [])
        self.assertIn("質問が長すぎる", log)

    def test_math_is_not_kept(self):
        sent, log = self.run_repl(["りんごが3個あり、5個もらった。全部でいくつ？", "/mem", "/quit"], reply="")
        self.assertEqual(sent[0][1], "auto")
        self.assertIn("覚えている会話: 0 往復", log)


if __name__ == "__main__":
    unittest.main()
