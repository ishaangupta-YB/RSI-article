
"""Version 1: deterministic solvers first, then have the small model write Python and run it."""

import re
import math
import itertools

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
    """Extract a python code block from a reply."""
    for fence in (FENCE + "python", FENCE + "py", FENCE):
        if fence in reply:
            parts = reply.split(fence)[1:]
            for p in parts:
                code = p.split(FENCE, 1)[0]
                try:
                    compile(code, "prog.py", "exec")
                    return code
                except (SyntaxError, ValueError):
                    continue
    # no fence: try whole reply
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


# ---------------- deterministic solvers ----------------

DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def to_base(n, base):
    if n == 0:
        return "0"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(DIGITS[n % base])
        n //= base
    s = "".join(reversed(out))
    return "-" + s if neg else s


def from_base(s, base):
    return int(s.strip().lower(), base)


def try_base_conversion(task):
    t = task.lower()
    if "base" not in t and "binary" not in t and "hex" not in t and "octal" not in t:
        return None
    # "convert the base-6 number 1542 to binary"
    m = re.search(r"base[-\s]?(\d+)\s+number\s+([0-9a-z]+)\s+to\s+(?:base[-\s]?)?(\d+|binary|decimal|hex(?:adecimal)?|octal)", t)
    if m:
        src = int(m.group(1))
        num = m.group(2)
        dst_raw = m.group(3)
        dst_map = {"binary": 2, "decimal": 10, "hex": 16, "hexadecimal": 16, "octal": 8}
        dst = dst_map.get(dst_raw, None)
        if dst is None:
            dst = int(dst_raw)
        try:
            n = from_base(num, src)
            return to_base(n, dst)
        except Exception:
            return None
    # "convert 1542 from base 6 to base 2"
    m = re.search(r"convert\s+([0-9a-z]+)\s+from\s+base[-\s]?(\d+)\s+to\s+base[-\s]?(\d+)", t)
    if m:
        try:
            return to_base(from_base(m.group(1), int(m.group(2))), int(m.group(3)))
        except Exception:
            return None
    # "convert binary 1010 to decimal"
    m = re.search(r"(binary|decimal|hex(?:adecimal)?|octal)\s+([0-9a-z]+)\s+to\s+(binary|decimal|hex(?:adecimal)?|octal)", t)
    if m:
        mp = {"binary": 2, "decimal": 10, "hex": 16, "hexadecimal": 16, "octal": 8}
        try:
            return to_base(from_base(m.group(2), mp[m.group(1)]), mp[m.group(3)])
        except Exception:
            return None
    return None


def try_alternating_swaps(task):
    t = task.lower()
    if "alternating" not in t or "swap" not in t:
        return None
    m = re.search(r"binary string[^:]*:\s*([01]+)", t)
    if not m:
        m = re.search(r"string[^:]*:\s*([01]+)", t)
    if not m:
        m = re.search(r"\b([01]{4,})\b", t)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    ones = s.count("1")
    zeros = n - ones
    if abs(ones - zeros) > 1:
        return "-1"
    def mismatches(start):
        c = 0
        for i, ch in enumerate(s):
            want = str((start + i) % 2)
            if ch != want:
                c += 1
        return c
    m0 = mismatches(0)
    m1 = mismatches(1)
    if n % 2 == 0:
        return str(min(m0, m1) // 2)
    else:
        # start must match majority
        if ones > zeros:
            return str(m1 // 2)
        else:
            return str(m0 // 2)


def try_coin_probability(task):
    t = task.lower()
    if "probability" not in t or "coin" not in t:
        return None
    m = re.search(r"at least\s+(\d+)\s+heads?\s+in\s+(\d+)\s+(?:fair\s+)?coin", t)
    if m:
        k = int(m.group(1))
        n = int(m.group(2))
        total = 2 ** n
        good = sum(math.comb(n, i) for i in range(k, n + 1))
        return str(good / total)
    m = re.search(r"exactly\s+(\d+)\s+heads?\s+in\s+(\d+)\s+(?:fair\s+)?coin", t)
    if m:
        k = int(m.group(1))
        n = int(m.group(2))
        return str(math.comb(n, k) / (2 ** n))
    return None


def try_backward_spelling(task):
    t = task.lower()
    if "backward" in t or "reversed" in t or "reverse" in t:
        m = re.search(r"spell\s+[\"']?([a-zA-Z]+)[\"']?\s+backward", t)
        if m:
            return m.group(1)[::-1]
    return None


def try_letter_count(task):
    t = task.lower()
    m = re.search(r"how many\s+([a-z])\s*'?s?\s+(?:are\s+)?in\s+[\"']?([a-zA-Z\s]+)[\"']?", t)
    if m:
        return str(m.group(2).lower().count(m.group(1).lower()))
    return None


def try_popcount(task):
    t = task.lower()
    if "number of 1" in t or "number of ones" in t or "popcount" in t or "set bits" in t:
        m = re.search(r"\b([01]{3,})\b", t)
        if m:
            return str(m.group(1).count("1"))
    return None


def try_caesar(task):
    t = task.lower()
    if "caesar" not in t and "shift" not in t:
        return None
    m = re.search(r"shift(?:ed)?\s+by\s+(\d+)", t)
    if not m:
        return None
    shift = int(m.group(1))
    m2 = re.search(r"[\"']([a-zA-Z\s]+)[\"']", task)
    if not m2:
        return None
    s = m2.group(1)
    if "decrypt" in t or "decode" in t:
        shift = -shift
    out = []
    for ch in s:
        if ch.isalpha():
            base = ord('a') if ch.islower() else ord('A')
            out.append(chr((ord(ch) - base + shift) % 26 + base))
        else:
            out.append(ch)
    return "".join(out)


def try_simple_arithmetic(task):
    t = task.strip()
    # pure expression
    if re.fullmatch(r"[\d\s\+\-\*/\(\)\.]+", t):
        try:
            return str(eval(t))
        except Exception:
            return None
    m = re.search(r"what is\s+([\d\s\+\-\*/\(\)\.]+)\??", t.lower())
    if m:
        expr = m.group(1).strip()
        if re.fullmatch(r"[\d\s\+\-\*/\(\)\.]+", expr):
            try:
                return str(eval(expr))
            except Exception:
                return None
    return None


def try_word_problem(task):
    """Simple linear word problems: parse numbers and operations."""
    t = task.lower()
    # e.g. "how much did X earn" with prices and counts
    if "how much" in t and "$" in t:
        # find price values
        prices = re.findall(r"\$(\d+(?:\.\d+)?)", t)
        counts = re.findall(r"(\d+)\s+(?:boxes|items|units|cookies|pies|apples|books)", t)
        if prices and counts:
            total = 0
            for p in prices:
                total += float(p)
            # heuristic: multiply each price by a count
            if len(prices) == len(counts):
                total = sum(float(p) * int(c) for p, c in zip(prices, counts))
                return str(int(total) if total == int(total) else total)
    return None


DETERMINISTIC = [
    try_base_conversion,
    try_alternating_swaps,
    try_coin_probability,
    try_backward_spelling,
    try_letter_count,
    try_popcount,
    try_caesar,
    try_simple_arithmetic,
    try_word_problem,
]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for fn in DETERMINISTIC:
        try:
            r = fn(task)
        except Exception:
            r = None
        if r is not None:
            return str(r).strip()

    # Ask small model to write a program
    prompt = (
        "Write a short Python program that solves this task and prints only the final answer.\n"
        "Use standard library only. Read no input. Print the answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block."
    )
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
    except Exception:
        reply = ""
    code = extract_code(reply) if reply else None
    if code:
        try:
            res = env.python(code)
            out = (res.get("stdout") or "").strip()
            if out:
                # take last non-empty line
                lines = [l.strip() for l in out.splitlines() if l.strip()]
                if lines:
                    return lines[-1]
        except Exception:
            pass

    # Fallback: ask small model directly
    try:
        reply = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=120)
        lines = [l.strip() for l in reply.splitlines() if l.strip()]
        if lines:
            return lines[-1]
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
