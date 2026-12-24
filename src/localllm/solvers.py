"""The four pipelines and the single-question entry point."""
import re
import sys
import time
import unicodedata

from . import config, logic_v4, neutrino2, server
from .config import GEN, INSTR, JCQA_PROMPT, K2, MATH_INSTR
from .extract import extract_choice, extract_math, fmt_num
from .router import route


def solve_math(q, out):
    """S2: the main model alone, step by step, temperature 0."""
    c = server.chat("main", [{"role": "user", "content": q + "\n\n" + MATH_INSTR}], GEN["M_G"])
    out.write(c["text"].strip() + "\n")
    ans = extract_math(c["text"])
    return {"answer": fmt_num(ans) if ans is not None else None, "steps": ["main:S2"], "calls": [c]}


def solve_logic_k2(q, out, keep_think=False):
    calls, steps, ans = [], [], None
    started_think = False
    try:
        for role, instr, gk in K2:
            if role == "think":
                server.start("think")
                started_think = True
            c = server.chat(role, [{"role": "user", "content": q + "\n\n" + INSTR[instr]}], GEN[gk])
            calls.append(c)
            steps.append(f"{role}:{instr}")
            ans = extract_choice(c["text"])
            if c["finish"] != "length" and ans is not None:
                break
    finally:
        if started_think and not keep_think:
            server.stop("think")
    out.write(calls[-1]["text"].strip() + "\n")
    return {"answer": f"({ans})" if ans else None, "steps": steps, "calls": calls}


def solve_logic(q, out, keep_think=False):
    """v4 (translate to Python and search every ordering); when it gives no single answer, the K2 chain."""
    v = server.chat_plain(server.port("main"), logic_v4.build_messages(q), max_tokens=config.V4_MAX_TOKENS)
    v_ans, diag = logic_v4.translate_and_solve(q, v["text"])
    if v_ans is not None:
        out.write(v["text"].strip() + "\n")
        out.write("[v4: 条件を満たす並べ方が1通り、正しい選択肢が1つ]\n")
        return {"answer": f"({v_ans})", "steps": ["main:V4"], "calls": [v], "v4_diag": diag}
    r = solve_logic_k2(q, out, keep_think=keep_think)
    r["steps"] = ["main:V4(未決)"] + r["steps"]
    r["calls"] = [v] + r["calls"]
    r["v4_diag"] = diag
    return r


def split_jp_choice(q):
    """Split into the question and options, rewriting the options as '(A) text'. Returns the user's own labels."""
    body, labels, texts = [], [], []
    for ln in q.strip().splitlines():
        m = re.match(r"^\s*\(?([A-Ga-g1-7ア-オ])[).．.:：]\s*(.+)$", unicodedata.normalize("NFKC", ln))
        if m:
            labels.append(m.group(1))
            texts.append(m.group(2).strip())
        else:
            body.append(ln)
    opts = "\n".join(f"({'ABCDEFG'[i]}) {t}" for i, t in enumerate(texts))
    return "\n".join(body).strip(), opts, labels


def solve_choice(q, out):
    body, opts, labels = split_jp_choice(q)
    c = server.chat("main", [{"role": "user", "content": JCQA_PROMPT.format(q=body, opts=opts)}], GEN["JCQA"])
    out.write(c["text"].strip() + "\n")
    ans = extract_choice(c["text"], letters="ABCDEFG"[:max(1, len(labels))])
    shown = labels["ABCDEFG".index(ans)] if ans else None
    return {"answer": f"({shown})" if shown else None, "steps": ["main:JCQA"], "calls": [c]}


def solve_chat(history, out):
    c = server.chat("main", history, GEN["CHAT"], stream_to=out)
    return {"answer": None, "steps": ["main:CHAT"], "calls": [c], "text": c["text"]}


def answer(q, mode="auto", out=sys.stdout, history=None):
    mode = route(q) if mode == "auto" else mode
    n2 = config.BACKEND == "neutrino2"
    (neutrino2 if n2 else server).start("main")
    p = neutrino2 if n2 else sys.modules[__name__]
    t0 = time.time()
    if mode == "math":
        r = p.solve_math(q, out)
    elif mode == "logic":
        r = p.solve_logic(q, out)
    elif mode == "choice":
        r = p.solve_choice(q, out)
    else:
        r = p.solve_chat((history or []) + [{"role": "user", "content": q}], out)
    r["mode"], r["seconds"] = mode, round(time.time() - t0, 2)
    if r.get("answer") is not None:
        out.write(f"\n答え: {r['answer']}\n")
    out.write(f"[{mode} / {' → '.join(r['steps'])} / {r['seconds']} 秒]\n")
    return r
