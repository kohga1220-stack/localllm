"""The Neutrino-2 backend against a fake server. No model, no runtime, no macOS needed."""
import io
import unittest
from unittest import mock

from localllm import chat, cli, config, logic_v4, neutrino2, server, solvers

from fake_server import FakeServer

GEN = dict(max_tokens=5120, thinking_budget=4096, reasoning_effort="medium", temperature=0.6, top_p=0.95)


class Neutrino2Test(unittest.TestCase):
    def setUp(self):
        self.srv = FakeServer()
        self.addCleanup(self.srv.close)

        def no_llama(*a, **k):
            raise AssertionError("llama-server must not be used")
        for p in (mock.patch.object(neutrino2, "PORT", self.srv.port), mock.patch.object(config, "BACKEND", "neutrino2"),
                  mock.patch.object(neutrino2, "start", lambda role="main", wait=0: None),
                  mock.patch.object(server, "start", no_llama)):
            p.start()
            self.addCleanup(p.stop)
        self.out = io.StringIO()

    def ask(self, q, mode, *replies):
        self.srv.replies = [(t, "stop") for t in replies]
        r = solvers.answer(q, mode, self.out)
        self.assertEqual(self.srv.replies, [])
        for b in self.srv.bodies():
            self.assertEqual({k: v for k, v in b.items() if k not in ("messages", "stream")}, GEN)
        return r

    def test_math_and_choice(self):
        r = self.ask("Tom has 3 apples and buys 5 more. How many?", "math", "Answer: 8")
        self.assertEqual(r["answer"], "8")
        self.assertTrue(self.srv.bodies()[-1]["messages"][0]["content"].endswith(config.MATH_INSTR))
        self.assertEqual(self.ask("どれ？\n1. 赤\n2. 青", "choice", "Answer: (B)")["answer"], "(2)")

    def test_logic(self):
        q, good, gold = logic_v4.FEWSHOT[0]
        r = self.ask(q, "logic", good)
        self.assertEqual((r["answer"], r["steps"]), (f"({gold})", ["neutrino2:V4"]))
        r = self.ask(q, "logic", "items = [...]", "...\nAnswer: (C)")
        self.assertEqual(r["answer"], "(C)")
        self.assertTrue(self.srv.bodies()[-1]["messages"][0]["content"].endswith(config.INSTR["LONG"]))

    def test_chat_streams_and_stops_a_loop(self):
        self.assertEqual(self.ask("こんにちは", "auto", "こんにちは。元気です。")["text"], "こんにちは。元気です。")
        r = self.ask("本を挙げて", "chat", "はじめに。" + "「星の海」著者は山田。" * 60)
        self.assertEqual(r["calls"][0]["finish"], "loop")
        self.assertFalse(neutrino2.looping("-" * 500) or neutrino2.looping("普通の文章です。" * 3))

    def test_memory_budget(self):
        self.srv.replies = [("あ" * 9000, "stop")] * 3
        qs = iter(["一", "二", "三", "/quit"])
        chat.repl(inp=lambda p: next(qs), out=self.out)
        self.assertEqual([len(b["messages"]) for b in self.srv.bodies()], [1, 3, 3])
        self.assertIn("1 往復分忘れた", self.out.getvalue())

    def test_command_line_switch(self):
        with mock.patch.object(config, "BACKEND", "llama"), mock.patch.object(solvers, "answer") as a:
            cli.main(["--neutrino2", "こんにちは"])
            self.assertEqual(config.BACKEND, "neutrino2")
        a.assert_called_once_with("こんにちは", "auto")

    def test_too_many_items_is_undecided(self):
        items = ", ".join(f'"x{i}"' for i in range(12))
        ans, diag = logic_v4.translate_and_solve("A b.\nOptions:\n(A) c", f"items = [{items}]\nS1 = True\nA = True")
        self.assertIsNone(ans)
        self.assertIn("too many", diag["error"])


if __name__ == "__main__":
    unittest.main()
