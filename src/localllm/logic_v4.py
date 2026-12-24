"""Ordering puzzles: let the model translate, let Python solve.

The main model does not solve the puzzle. It rewrites every statement and every option as a Python boolean
expression over pos["item"] (0 = one end of the order, n - 1 = the other end). Python then tries every ordering.
An answer is returned only when exactly one ordering satisfies all statements and exactly one option is true
in it; otherwise None is returned and the caller falls back to the K2 chain.

The expressions are checked with the ast module before evaluation: only pos["..."], n, integers, comparisons,
and/or/not, + and -, and abs() are allowed. No other code from the model is run.

This only applies to puzzles laid out like BIG-Bench Hard logical_deduction: sentences, then a line "Options:",
then lines "(A) ...". Any other layout makes the translation fail to parse, and the K2 chain answers.
"""
import ast
import itertools
import re

LETTERS = "ABCDEFG"

_PRE = re.compile(r"^The following paragraphs each describe a set of \w+ objects arranged in a fixed order\. "
                  r"The statements are logically consistent within each paragraph\.\s*")


def strip_preamble(q):
    return _PRE.sub("", q)


def split_question(question):
    """Split a puzzle into (list of sentences, {letter: option text})."""
    body, _, opts = strip_preamble(question).partition("\nOptions:")
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", body.strip()) if s.strip()]
    options = {}
    for line in opts.strip().splitlines():
        m = re.match(r"^\(([A-G])\)\s*(.+)$", line.strip())
        if m:
            options[m.group(1)] = m.group(2).strip()
    return sents, options


def render_user(question):
    sents, options = split_question(question)
    out = ["Statements:"] + [f"S{i}. {s}" for i, s in enumerate(sents, 1)]
    out += ["Options:"] + [f"{k}. {v}" for k, v in options.items()]
    return "\n".join(out), len(sents), list(options)


FEWSHOT = [
    # Written for this project; not taken from BIG-Bench or BBH.
    ("Five runners finished a race: Mia, Omar, Lena, Raj, and Tess. Omar finished ahead of Lena. "
     "Tess finished last. Mia finished second. Raj finished behind Lena.\nOptions:\n"
     "(A) Omar finished first\n(B) Lena finished first\n(C) Raj finished second\n"
     "(D) Tess finished third\n(E) Mia finished first",
     'items = ["Mia", "Omar", "Lena", "Raj", "Tess"]\n'
     "# pos[x] = 0 means finished first, pos[x] = n - 1 means finished last\n"
     "# S1: Five runners finished a race: Mia, Omar, Lena, Raj, and Tess.\nS1 = True\n"
     "# S2: Omar finished ahead of Lena.\nS2 = pos[\"Omar\"] < pos[\"Lena\"]\n"
     "# S3: Tess finished last.\nS3 = pos[\"Tess\"] == n - 1\n"
     "# S4: Mia finished second.\nS4 = pos[\"Mia\"] == 1\n"
     "# S5: Raj finished behind Lena.\nS5 = pos[\"Raj\"] > pos[\"Lena\"]\n"
     "# A: Omar finished first\nA = pos[\"Omar\"] == 0\n"
     "# B: Lena finished first\nB = pos[\"Lena\"] == 0\n"
     "# C: Raj finished second\nC = pos[\"Raj\"] == 1\n"
     "# D: Tess finished third\nD = pos[\"Tess\"] == 2\n"
     "# E: Mia finished first\nE = pos[\"Mia\"] == 0", "A"),
    ("Four jars of different ages sit on a shelf: honey, jam, salt, and rice. The jam is newer than the salt. "
     "The honey is the oldest. The rice is the second-newest.\nOptions:\n"
     "(A) The honey is the newest\n(B) The jam is the newest\n(C) The salt is the newest\n"
     "(D) The rice is the oldest",
     'items = ["honey", "jam", "salt", "rice"]\n'
     "# pos[x] = 0 means oldest, pos[x] = n - 1 means newest\n"
     "# S1: Four jars of different ages sit on a shelf: honey, jam, salt, and rice.\nS1 = True\n"
     "# S2: The jam is newer than the salt.\nS2 = pos[\"jam\"] > pos[\"salt\"]\n"
     "# S3: The honey is the oldest.\nS3 = pos[\"honey\"] == 0\n"
     "# S4: The rice is the second-newest.\nS4 = pos[\"rice\"] == n - 2\n"
     "# A: The honey is the newest\nA = pos[\"honey\"] == n - 1\n"
     "# B: The jam is the newest\nB = pos[\"jam\"] == n - 1\n"
     "# C: The salt is the newest\nC = pos[\"salt\"] == n - 1\n"
     "# D: The rice is the oldest\nD = pos[\"rice\"] == 0", "B"),
    ("Three lamps stand in a row: a red lamp, a gray lamp, and a teal lamp. The teal lamp is to the right of "
     "the red lamp. The gray lamp is the leftmost.\nOptions:\n"
     "(A) The red lamp is the second from the right\n(B) The gray lamp is the rightmost\n"
     "(C) The teal lamp is the second from the left",
     'items = ["red lamp", "gray lamp", "teal lamp"]\n'
     "# pos[x] = 0 means leftmost, pos[x] = n - 1 means rightmost\n"
     "# S1: Three lamps stand in a row: a red lamp, a gray lamp, and a teal lamp.\nS1 = True\n"
     "# S2: The teal lamp is to the right of the red lamp.\nS2 = pos[\"teal lamp\"] > pos[\"red lamp\"]\n"
     "# S3: The gray lamp is the leftmost.\nS3 = pos[\"gray lamp\"] == 0\n"
     "# A: The red lamp is the second from the right\nA = pos[\"red lamp\"] == n - 2\n"
     "# B: The gray lamp is the rightmost\nB = pos[\"gray lamp\"] == n - 1\n"
     "# C: The teal lamp is the second from the left\nC = pos[\"teal lamp\"] == 1", "A"),
]

SYSTEM = (
    "You translate an ordering puzzle into Python boolean expressions. Do NOT solve the puzzle.\n"
    "Write: the items list, one comment line saying what pos = 0 and pos = n - 1 mean, then for every statement "
    "S1, S2, ... and every option, a comment that copies it followed by one line 'NAME = <expression>'.\n"
    "Expressions may only use pos[\"item\"], n, integers, == != < > <= >=, and, or, not, + and -.\n"
    "pos counts from 0. The k-th from the start is pos == k - 1. The k-th from the end is pos == n - k.\n"
    "Use the same meaning of pos for every line. Write nothing else."
)


def build_messages(question):
    msgs = [{"role": "system", "content": SYSTEM}]
    for q, a, _ in FEWSHOT:
        msgs += [{"role": "user", "content": render_user(q)[0]}, {"role": "assistant", "content": a}]
    msgs.append({"role": "user", "content": render_user(question)[0]})
    return msgs


# ---------------------------------------------------------------- checking and evaluating the expressions
_OK = (ast.Expression, ast.Compare, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.USub,
       ast.BinOp, ast.Add, ast.Sub, ast.Subscript, ast.Name, ast.Load, ast.Constant,
       ast.Eq, ast.NotEq, ast.Lt, ast.Gt, ast.LtE, ast.GtE, ast.Call)


def norm(s):
    s = s.strip().lower()
    s = re.sub(r"^(the|a|an)\s+", "", s)
    return re.sub(r"\s+", " ", s)


def compile_expr(src, items):
    tree = ast.parse(src.strip(), mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _OK):
            raise ValueError(f"disallowed syntax: {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id not in ("pos", "n", "abs", "True", "False"):
            raise ValueError(f"disallowed name: {node.id}")
        if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id == "abs"):
            raise ValueError("call other than abs()")
        if isinstance(node, ast.Subscript):
            if not (isinstance(node.value, ast.Name) and node.value.id == "pos"
                    and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str)):
                raise ValueError('subscript other than pos["..."]')
            key = norm(node.slice.value)
            cand = [it for it in items if it == key] or [it for it in items if key in it or it in key]
            if len(cand) != 1:
                raise ValueError(f"name not in items: {node.slice.value!r}")
            node.slice.value = cand[0]
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, str, bool)):
            raise ValueError("disallowed constant")
    return compile(tree, "<expr>", "eval")


def parse(text, n_sents, letters):
    items, s_lines, o_lines = None, {}, {}
    for raw in text.splitlines():
        line = raw.strip().strip("`").strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^items\s*=\s*(\[.*\])\s*$", line)
        if m:
            items = [norm(x) for x in ast.literal_eval(m.group(1))]
            continue
        m = re.match(r"^(S\d+|[A-G])\s*=\s*(.+?)\s*(#.*)?$", line)
        if m:
            key, expr = m.group(1), m.group(2)
            (s_lines if key.startswith("S") and key[1:].isdigit() else o_lines).setdefault(key, expr)
    if not items or len(set(items)) != len(items):
        raise ValueError("items missing or duplicated")
    if len(items) > 9:
        raise ValueError("too many items to try every ordering")
    if sorted(int(k[1:]) for k in s_lines) != list(range(1, n_sents + 1)):
        raise ValueError(f"statement lines do not match ({sorted(s_lines)} / {n_sents} sentences)")
    if sorted(o_lines) != sorted(letters):
        raise ValueError(f"option lines do not match ({sorted(o_lines)})")
    facts = [compile_expr(v, items) for v in s_lines.values()]
    opts = {k: compile_expr(v, items) for k, v in o_lines.items()}
    return items, facts, opts


def solve(items, facts, options):
    n, sols = len(items), []
    for perm in itertools.permutations(range(n)):
        env = {"pos": {it: perm[i] for i, it in enumerate(items)}, "n": n, "abs": abs, "__builtins__": {}}
        try:
            if all(eval(f, env) for f in facts):  # noqa: S307  expressions were checked by compile_expr
                sols.append(env)
        except Exception as e:  # noqa: BLE001
            return None, {"error": f"evaluation failed: {e}"}
        if len(sols) > 50:
            break
    d = {"n_solutions": len(sols), "n_facts": len(facts)}
    if len(sols) != 1:
        return None, d
    true = [k for k, o in options.items() if eval(o, sols[0])]  # noqa: S307
    d["true_options"] = true
    return (true[0] if len(true) == 1 else None), d


def translate_and_solve(question, text):
    _, n_sents, letters = render_user(question)
    try:
        items, facts, opts = parse(text, n_sents, letters)
    except (ValueError, SyntaxError, AttributeError, TypeError) as e:  # e.g. "items = [...]"
        return None, {"error": str(e)[:120]}
    return solve(items, facts, opts)
