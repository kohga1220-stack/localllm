"""Pull the final answer out of a model reply."""
import re
import unicodedata

NUM_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def norm_num(s):
    if s is None:
        return None
    try:
        return float(s.replace(",", "").replace("$", "").strip())
    except ValueError:
        return None


def extract_math(text):
    if not text:
        return None
    t = unicodedata.normalize("NFKC", text)
    for pat in [r"Answer\s*[:：]\s*\$?\s*(-?\d[\d,]*(?:\.\d+)?)", r"答え\s*[:：]\s*(-?\d[\d,]*(?:\.\d+)?)",
                r"####\s*(-?\d[\d,]*(?:\.\d+)?)", r"\\boxed\{\s*(-?\d[\d,]*(?:\.\d+)?)\s*\}"]:
        m = re.findall(pat, t, flags=re.I)
        if m:
            return norm_num(m[-1])
    nums = NUM_RE.findall(t)
    return norm_num(nums[-1]) if nums else None


def extract_choice(text, letters="ABCDEFG"):
    if not text:
        return None
    t = unicodedata.normalize("NFKC", text)
    m = re.findall(r"Answer\s*[:：]\s*\(?([%s])\)?" % letters, t, flags=re.I)
    if m:
        return m[-1].upper()
    m = re.findall(r"\(([%s])\)" % letters, t)
    return m[-1] if m else None


def fmt_num(x):
    return str(int(x)) if x is not None and float(x).is_integer() else str(x)
