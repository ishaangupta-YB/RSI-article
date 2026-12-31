
"""Version 2: deterministic handlers (hex shifts, Caesar, alternating binary, etc.),
expression-extraction route so the weak model never does arithmetic itself,
model-written programs with a repair pass, direct-answer fallback."""

import re
import ast

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull Python code out of a reply: fenced blocks first, else whole reply."""
    parts = reply.split(FENCE + "python")[1:]
    cands = [p.split(FENCE, 1)[0] for p in parts]
    if not cands:
        cands = [reply.split(FENCE + "python")[-1]]
    for c in cands:
        try:
            compile(c, "prog.py", "exec")
            if "print" in c:
                return c
        except (SyntaxError, ValueError):
            continue
    try:
        compile(reply, "prog.py", "exec")
        if "print" in reply:
            return reply
    except (SyntaxError, ValueError):
        pass
    return None


# ---------------------------------------------------------------- heuristics

FREQ = {'a': 8.17, 'b': 1.49, 'c': 2.78, 'd': 4.25, 'e': 12.70, 'f': 2.23,
        'g': 2.02, 'h': 6.09, 'i': 6.97, 'j': 0.15, 'k': 0.77, 'l': 4.03,
        'm': 2.41, 'n': 6.75, 'o': 7.51, 'p': 1.93, 'q': 0.10, 'r': 5.99,
        's': 6.33, 't': 9.06, 'u': 2.76, 'v': 0.98, 'w': 2.36, 'x': 0.15,
        'y': 1.97, 'z': 0.07}

COMMON_WORDS = set(("the a an and or of to in is it that for on with as at be this are was were "
                    "have has had not but they we you he she his her its by from which one all "
                    "will there their so said if do no yes me my our us them then than when what "
                    "who how why where can may must should would could about into over under out "
                    "up down new now old get got make made take took see seen know known").split())


def hex_task(task):
    """Evaluate an expression of hex numbers / bit shifts; reply in hex."""
    if not re.search(r"\bhex", task, re.I) and "0x" not in task:
        return None
    runs = re.findall(r"[0-9a-fA-FxX()<>\s+\-*&|^~%]+", task)
    runs = [r for r in runs if "0x" in r and re.search(r"[<>&|^+\-*/%]", r)]
    if not runs:
        return None
    expr = max(runs, key=len).strip()
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if not isinstance(val, int):
        return None
    return hex(val)


def caesar_task(task):
    """Brute-force Caesar shifts, pick the most English-looking plaintext."""
    if not re.search(r"caesar", task, re.I):
        return None
    cands = re.findall(r"[A-Z][A-Z\s]+[A-Z]", task)
    if not cands:
        return None
    ct = max(cands, key=len)

    def score(text):
        words = re.findall(r"[A-Z]+", text)
        w = sum(10 for t in words if t.lower() in COMMON_WORDS)
        letters = [c.lower() for c in text if c.isalpha()]
        n = len(letters)
        chi = 0.0
        for L, f in FREQ.items():
            exp = n * f / 100.0
            obs = letters.count(L)
            chi += (obs - exp) ** 2 / max(exp, 0.5)
        return w - chi

    best, best_s = None, None
    for shift in range(26):
        dec = "".join(chr((ord(c) - 65 - shift) % 26 + 65) if c.isalpha() else c for c in ct)
        s = score(dec)
        if best_s is None or s > best_s:
            best_s, best = s, dec
    return best


def alternating_task(task):
    """Min swaps to make a binary string alternating (any two positions swappable)."""
    if "alternat" not in task.lower():
        return None
    cands = re.findall(r"[01]{8,}", task)
    if not cands:
        return None
    s = max(cands, key=len)
    n = len(s)
    ones = s.count("1")
    best = None
    for start in ("0", "1"):
        need = sum(1 for i in range(n) if (i % 2 == 0) == (start == "0"))
        if ones != need:
            continue
        mism = sum(1 for i in range(n) if s[i] != (start if i % 2 == 0 else "1" if start == "0" else "0"))
        cost = mism // 2
        best = cost if best is None else min(best, cost)
    return str(best) if best is not None else "-1"


def heuristic(task):
    """Cheap deterministic answers for common task shapes."""
    t = task.strip()
    m = re.search(r"[Rr]everse this list of words\s*:\s*(.+)", t, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? appear in the text\s*:\s*["\'](.*?)["\']', t, re.S)
    if m:
        return str(m.group(2).count(m.group(1)))
    m = re.search(r'[Hh]ow many words are (?:there )?in .{0,40}?\s*:\s*["\'](.*?)["\']', t, re.S)
    if m:
        return str(len(m.group(1).split()))
    m = re.search(r"[Ss]ort (?:these |the )?words[^:]*:\s*(.+)", t, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(sorted(words, key=str.lower))
    if "0x" not in t:
        m = re.search(r"([\d]+\s*(?:[+\-*/^().\s]*\d+)+)", t)
        if m and re.search(r"[+\-*/^]", m.group(1)):
            expr = m.group(1).replace("^", "**")
            try:
                val = eval(expr, {"__builtins__": {}}, {})
                if isinstance(val, float) and val.is_integer():
                    val = int(val)
                return str(val)
            except Exception:
                pass
    return None


# ------------------------------------------------- expression-extraction route

ALLOWED_FUNCS = {"abs", "round", "min", "max", "sum", "int", "float", "len"}
ALLOWED_NODES = (ast.Expression, ast.Load, ast.Constant, ast.BinOp, ast.UnaryOp,
                 ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
                 ast.USub, ast.UAdd, ast.Tuple, ast.Call, ast.Name, ast.keyword)


def check_expr(expr):
    """Return expr if it is a safe numeric expression, else None."""
    expr = expr.strip().rstrip(";").strip()
    try:
        tree = ast.parse(expr, mode="eval")
    except Exception:
        return None
    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED_NODES):
            return None
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float)):
            return None
        if isinstance(node, ast.Name) and node.id not in ALLOWED_FUNCS:
            return None
        if isinstance(node, ast.Call):
            if not (isinstance(node.func, ast.Name) and node.func.id in ALLOWED_FUNCS):
                return None
    return expr


EXPR_PROMPT = (
    "Read the task below and write ONE Python expression that computes the final numeric answer. "
    "Hard-code every number from the task into the expression. Do not do any arithmetic in your "
    "head — just translate the relationships into the expression. Reply with ONLY the expression, "
    "nothing else: no words, no equals sign, no code block.\n\nTASK: "
)


def clean_num(out):
    out = out.strip()
    if re.fullmatch(r"-?\d+\.\d+", out):
        f = float(out)
        if f.is_integer():
            return str(int(f))
    return out


# ------------------------------------------------------------- program route

CODEGEN = (
    "Write a short Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly in the format the task requests, "
    "including prefixes like 0x, signs, units or letter case if asked for), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code any data from the task into the program.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out:
        return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return "\n".join(lines) if len(lines) == 1 else lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) deterministic handlers
    for fn in (hex_task, caesar_task, alternating_task):
        try:
            r = fn(task)
            if r is not None:
                return r
        except Exception:
            pass
    try:
        h = heuristic(task)
        if h is not None:
            return h
    except Exception:
        pass

    calls = 0
    # 2) for numeric word problems: extract an expression, evaluate it in Python
    looks_numeric = bool(re.search(r"how many|how much|total|calculate|compute|cost|earn|"
                                   "spend|left|more money|fewer|per hour|sum|difference|product",
                                   task, re.I)) and bool(re.search(r"\d", task))
    if looks_numeric:
        raw = env.small(EXPR_PROMPT + task, temperature=0.0, max_tokens=200,
                        system="You convert word problems into Python expressions.")
        calls += 1
        expr = check_expr(raw)
        if expr:
            code = "print(eval(" + repr(expr) + ", {'__builtins__': {}}))"
            ans = run_program(env, code)
            if ans is not None:
                return clean_num(ans)

    # 3) ask the small model to write a program, run it
    code = extract_code(env.small(CODEGEN + task, temperature=0.0, max_tokens=400,
                                  system="You are an expert Python programmer."))
    calls += 1
    if code:
        ans = run_program(env, code)
        if ans is not None:
            return ans
        if calls < 3:
            r = env.python(code)
            err = (r.get("stderr") or "program produced no output")[:300]
            code2 = extract_code(env.small(CODEGEN + task + "\n\nYour previous program was:\n" + code +
                                           "\n\nIt failed like this: " + err +
                                           "\n\nWrite a corrected program.", temperature=0.0, max_tokens=400))
            calls += 1
            if code2:
                ans = run_program(env, code2)
                if ans is not None:
                    return ans

    # 4) fall back to answering directly
    if calls < 3:
        return env.small(task + "\n\nReply with only the final answer, nothing else.",
                         temperature=0.0, max_tokens=250).strip()
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Useful principles: the small model is bad at arithmetic and spelling but decent at short Python programs, so never let it "
        "compute numbers itself — extract expressions or programs and run them with env.python. Add cheap deterministic handlers "
        "for recurring task shapes (ciphers, bit expressions, string algorithms), but keep them tightly gated so they never fire "
        "on unrelated tasks.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
