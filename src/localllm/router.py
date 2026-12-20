"""Decide which pipeline answers a question.

The routing rules themselves were not benchmarked. When they guess wrong, pick the pipeline with
/math, /logic, /choice or /chat in the interactive mode, or --mode on the command line.
"""
import re
import unicodedata

from .extract import NUM_RE

_CHOICE_LINE = re.compile(r"^\s*\(?([A-Ga-g1-7ア-オ])[).．.:：]\s*\S", re.M)


def route(text):
    t = unicodedata.normalize("NFKC", text)
    n_choice = len(_CHOICE_LINE.findall(t))
    has_options = n_choice >= 2 or re.search(r"\bOptions\s*:", t) is not None
    jp = re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", t) is not None
    if has_options:
        if re.search(r"\b(left|right|before|after|older|newer|above|below|first|last|cheapest|"
                     r"expensive|ahead|behind|order)\b", t, re.I) and not jp:
            return "logic"
        return "choice" if jp else "logic"
    nums = len(NUM_RE.findall(t))
    if nums >= 2 and re.search(r"(how many|how much|what is the total|in total|いくつ|何個|何人|何円|何本|"
                               r"何分|何時間|合計|全部で|残り|いくら|計算)", t, re.I):
        return "math"
    return "chat"
