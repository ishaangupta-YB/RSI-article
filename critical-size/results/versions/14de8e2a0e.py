
"""Version 1. Rewritten to compute answers in Python instead of guessing."""

import re
import math
import itertools
from fractions import Fraction

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


# ---------------------------------------------------------------------------
# Task-type detectors
# ---------------------------------------------------------------------------

def _try_count_o(task):
    m = re.search(r'letter\s+"(\w)"\s+appear in the text:\s*"([^"]*)"', task, re.I)
    if m:
        ch, text = m.group(1), m.group(2)
        return str(text.count(ch))
    m = re.search(r'how many times does the letter\s+(\w)\s+appear', task, re.I)
    if m:
        # find the quoted string later in the task
        q = re.search(r'"([^"]*)"', task[m.end():])
        if q:
            return str(q.group(1).count(m.group(1)))
    return None


def _try_caesar(task):
    m = re.search(r'Decrypt this Caesar cipher text:\s*(.+?)\.?\s*Provide', task, re.S)
    if not m:
        m = re.search(r'Caesar cipher[^:]*:\s*(.+?)\.?\s*(?:Provide|$)', task, re.S)
    if not m:
        return None
    ct = m.group(1).strip()
    # Try all 26 shifts; pick the one with the most common English words.
    common = set(
        "the of and to in a is that for it as be with this are on or not you "
        "an by from at which but have had has was were will can more one all "
        "would there their what about which when to".split()
    )
    best, best_score = None, -1
    for k in range(26):
        out = []
        for c in ct:
            if c.isalpha():
                base = ord('A') if c.isupper() else ord('a')
                out.append(chr((ord(c) - base - k) % 26 + base))
            else:
                out.append(c)
        pt = "".join(out)
        words = re.findall(r"[A-Za-z]+", pt.lower())
        score = sum(1 for w in words if w in common) + 2 * sum(
            1 for w in words if len(w) >= 5 and w in common
        )
        # bonus for matching the expected shape (all-caps output in the example)
        if score > best_score:
            best_score, best = score, pt
    return best


def _try_alternating_swaps(task):
    m = re.search(r'binary string alternating:\s*([01]+)', task)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    zeros = s.count('0')
    ones = n - zeros
    if abs(zeros - ones) > 1:
        return "-1"
    # target patterns
    def cost(pattern):
        mism = sum(1 for i in range(n) if s[i] != pattern[i])
        # each swap fixes 2 mismatches
        return mism // 2
    cands = []
    if zeros == ones:
        cands.append(cost("01" * (n // 2)))
        cands.append(cost("10" * (n // 2)))
    elif zeros > ones:
        cands.append(cost(("01" * n)[:n]))
    else:
        cands.append(cost(("10" * n)[:n]))
    return str(min(cands))


def _try_dice_odds(task):
    m = re.search(r'I have these dice:\s*([0-9d,\s]+?)\.\s*What are the odds', task)
    if not m:
        return None
    dice = []
    for tok in m.group(1).split(','):
        tok = tok.strip()
        dm = re.match(r'(\d+)d(\d+)$', tok)
        if dm:
            dice += [int(dm.group(2))] * int(dm.group(1))
    if not dice:
        return None
    tm = re.search(r'rolling\s+(\d+)\s+or higher', task)
    if not tm:
        return None
    target = int(tm.group(1))
    # count via DP
    from collections import defaultdict
    dist = defaultdict(int)
    dist[0] = 1
    total = 1
    for sides in dice:
        nd = defaultdict(int)
        for s, c in dist.items():
            for v in range(1, sides + 1):
                nd[s + v] += c
        dist = nd
        total *= sides
    good = sum(c for s, c in dist.items() if s >= target)
    g = math.gcd(good, total)
    return f"{good // g}/{total // g}"


def _try_arithmetic(task):
    """Evaluate simple arithmetic expressions embedded in the task."""
    # avoid tasks that are clearly not pure arithmetic
    if re.search(r'\b(swap|cipher|dice|odds|letter|binary|alternating)\b', task, re.I):
        return None
    m = re.findall(r'(-?\d+(?:\.\d+)?(?:\s*[-+*/]\s*-?\d+(?:\.\d+)?)+)', task)
    if not m:
        return None
    expr = m[-1].replace(' ', '')
    if not re.fullmatch(r'[\d.\-+*/()]+', expr):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, float) and val.is_integer():
        val = int(val)
    return str(val)


def _try_simple_count(task):
    """Generic 'how many X in Y' counting."""
    m = re.search(r'[Hh]ow many (\w[\w\s]*?) (?:are|is|do|does) (?:there |in )?(?:the |this )?(?:following |text\s*)?["\']([^"\']*)["\']', task)
    if m:
        word, text = m.group(1).strip(), m.group(2)
        if word in ('times', 'letters', 'characters'):
            return None
        return str(text.count(word))
    return None


# ---------------------------------------------------------------------------
# solve
# ---------------------------------------------------------------------------

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1. Deterministic handlers (no model calls, no python runs).
    for fn in (
        _try_count_o,
        _try_caesar,
        _try_alternating_swaps,
        _try_dice_odds,
        _try_simple_count,
    ):
        try:
            r = fn(task)
        except Exception:
            r = None
        if r is not None:
            return r

    # 2. Arithmetic via env.python (safe eval, exact fractions).
    r = _try_arithmetic(task)
    if r is not None:
        return r

    # 3. Ask the small model to write a short program for the task, then run it.
    try:
        prog = _program_via_small(task, env)
        if prog:
            res = env.python(prog, stdin="")
            out = (res.get("stdout") or "").strip()
            if out:
                return out.splitlines()[-1].strip()
    except Exception:
        pass

    # 4. Fall back to asking the small model directly.
    try:
        return env.small(
            task + "\n\nReply with only the final answer, no explanation.",
            max_tokens=350,
        ).strip()
    except Exception:
        return ""


def _program_via_small(task, env):
    """Have the weak model write a tiny Python program that solves the task."""
    prompt = (
        "Write a short Python 3 program that reads nothing, computes the answer "
        "to the task below, and prints ONLY the answer (no extra text).\n"
        "Use only the standard library. Print the final answer on the last line.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only the code in one ```python code block."
    )
    reply = env.small(prompt, max_tokens=350)
    m = re.search(r"```(?:python)?\s*(.*?)```", reply, re.S)
    code = m.group(1) if m else reply
    # basic sanity
    if "print" not in code:
        return None
    try:
        compile(code, "gen.py", "exec")
    except SyntaxError:
        return None
    return code


# ---------------------------------------------------------------------------
# improve
# ---------------------------------------------------------------------------

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"])
        + "\nGOT: " + str(r.get("got", ""))
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
