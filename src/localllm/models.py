"""Download the two GGUF files from Hugging Face and check their sha256."""
import hashlib
import os
import subprocess
import sys

from . import config


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def setup():
    os.makedirs(config.MODELS_DIR, exist_ok=True)
    for m in config.MODELS.values():
        path = os.path.join(config.MODELS_DIR, m["file"])
        if not (os.path.exists(path) and os.path.getsize(path) == m["bytes"]):
            print(f"取得: {m['file']}（{m['bytes'] / 1e9:.3f} GB、{m['license']}）")
            subprocess.run(["curl", "-L", "--fail", "--retry", "4", "-C", "-", "-o", path, m["url"]], check=True)
        got = sha256_file(path)
        ok = got == m["sha256"]
        print(f"{m['file']}: sha256 {'一致' if ok else '不一致 ' + got}")
        if not ok:
            sys.exit("sha256 が違う。ファイルを消して setup をやり直す。")
    total = sum(m["bytes"] for m in config.MODELS.values()) / 1e9
    print(f"合計 {total:.3f} GB。準備完了。")
