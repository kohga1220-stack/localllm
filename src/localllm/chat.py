"""Interactive mode. Chat turns are remembered until they no longer fit in the context window."""
import re
import sys

from . import config, neutrino2, server, solvers
from .router import route

HELP = ("ローカルLLM（/math /logic /choice /chat で種類を指定、/reset で会話を消す、"
        "/mem で記憶の量、/quit で終わり）\n")


def trim(history, new_tokens, budget=config.BUDGET):
    """history is [(message, tokens), ...]. Drop the oldest turns (two messages at a time) until the new question
    fits in budget. Returns (kept history, number of turns dropped)."""
    h = list(history)
    dropped = 0
    while h and sum(t for _, t in h) + new_tokens > budget:
        h = h[2:] if len(h) >= 2 else []
        dropped += 1
    return h, dropped


def repl(counter=None, inp=None, out=None):
    backend = neutrino2 if config.BACKEND == "neutrino2" else server
    budget = neutrino2.BUDGET if backend is neutrino2 else config.BUDGET
    counter = counter or backend.count_tokens
    inp = inp or (lambda p: input(p))
    out = out or sys.stdout
    out.write(HELP)
    history, mode = [], "auto"
    while True:
        try:
            q = inp("> ").strip()
        except (EOFError, KeyboardInterrupt):
            out.write("\n")
            break
        if not q:
            continue
        if q in ("/quit", "/exit"):
            break
        if q == "/reset":
            history = []
            out.write("会話を消した。\n")
            continue
        if q == "/mem":
            used = sum(t for _, t in history)
            out.write(f"覚えている会話: {len(history) // 2} 往復、{used} / {budget} トークン\n")
            continue
        m = re.match(r"^/(math|logic|choice|chat|auto)\s*(.*)$", q, re.S)
        if m:
            mode = m.group(1)
            q = m.group(2).strip()
            if not q:
                out.write(f"種類: {mode}\n")
                continue
        kind = route(q) if mode == "auto" else mode
        if kind != "chat":
            solvers.answer(q, mode, out=out)  # math, logic and choice questions are not kept in the history
            continue
        backend.start("main")
        q_tok = counter(q) + config.PER_MSG_OVERHEAD
        if q_tok > budget:
            out.write(f"質問が長すぎる（{q_tok} トークン、上限 {budget}）。短くして送り直す。\n")
            continue
        history, dropped = trim(history, q_tok, budget)
        if dropped:
            out.write(f"（古い会話を {dropped} 往復分忘れた）\n")
        r = solvers.answer(q, "chat", out=out, history=[msg for msg, _ in history])
        a_tok = counter(r["text"]) + config.PER_MSG_OVERHEAD
        history += [({"role": "user", "content": q}, q_tok), ({"role": "assistant", "content": r["text"]}, a_tok)]
