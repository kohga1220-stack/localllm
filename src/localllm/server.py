"""Start, stop and talk to llama-server processes."""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request

from . import config


def server_bin():
    b = os.environ.get("LOCALLLM_SERVER_BIN") or shutil.which("llama-server")
    if not b:
        sys.exit("llama-server が見つからない。PATH に入れるか LOCALLLM_SERVER_BIN で場所を指定する。")
    return b


def pid_path(role):
    return os.path.join(config.RUN_DIR, f"{role}.pid")


def port(role):
    return config.MODELS[role]["port"]


def healthy(p, timeout=2):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{p}/health", timeout=timeout) as r:
            return json.load(r).get("status") == "ok"
    except Exception:  # noqa: BLE001
        return False


def server_cmd(role):
    m = config.MODELS[role]
    path = os.path.join(config.MODELS_DIR, m["file"])
    return [server_bin(), "-m", path, "--port", str(m["port"])] + config.COMMON_FLAGS + m["flags"]


def start(role, wait=180):
    m = config.MODELS[role]
    if healthy(m["port"]):
        return
    path = os.path.join(config.MODELS_DIR, m["file"])
    if not os.path.exists(path):
        sys.exit(f"{m['file']} がない。先に 'localllm setup' を打つ。")
    os.makedirs(config.RUN_DIR, exist_ok=True)
    log = open(os.path.join(config.RUN_DIR, f"{role}.log"), "ab")
    p = subprocess.Popen(server_cmd(role), stdout=log, stderr=log, start_new_session=True)
    with open(pid_path(role), "w") as f:
        f.write(str(p.pid))
    t0 = time.time()
    while time.time() - t0 < wait:
        if healthy(m["port"]):
            return
        if p.poll() is not None:
            sys.exit(f"{role} のサーバーが立たなかった。{config.RUN_DIR}/{role}.log を見る。")
        time.sleep(0.5)
    sys.exit(f"{role} のサーバーが {wait} 秒で立たなかった。")


def stop(role):
    pp = pid_path(role)
    if os.path.exists(pp):
        try:
            with open(pp) as f:
                os.kill(int(f.read().strip()), signal.SIGTERM)
        except (ProcessLookupError, ValueError):
            pass
        os.remove(pp)


def _post(p, path, body, timeout):
    req = urllib.request.Request(f"http://127.0.0.1:{p}{path}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def chat(role, messages, gen, port_=None, stream_to=None):
    """Chat completion with one of the GEN settings. With stream_to, the reply is written as it arrives."""
    p = port_ or port(role)
    body = {"messages": messages, "max_tokens": gen["max_tokens"], "temperature": gen["temperature"],
            "repeat_penalty": gen.get("repeat_penalty", 1.0), "stream": bool(stream_to)}
    t0 = time.time()
    with _post(p, "/v1/chat/completions", body, 1800) as r:
        if not stream_to:
            j = json.load(r)
            ch = j["choices"][0]
            return {"text": ch["message"].get("content") or "", "finish": ch.get("finish_reason"),
                    "tps": j.get("timings", {}).get("predicted_per_second"), "seconds": time.time() - t0}
        text, finish = [], None
        for line in r:
            line = line.decode().strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            ch = json.loads(line[5:])["choices"][0]
            piece = ch.get("delta", {}).get("content") or ""
            if piece:
                stream_to.write(piece)
                stream_to.flush()
                text.append(piece)
            finish = ch.get("finish_reason") or finish
        stream_to.write("\n")
        return {"text": "".join(text), "finish": finish, "tps": None, "seconds": time.time() - t0}


def chat_plain(p, messages, max_tokens, temperature=0.0, timeout=900):
    """The request used by the logic translator: no repeat penalty, prompt cache on (its few-shot prefix is reused)."""
    body = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature, "cache_prompt": True}
    t0 = time.time()
    with _post(p, "/v1/chat/completions", body, timeout) as r:
        d = json.load(r)
    c, tm = d["choices"][0], d.get("timings", {})
    return {"text": c["message"]["content"] or "", "finish": c.get("finish_reason"),
            "gen_tokens": d.get("usage", {}).get("completion_tokens"),
            "prompt_tokens": d.get("usage", {}).get("prompt_tokens"),
            "tps": tm.get("predicted_per_second"), "seconds": round(time.time() - t0, 3)}


def count_tokens(text, p=None):
    with _post(p or port("main"), "/tokenize", {"content": text}, 60) as r:
        return len(json.load(r)["tokens"])
