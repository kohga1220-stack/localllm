"""Models, server flags, prompts and generation settings.

These values are the ones that were measured (README.md, "Results"). Changing any of them means the published
numbers no longer apply.
"""
import os

HOME = os.path.expanduser(os.environ.get("LOCALLLM_HOME", "~/.llm-local"))
MODELS_DIR = os.path.join(HOME, "models")
RUN_DIR = os.path.join(HOME, "run")
BACKEND = os.environ.get("LOCALLLM_BACKEND", "llama")  # "llama" (the two models below) or "neutrino2"

MODELS = {
    # Main model: answers everything except the first try of the logic fallback chain.
    "main": {"file": "LFM2-8B-A1B-Q4_K_M.gguf", "port": 8096, "bytes": 5044779712,
             "sha256": "d2185b22630fc68043dac7182f12e86e5ad14990229a90b6c9ad3f4421ddaf82",
             "url": "https://huggingface.co/LiquidAI/LFM2-8B-A1B-GGUF/resolve/main/LFM2-8B-A1B-Q4_K_M.gguf",
             "license": "LFM Open License v1.0",
             # --cache-ram 512: llama-server keeps at most 512 MiB of past prompts in RAM (default 8192 MiB).
             "flags": ["--reasoning", "off", "--cache-ram", "512"]},
    # Thinker: started only when a logic question falls back to the K2 chain, and stopped after it answers.
    "think": {"file": "Qwen3.5-0.8B-Q6_K.gguf", "port": 8097, "bytes": 639029504,
              "sha256": "8408c5c222111cec253682b49eece2a02ed641ded68490001ec4ee160e71098e",
              "url": "https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/resolve/main/Qwen3.5-0.8B-Q6_K.gguf",
              "license": "Apache-2.0",
              "flags": ["--reasoning", "on", "--reasoning-format", "deepseek", "--reasoning-budget", "768",
                        "--cache-ram", "0"]},
}

CTX = 8192
COMMON_FLAGS = ["--gpu-layers", "99", "--parallel", "1", "-c", str(CTX), "-ctk", "q8_0", "-ctv", "q8_0",
                "--flash-attn", "on", "--jinja"]

GEN = {
    "L1": dict(role="main", max_tokens=2048, temperature=0.0, repeat_penalty=1.05),
    "L3_THINK": dict(role="think", max_tokens=1400, temperature=0.0, repeat_penalty=1.0),
    "L3_FB": dict(role="main", max_tokens=2048, temperature=0.0, repeat_penalty=1.03),
    "M_G": dict(role="main", max_tokens=768, temperature=0.0, repeat_penalty=1.05),
    "JCQA": dict(role="main", max_tokens=32, temperature=0.0, repeat_penalty=1.0),
    "CHAT": dict(role="main", max_tokens=1024, temperature=0.3, repeat_penalty=1.05),
}

INSTR = {
    "LONG": "Think step by step. Then write the final answer on the last line exactly in the form 'Answer: (X)'.",
    "B1": ("Solve this briefly. Use at most 8 short lines of reasoning. Do not restart, re-check, or "
           "reconsider earlier steps. Then write the final answer on the last line exactly in the form "
           "'Answer: (X)'."),
}
# K2: thinker with the long instruction -> main model with the long instruction -> main model, brief instruction.
# The chain stops at the first reply that is not cut off and contains an answer.
K2 = [("think", "LONG", "L3_THINK"), ("main", "LONG", "L3_FB"), ("main", "B1", "L1")]

MATH_INSTR = "Solve step by step. Then write the final answer on the last line exactly in the form 'Answer: <number>'."
JCQA_PROMPT = ("次の質問に、選択肢から最も適切なものを1つ選んで答えよ。\n\n質問: {q}\n選択肢:\n{opts}\n\n"
               "選んだ記号だけを、'Answer: (X)' の形で1行で書け。")

V4_MAX_TOKENS = 900

# Chat memory: keep as many past turns as fit in CTX - reply limit - margin, counted in main-model tokens.
REPLY_MAX = GEN["CHAT"]["max_tokens"]
MARGIN = 128
BUDGET = CTX - REPLY_MAX - MARGIN  # 7040
PER_MSG_OVERHEAD = 8
