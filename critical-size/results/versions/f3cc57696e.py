
"""Version 2: expanded deterministic handlers (base conversion, min swaps, probability),
better code extraction, and model-written programs with repair + direct fallback."""

import re
from fractions import Fraction
from math import comb

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def extract_code(reply):
    """Pull Python code out of a reply: fenced blocks first, else whole reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", reply, re.S)
    cands = list(blocks)
    # also try splitting on bare fences
    parts = reply.split(FENCE)[1::2] if FENCE in reply else []
    cands += parts
    cands.append(reply)
    for c in cands:
        c = c.strip()
        try:
            compile(c, "prog.py", "exec")
            if "print" in c: return c
        except (SyntaxError, ValueError):
            continue
    return None


def to_base(n, b):
    if n == 0: return "0"
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(digs[n % b]); n //= b
    return ("-" if neg else "") + "".join(reversed(out))


def min_swaps_alternating(s):
    zeros, ones = s.count("0"), s.count("1")
    if abs(zeros - ones) > 1: return -1
    n = len(s)
    def cost(start):
        target = ("0" if i % 2 == 0 else "1") if start == "0" else ("1" if i % 2 == 0 else "0")
        return None
    def cost_for(start_char):
        c = 0
        for i, ch in enumerate(s):
            want = start_char if i % 2 == 0 else ("1" if start_char == "0" else "0")
            if ch != want: c += 1
        return c // 2
    if zeros == ones:
        return min(cost_for("0"), cost_for("1"))
    return cost_for("0" if zeros > ones else "1")


def prob_heads(n, k, at_least=True):
    if at_least:
        num = sum(comb(n, i) for i in range(k))
        return Fraction(2 ** n - num, 2 ** n)
    return Fraction(comb(n, k), 2 ** n)


def fmt_frac(fr):
    """Format a Fraction exactly as a decimal if possible."""
    num, den = fr.numerator, fr.denominator
    # exact decimal expansion exists iff den is 2^a * 5^b
    d, dd = num, den
    while dd % 2 == 0: dd //= 2
    while dd % 5 == 0: dd //= 5
    if dd == 1:
        # compute exact decimal digits
        from decimal import Decimal, getcontext
        getcontext().prec = max(30, len(str(den)))
        val = Decimal(num) / Decimal(den)
        s = format(val, "f")
        if "." in s: s = s.rstrip("0").rstrip(".")
        return s or "0"
    return str(float(fr))


def heuristic(task):
    t = task.strip()
    # Reverse a comma-separated list of words
    m = re.search(r"[Rr]everse (?:this |the )?list of words\s*:\s*(.+)", t, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))
    # Count occurrences of a letter in a text
    m = re.search(r'[Hh]ow many times does the letter ["\']?([A-Za-z])["\']? (?:appear|occur) in (?:the )?text\s*:\s*["\'](.*?)["\']', t, re.S)
    if m:
        letter, text = m.group(1), m.group(2)
        return str(text.count(letter) + text.count(letter.upper()) if letter.islower() else text.count(letter))
    # Base conversion
    m = re.search(r"base[- ](\d+)\s*(?:number\s+)?([0-9a-zA-Z]+)\s*to\s*base[- ](\d+)", t, re.I)
    if m:
        try:
            fb = int(m.group(1)); x = m.group(2); tb = int(m.group(3))
            n = int(x, fb)
            return to_base(n, tb)
        except Exception:
            pass
    m = re.search(r"[Cc]onvert\s+([0-9a-zA-Z]+)\s+from\s+base\s*(\d+)\s+to\s+base\s*(\d+)", t)
    if m:
        try:
            n = int(m.group(1), int(m.group(2)))
            return to_base(n, int(m.group(3)))
        except Exception:
            pass
    # Minimum swaps to make binary string alternating
    m = re.search(r"alternating[:\s].*?([01]{4,})", t, re.S)
    if m and "swap" in t.lower():
        return str(min_swaps_alternating(m.group(1)))
    # Probability of k / at-least-k heads in n fair coin flips
    m = re.search(r"probability of getting\s+(?:at least\s+)?(\d+)\s+heads?\s+in\s+(\d+)\s+fair coin flips", t, re.I)
    if m:
        k, n = int(m.group(1)), int(m.group(2))
        at_least = "at least" in t[m.start():m.end()].lower() or "at least" in t.lower()
        return fmt_frac(prob_heads(n, k, at_least))
    # Pure arithmetic expression
    m = re.search(r"(\d+(?:\.\d+)?\s*(?:[+\-*/^%().]\s*(?:\d+(?:\.\d+)?)\s*)+)", t)
    if m and re.search(r"[+\-*/^%]", m.group(1)):
        expr = m.group(1).replace("^", "**")
        try:
            val = eval(expr, {"__builtins__": {}}, {})
            if isinstance(val, float) and val.is_integer(): val = int(val)
            return str(val)
        except Exception:
            pass
    return None


CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly as it should be written), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code any data from the task into the program. If the task asks a yes/no or multiple-choice "
    "question, print just the answer word/letter.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines: return None
    return lines[-1].strip() if len(lines) > 1 else lines[0].strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) deterministic handlers
    h = heuristic(task)
    if h is not None: return h

    # 2) ask the small model to write a program, run it
    code = extract_code(env.small(CODEGEN + task, temperature=0.0, max_tokens=400,
                                  system="You are an expert Python programmer."))
    if code:
        ans = run_program(env, code)
        if ans is not None:
            return ans.strip("\"' .")
        # 3) one repair attempt with the error message
        r = env.python(code)
        err = (r.get("stderr") or "program produced no output")[:300]
        code2 = extract_code(env.small(CODEGEN + task + "\n\nYour previous program was:\n" + code +
                                       "\n\nIt failed like this: " + err +
                                       "\n\nWrite a corrected program.", temperature=0.0, max_tokens=400))
        if code2:
            ans = run_program(env, code2)
            if ans is not None:
                return ans.strip("\"' .")

    # 4) fall back to answering directly (reason then final line)
    reply = env.small(
        task + "\n\nThink it through step by step briefly, then give the final answer "
        "on the last line in the form: ANSWER: <answer only>",
        temperature=0.0, max_tokens=350)
    m = None
    for m in re.finditer(r"ANSWER:\s*(.+)", reply or ""): pass
    if m: return m.group(1).strip().strip("\"' .")
    lines = [l for l in (reply or "").splitlines() if l.strip()]
    return (lines[-1] if lines else "").strip().strip("\"' .")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
