
"""Version 2: adds a deterministic solver toolkit for common task families
(base conversion, bit counts, Caesar ciphers, dice/coin probabilities, hex
shift expressions, alternating-binary swaps, word reversal), plus an improved
program-writing fallback and a stricter direct-answer fallback."""

import re
import itertools
from fractions import Fraction
from math import comb

FENCE = "`" * 3
_COMMON = set("the and that with have this from they in of to a it is was for on are as".split())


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


def _to_base(n, b):
    if n == 0: return "0"
    neg = n < 0
    n = abs(n)
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = []
    while n:
        out.append(digs[n % b])
        n //= b
    return ("-" if neg else "") + "".join(reversed(out))


def _caesar(s):
    best, best_score = None, -1
    for shift in range(26):
        dec = "".join(chr((ord(c.lower()) - 97 - shift) % 26 + 97) if c.isalpha() else c for c in s)
        words = re.findall(r"[a-z]+", dec.lower())
        score = sum(w in _COMMON for w in words)
        if score > best_score:
            best, best_score = dec, score
    return best


def _try_hex_expr(task):
    allowed = set("0123456789abcdefxABCDEF()<>+-*/%&|^~ ")
    for m in re.finditer(r"[0-9a-fA-Fx()<>+\-*/%&|^~ ]+", task):
        expr = m.group(0)
        if "0x" not in expr or len(expr) < 4: continue
        try:
            v = eval(expr, {"__builtins__": {}}, {})
        except Exception:
            continue
        if not isinstance(v, int): continue
        if v.bit_length() > 2048: continue
        return ("-0x%x" % -v) if v < 0 else ("0x%x" % v)
    return None


def _try_base_conv(task):
    m = re.search(r"base[- ](\d+)\s+number\s+([0-9a-z]+)\s+to base[- ](\d+)", task, re.I)
    if not m:
        m = re.search(r"convert.*?base[- ](\d+)\s+number\s+([0-9a-z]+)\s+to\s+base[- ](\d+)", task, re.I | re.S)
    if not m: return None
    src, num, dst = int(m.group(1)), m.group(2), int(m.group(3))
    if not (2 <= src <= 36 and 2 <= dst <= 36): return None
    try:
        v = int(num, src)
    except ValueError:
        return None
    return _to_base(v, dst)


def _try_bitcount(task):
    m = re.search(r"how many 1 bits.*?number (\d+)", task, re.I | re.S)
    if not m: return None
    return str(bin(int(m.group(1))).count("1"))


def _try_reverse(task):
    m = re.search(r"spell this word backward[^:]*:\s*(\S+)", task, re.I)
    if not m: return None
    return m.group(1).strip(".,!?")[::-1]


def _try_caesar(task):
    m = re.search(r"caesar cipher text:\s*(.+)", task, re.I | re.S)
    if not m: return None
    s = m.group(1).strip()
    if not s: return None
    if s.count(".") and len(s) > 40:
        s = s[:s.rindex(".") + 1]
    return _caesar(s)


def _try_dice(task):
    m = re.search(r"rolling (\d+) or higher", task, re.I)
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", task, re.I)
    if not m or not dice: return None
    target = int(m.group(1))
    total = 1
    dist = {0: 1}
    for k, sides in dice:
        k, sides = int(k), int(sides)
        if k <= 0 or sides <= 0 or k > 20 or sides > 1000: return None
        total *= sides ** k
        if total > 10 ** 9: return None
        for _ in range(k):
            nd = {}
            for s, c in dist.items():
                for f in range(1, sides + 1):
                    nd[s + f] = nd.get(s + f, 0) + c
            dist = nd
    if not dist: return None
    good = sum(c for s, c in dist.items() if s >= target)
    return str(Fraction(good, total))


def _try_coin(task):
    m = re.search(r"exactly (\d+) heads? in (\d+) fair coin flips", task, re.I)
    if not m: return None
    k, n = int(m.group(1)), int(m.group(2))
    if k > n or n > 60: return None
    frac = Fraction(comb(n, k), 2 ** n)
    f = float(frac)
    if f == int(f) and abs(f) < 1e15: return str(int(f))
    return repr(f)


def _try_alternating(task):
    m = re.search(r"[01]{4,}", task)
    if not m or "alternating" not in task.lower(): return None
    s = m.group(0)
    n = len(s)
    ones = s.count("1")
    best = None
    for start in ("0", "1"):
        p = (start + ("1" if start == "0" else "0")) * n
        p = p[:n]
        if p.count("1") != ones: continue
        mism = sum(1 for i in range(n) if s[i] != p[i])
        cand = mism // 2
        if best is None or cand < best: best = cand
    if best is None: return "-1"
    return str(best)


_HANDLERS = (_try_base_conv, _try_bitcount, _try_reverse, _try_caesar,
             _try_dice, _try_coin, _try_alternating, _try_hex_expr)


def _clean(text):
    """Trim a model reply down to a bare answer string."""
    text = text.strip()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines: return ""
    for l in reversed(lines):
        if len(l) <= 100 and not l.endswith(":"):
            l = re.sub(r"^(the (final )?answer is[:\s]*|answer[:\s]*|final answer[:\s]*)", "", l, flags=re.I)
            return l.strip(" .\"'")
    return lines[-1].strip(" .\"'")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 0: deterministic solvers for well-known task families.
    for h in _HANDLERS:
        try:
            r = h(task)
        except Exception:
            r = None
        if r is not None:
            return str(r)

    # Strategy 1: have the small model write a Python program that computes the answer.
    prog_prompt = (
        "Write a short Python program (standard library only) that solves this task "
        "and prints ONLY the final answer on a single line with print() — no labels, "
        "no explanation, no input(), no arguments.\n\n"
        "TASK: " + task + "\n\n"
        "Reply with only the program in one " + FENCE + "python code block."
    )
    for attempt in range(2):
        reply = env.small(prog_prompt, temperature=0.0 if attempt == 0 else 0.4, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        code = parts[0].split(FENCE, 1)[0] if parts else None
        if not code:
            continue
        try:
            result = env.python(code)
        except Exception:
            continue
        out = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
        if out and out != "None":
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            return lines[-1].strip()
        prog_prompt = (
            "Write a short Python program (standard library only) that solves this task "
            "and prints ONLY the final answer on a single line with print(). No input().\n\n"
            "TASK: " + task + "\n\n"
            "A previous attempt failed. Its stderr was:\n" + err[:300] +
            "\n\nReply with only the fixed program in one " + FENCE + "python code block."
        )
    # Strategy 2: ask the small model directly for the answer.
    reply = env.small(
        task + "\n\nReply with ONLY the final answer — just the value, one short line, "
        "no explanation, no full sentence.",
        max_tokens=400)
    return _clean(reply)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    right = [r for r in report["results"] if r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r["got"] or ("ERROR: " + str(r.get("error")))) for r in wrong)
    okcases = "\n".join("TASK: " + r["task"][:120] for r in right)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method, not just these cases.\n"
        "Constraints solve() must respect: at most 3 env.small calls per task (each max 400 tokens), at most 6 env.python runs per task.\n"
        "Current best strategy: deterministic in-process solvers (regex-matched task families: base conversion, bit counts, word reversal, Caesar cipher, dice and coin probabilities, hex shift expressions, alternating binary swaps) followed by having env.small write a Python program that computes the answer, run with env.python, retry on failure, then fall back to asking env.small directly. Consider adding more deterministic handlers for task families seen in the failures, when to skip the program and answer directly, and how to extract the answer reliably.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nTASKS THAT PASSED:\n" + okcases
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
