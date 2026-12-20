"""The pipelines against a fake llama-server: which requests are sent and how the answer is chosen."""
import io
import unittest
from unittest import mock

from localllm import config, logic_v4, server, solvers

from fake_server import FakeServer


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.main, self.think = FakeServer(), FakeServer()
        self.started = []
        patches = [
            mock.patch.dict(config.MODELS["main"], {"port": self.main.port}),
            mock.patch.dict(config.MODELS["think"], {"port": self.think.port}),
            mock.patch.object(server, "start", lambda role, wait=180: self.started.append(role)),
            mock.patch.object(server, "stop", lambda role: self.started.append("stop:" + role)),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.main.close)
        self.addCleanup(self.think.close)
        self.out = io.StringIO()

    def test_math(self):
        self.main.replies = [("step...\nAnswer: 8", "stop")]
        r = solvers.answer("Tom has 3 apples and buys 5 more. How many?", "math", self.out)
        body = self.main.bodies()[-1]
        self.assertEqual(r["answer"], "8")
        self.assertEqual((body["max_tokens"], body["temperature"], body["repeat_penalty"]), (768, 0.0, 1.05))
        self.assertTrue(body["messages"][0]["content"].endswith(config.MATH_INSTR))
        self.assertIn("答え: 8", self.out.getvalue())

    def test_choice_keeps_the_users_labels(self):
        self.main.replies = [("Answer: (C)", "stop")]
        r = solvers.answer("どれ？\n1. 赤\n2. 青\n3. 黄", "choice", self.out)
        body = self.main.bodies()[-1]
        self.assertEqual(r["answer"], "(3)")
        self.assertEqual(body["max_tokens"], 32)
        self.assertIn("選択肢:\n(A) 赤\n(B) 青\n(C) 黄", body["messages"][0]["content"])

    def test_logic_v4_answers_without_the_thinker(self):
        q, good, gold = logic_v4.FEWSHOT[0]
        self.main.replies = [(good, "stop")]
        r = solvers.answer(q, "logic", self.out)
        body = self.main.bodies()[-1]
        self.assertEqual((r["answer"], r["steps"]), (f"({gold})", ["main:V4"]))
        self.assertNotIn("think", self.started)
        self.assertEqual(self.think.bodies(), [])
        self.assertEqual(body["messages"], logic_v4.build_messages(q))
        self.assertEqual((body["max_tokens"], body["temperature"], body["cache_prompt"]), (900, 0.0, True))
        self.assertNotIn("seed", body)

    def test_logic_falls_back_to_the_thinker(self):
        q, good, _ = logic_v4.FEWSHOT[0]
        self.main.replies = [(good.replace("S3 = ", "X3 = "), "stop")]
        self.think.replies = [("...\nAnswer: (C)", "stop")]
        r = solvers.answer(q, "logic", self.out)
        self.assertEqual((r["answer"], r["steps"]), ("(C)", ["main:V4(未決)", "think:LONG"]))
        self.assertEqual(self.started[-2:], ["think", "stop:think"])  # the thinker is stopped after answering
        self.assertEqual(self.think.bodies()[-1]["max_tokens"], 1400)

    def test_logic_k2_goes_to_the_third_step(self):
        q, good, _ = logic_v4.FEWSHOT[0]
        two = good.replace('S4 = pos["Mia"] == 1', "S4 = True")
        self.main.replies = [(two, "stop"), ("long...", "length"), ("Answer: (A)", "stop")]
        self.think.replies = [("thinking...", "length")]
        r = solvers.answer(q, "logic", self.out)
        self.assertEqual(r["answer"], "(A)")
        self.assertEqual(r["steps"], ["main:V4(未決)", "think:LONG", "main:LONG", "main:B1"])
        bodies = self.main.bodies()
        self.assertEqual(bodies[1]["repeat_penalty"], 1.03)
        self.assertTrue(bodies[2]["messages"][0]["content"].endswith(config.INSTR["B1"]))

    def test_chat_streams_the_reply(self):
        self.main.replies = [("こんにちは、何をお手伝いしましょうか。", "stop")]
        r = solvers.answer("こんにちは", "auto", self.out)
        body = self.main.bodies()[-1]
        self.assertEqual(r["text"], "こんにちは、何をお手伝いしましょうか。")
        self.assertTrue(body["stream"])
        self.assertEqual((body["max_tokens"], body["temperature"], body["repeat_penalty"]), (1024, 0.3, 1.05))
        self.assertEqual(body["messages"], [{"role": "user", "content": "こんにちは"}])

    def test_server_command(self):
        with mock.patch.dict("os.environ", {"LOCALLLM_SERVER_BIN": "/opt/llama-server"}):
            cmd = server.server_cmd("main")
        self.assertEqual(cmd[0], "/opt/llama-server")
        self.assertIn("-c", cmd)
        self.assertEqual(cmd[cmd.index("-c") + 1], "8192")
        self.assertEqual(cmd[-4:], ["--reasoning", "off", "--cache-ram", "512"])


if __name__ == "__main__":
    unittest.main()
