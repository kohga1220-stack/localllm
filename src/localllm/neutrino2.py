"""Optional backend: Neutrino-2 (Fermion Research) alone answers everything.

Choose it with `localllm --neutrino2 ...` or LOCALLLM_BACKEND=neutrino2. The model runs on its own runtime
(fermion-research), not on llama.cpp. Runtime, weights and caches live in <LOCALLLM_HOME>/neutrino2.

The server runs under macOS sandbox-exec: no network except localhost, no writes outside its own folder and
temporary folders, and no reads of common private folders.

The prompts and generation settings of the four pipelines are the measured ones (README.md, "Results").
"""
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request

from . import config, logic_v4
from .config import INSTR, JCQA_PROMPT, MATH_INSTR
from .extract import extract_choice, extract_math, fmt_num

ROOT = os.path.join(config.HOME, "neutrino2")
WEIGHTS = os.path.join(ROOT, "fermion_home", "models")
RUNTIME = "fermion-research==0.3.6"
PORT = 8099
FILES = [
    {"file": "neutrino-2-mac.weights", "bytes": 4841920896,
     "sha256": "08112f22b4d24b6e71f2ea0b5f7dc01f086deab90045c36d524f78ea3a92e1e2",
     "url": "https://huggingface.co/FermionResearch/Neutrino-2/resolve/5bb286147ee8dfae2b3698adc8e59b860d7d3030/"
            "neutrino-2-mac.weights"},
    {"file": "neutrino-2-draft-mac.weights", "bytes": 137539456,
     "sha256": "ccb03b2bb175fa30121ce34923b56ed00ccce7bde80ddc5e361528dde42e5cb7",
     "url": "https://huggingface.co/FermionResearch/Neutrino-2-Draft/resolve/main/neutrino-2-draft-mac.weights"},
]

MAX_TOKENS = 5120
GEN = dict(max_tokens=MAX_TOKENS, thinking_budget=4096, reasoning_effort="medium", temperature=0.6, top_p=0.95)
BUDGET = 16000  # chat memory, in estimated tokens; the context window is 32k

PRIVATE = [".ssh", ".aws", ".config", ".gnupg", ".netrc", ".claude", ".gemini", ".hermes", ".zsh_history", ".bash_history",
           "Library/CloudStorage", "Library/Keychains", "Library/Application Support", "Library/Mobile Documents",
           "Documents", "Desktop", "Downloads"]


# ---------------------------------------------------------------- server
def sandbox_profile():
    home = os.path.expanduser("~")
    deny = " ".join(f'(subpath "{home}/{d}")' for d in PRIVATE)
    return ('(version 1)(allow default)(deny network*)(allow network-bind (local ip "localhost:*"))'
            '(allow network-inbound (local ip "localhost:*"))(allow network-outbound (remote ip "localhost:*"))'
            f'(deny file-write*)(allow file-write* (subpath "{ROOT}") (subpath "/private/var/folders") '
            f'(subpath "/private/tmp") (subpath "/dev"))(deny file-read* {deny})(allow file-read* (subpath "{ROOT}"))')


def server_cmd():
    return ["/usr/bin/sandbox-exec", "-p", sandbox_profile(), f"{ROOT}/venv/bin/python", f"{ROOT}/venv/bin/fermion",
            "serve", "neutrino-2", "--port", str(PORT), "--ctx", "32k"]


def server_env():
    return {"PATH": f"{ROOT}/venv/bin:/usr/bin:/bin:/usr/sbin:/sbin", "HOME": f"{ROOT}/home",
            "FERMION_HOME": f"{ROOT}/fermion_home", "FERMION_MODEL_DIR": WEIGHTS, "FERMION_CACHE_DIR": f"{ROOT}/cache",
            "HF_HOME": f"{ROOT}/cache/hf", "HF_HUB_OFFLINE": "1", "LANG": "en_US.UTF-8", "NO_COLOR": "1",
            "PYTHONDONTWRITEBYTECODE": "1"}


def healthy(timeout=2):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/v1/models", timeout=timeout) as r:
            return "neutrino" in r.read().decode().lower()
    except OSError:
        return False


def pid_path():
    return os.path.join(config.RUN_DIR, "neutrino2.pid")


def running_pid():
    """The recorded pid, but only if that process really is our server (pids are reused)."""
    try:
        with open(pid_path()) as f:
            pid = int(f.read())
    except (OSError, ValueError):
        return None
    cmd = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True).stdout
    return pid if ROOT in cmd and "serve" in cmd else None


def start(role="main", wait=300):
    from . import server
    if healthy():
        return
    if any(server.healthy(m["port"]) for m in config.MODELS.values()):
        sys.exit("ほかのモデルのサーバーが動いている。メモリが足りなくなるので、先に 'localllm stop' で止める。")
    if not (os.path.exists(f"{ROOT}/venv/bin/fermion") and all(os.path.exists(os.path.join(WEIGHTS, f["file"])) for f in FILES)):
        sys.exit("Neutrino-2 がない。先に 'localllm --neutrino2 setup' を打つ。")
    for d in (config.RUN_DIR, f"{ROOT}/home", f"{ROOT}/cache"):
        os.makedirs(d, exist_ok=True)
    log_path = os.path.join(config.RUN_DIR, "neutrino2.log")
    with open(log_path, "wb") as log:
        p = subprocess.Popen(server_cmd(), env=server_env(), cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                             start_new_session=True)
    with open(pid_path(), "w") as f:
        f.write(str(p.pid))
    t0 = time.time()
    while time.time() - t0 < wait:
        if healthy():
            return
        if p.poll() is not None:
            sys.exit(f"サーバーが立たなかった。{log_path} を見る。")
        time.sleep(0.5)
    stop()
    sys.exit(f"サーバーが {wait} 秒で立たなかった。")


def stop():
    pid = running_pid()
    if pid:
        os.kill(pid, signal.SIGTERM)
        for _ in range(60):
            if running_pid() is None:
                break
            time.sleep(0.5)
        else:
            os.kill(pid, signal.SIGKILL)
    if os.path.exists(pid_path()):
        os.remove(pid_path())


def setup():
    from .models import sha256_file
    if sys.platform != "darwin":
        sys.exit("Neutrino-2 の方式は Apple Silicon の Mac だけで使える。")
    print("Neutrino-2 には Fermion Community License 1.1 が適用される（個人・非商用は無料。条件は原文を確かめること）。")
    os.makedirs(WEIGHTS, exist_ok=True)
    if not os.path.exists(f"{ROOT}/venv/bin/fermion"):
        subprocess.run([sys.executable, "-m", "venv", f"{ROOT}/venv"], check=True)
        subprocess.run([f"{ROOT}/venv/bin/python", "-m", "pip", "install", "--only-binary=:all:", RUNTIME], check=True)
    for m in FILES:
        path = os.path.join(WEIGHTS, m["file"])
        if not (os.path.exists(path) and os.path.getsize(path) == m["bytes"]):
            print(f"取得: {m['file']}（{m['bytes'] / 1e9:.3f} GB）")
            subprocess.run(["curl", "-L", "--fail", "--retry", "4", "-C", "-", "-o", path, m["url"]], check=True)
        if sha256_file(path) != m["sha256"]:
            sys.exit(f"{m['file']} の sha256 が違う。ファイルを消して setup をやり直す。")
        print(f"{m['file']}: sha256 一致")
    print("準備完了。")


# ---------------------------------------------------------------- requests
def looping(t):
    """The text ends in the same 8-200 characters six or more times (200+ characters in all; plain rules ignored)."""
    m = re.search(r"(.{8,200}?)\1{5,}$", t[-2400:], re.S)
    return bool(m) and len(m[0]) >= 200 and len(set(m[1])) >= 5


def ask(messages, stream_to=None):
    body = {"messages": messages, **GEN, "stream": bool(stream_to)}
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    if not stream_to:
        with urllib.request.urlopen(req, timeout=900) as r:
            j = json.load(r)
        ch = j["choices"][0]
        cut = j["usage"]["completion_tokens"] >= MAX_TOKENS
        return {"text": ch["message"].get("content") or "", "finish": "length" if cut else ch.get("finish_reason"),
                "tps": j.get("fermion_stats", {}).get("decode_tok_s"), "seconds": time.time() - t0}
    text, think, finish, shown = "", "", None, 0
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            for line in r:
                line = line.decode().strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                j = json.loads(line[5:])
                if j.get("error"):
                    raise RuntimeError(f"server error: {j['error']}")
                for ch in j.get("choices") or []:
                    d = ch.get("delta") or {}
                    think += d.get("reasoning_content") or ""
                    text += d.get("content") or ""
                    finish = ch.get("finish_reason") or finish
                if not text.strip():
                    text = ""
                stream_to.write(text[shown:])
                stream_to.flush()
                shown = len(text)
                if looping(text) or looping(think):
                    finish = "loop"
                    break
    except KeyboardInterrupt:
        finish = "interrupt"
    stream_to.write("\n")
    note = {"length": "長さの上限で切れた", "loop": "同じ文の繰り返しになったので止めた", "interrupt": "途中で止めた"}.get(finish)
    if note:
        stream_to.write(f"（{note}）\n")
    return {"text": text, "finish": finish, "tps": None, "seconds": time.time() - t0}


def count_tokens(text):
    """An estimate on the high side: one token per non-ASCII character, one per three ASCII characters."""
    a = sum(ord(ch) < 128 for ch in text)
    return a // 3 + (len(text) - a) + 1


def _user(s):
    return [{"role": "user", "content": s}]


def _thinking(out):
    out.write("（考えています…）\n")
    out.flush()


# ---------------------------------------------------------------- pipelines
def solve_math(q, out):
    _thinking(out)
    c = ask(_user(q + "\n\n" + MATH_INSTR))
    out.write(c["text"].strip() + "\n")
    ans = extract_math(c["text"])
    return {"answer": fmt_num(ans) if ans is not None else None, "steps": ["neutrino2:MATH"], "calls": [c]}


def solve_logic(q, out):
    """Translate to Python and search every ordering; when that gives no single answer, ask directly."""
    _thinking(out)
    c = ask(logic_v4.build_messages(q))
    calls, steps = [c], ["neutrino2:V4"]
    ans, diag = logic_v4.translate_and_solve(q, c["text"])
    if ans is None:
        c = ask(_user(q + "\n\n" + INSTR["LONG"]))
        calls.append(c)
        steps = ["neutrino2:V4(未決)", "neutrino2:LONG"]
        ans = extract_choice(c["text"])
    out.write(c["text"].strip() + "\n")
    return {"answer": f"({ans})" if ans else None, "steps": steps, "calls": calls, "v4_diag": diag}


def solve_choice(q, out):
    from .solvers import split_jp_choice
    _thinking(out)
    body, opts, labels = split_jp_choice(q)
    c = ask(_user(JCQA_PROMPT.format(q=body, opts=opts)))
    out.write(c["text"].strip() + "\n")
    ans = extract_choice(c["text"], letters="ABCDEFG"[:max(1, len(labels))])
    shown = labels["ABCDEFG".index(ans)] if ans and labels else None
    return {"answer": f"({shown})" if shown else None, "steps": ["neutrino2:CHOICE"], "calls": [c]}


def solve_chat(history, out):
    _thinking(out)
    c = ask(history, stream_to=out)
    return {"answer": None, "steps": ["neutrino2:CHAT"], "calls": [c], "text": c["text"]}
