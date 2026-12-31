
"""Version 2: base conversion, better hex arithmetic, improved codegen."""
import re
import math
from collections import Counter

FENCE = "`" * 3

COMMON_WORDS = set("""THE AND IS IN OF TO A ARE THAT IT FOR ON WITH AS AT BE THIS HAVE FROM OR ONE HAD BY WORD BUT NOT WHAT ALL WERE WE WHEN YOUR CAN SAID THERE USE AN EACH WHICH SHE DO HOW THEIR IF WILL UP OTHER ABOUT OUT MANY THEN THEM THESE SO SOME HER WOULD MAKE LIKE HIM INTO TIME HAS LOOK TWO MORE WRITE GO SEE NUMBER NO WAY COULD PEOPLE MY THAN FIRST WATER BEEN CALL WHO OIL ITS NOW FIND LONG DOWN DAY DID GET COME MADE MAY PART""".split())


def _caesar_solve(task):
    low = task.lower()
    if "caesar" not in low and "cipher" not in low and "decrypt" not in low:
        return None
    runs = re.findall(r"[A-Za-z][A-Za-z ]{10,}[A-Za-z]", task)
    if not runs:
        return None
    ct = max(runs, key=len).strip()
    best = None
    best_score = -1
    for shift in range(26):
        dec = "".join(
            chr((ord(c) - 65 - shift) % 26 + 65) if c.isupper()
            else chr((ord(c) - 97 - shift) % 26 + 97) if c.islower()
            else c
            for c in ct
        )
        words = re.findall(r"[A-Za-z]+", dec.upper())
        score = sum(1 for w in words if w in COMMON_WORDS)
        if score > best_score:
            best_score = score
            best = dec
    return best


def _base_conv_solve(task):
    patterns = [
        r"base[- ]?(\d+)\s+(?:number\s+)?([0-9a-zA-Z]+)\s+(?:to|into|in)\s+base[- ]?(\d+)",
        r"([0-9a-zA-Z]+)\s+from\s+base[- ]?(\d+)\s+(?:to|into|in)\s+base[- ]?(\d+)",
        r"convert\s+([0-9a-zA-Z]+)\s+from\s+base[- ]?(\d+)\s+to\s+base[- ]?(\d+)",
    ]
    for i, pat in enumerate(patterns):
        m = re.search(pat, task, re.I)
        if not m:
            continue
        if i == 0:
            src_base = int(m.group(1))
            num_str = m.group(2).lower()
            dst_base = int(m.group(3))
        else:
            num_str = m.group(1).lower()
            src_base = int(m.group(2))
            dst_base = int(m.group(3))
        try:
            val = int(num_str, src_base)
        except ValueError:
            continue
        if val == 0:
            return "0"
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        out = []
        while val > 0:
            out.append(digits[val % dst_base])
            val //= dst_base
        return "".join(reversed(out))
    return None


def _hex_arith_solve(task):
    if "0x" not in task.lower():
        return None
    candidates = []
    for line in task.split("\n"):
        s = line.strip()
        if "0x" in s.lower() and re.fullmatch(r"[0-9a-fA-Fx+\-*/()<>&|^~\s]+", s):
            candidates.append(s)
    for m in re.finditer(r"[0-9a-fA-Fx+\-*/()<>&|^~\s]{4,}", task):
        candidates.append(m.group(0).strip())
    seen = set()
    uniq = []
    for c in candidates:
        if c not in seen:
            seen.add(c)
            uniq.append(c)
    def key(c):
        return (len(re.findall(r"0x[0-9a-fA-F]+", c)), len(c))
    uniq.sort(key=key, reverse=True)
    for expr in uniq:
        if "0x" not in expr.lower():
            continue
        try:
            val = eval(expr, {"__builtins__": {}}, {})
        except Exception:
            continue
        if not isinstance(val, int):
            continue
        if val < 0:
            return "-0x%x" % (-val)
        return "0x%x" % val
    return None


def _dice_solve(task):
    low = task.lower()
    if "odds" not in low and "probability" not in low:
        return None
    dice = re.findall(r"(\d+)d(\d+)", task)
    if not dice:
        return None
    threshold = None
    for pat in (r"(\d+)\s+or\s+higher", r"at\s+least\s+(\d+)", r"(\d+)\s+or\s+more", r">=\s*(\d+)"):
        m = re.search(pat, task)
        if m:
            threshold = int(m.group(1))
            break
    if threshold is None:
        return None
    dist = Counter({0: 1})
    for n_str, s_str in dice:
        n, s = int(n_str), int(s_str)
        for _ in range(n):
            nd = Counter()
            for total, cnt in dist.items():
                for face in range(1, s + 1):
                    nd[total + face] += cnt
            dist = nd
    total = sum(dist.values())
    good = sum(c for v, c in dist.items() if v >= threshold)
    g = math.gcd(good, total)
    return "%d/%d" % (good // g, total // g)


def _extract_code(reply):
    if not reply:
        return None
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
    if FENCE in reply:
        return reply.split(FENCE, 1)[1].rsplit(FENCE, 1)[0]
    return None


def solve(task, env):
    for fn in (_base_conv_solve, _caesar_solve, _hex_arith_solve, _dice_solve):
        try:
            r = fn(task)
            if r:
                return r.strip()
        except Exception:
            pass
    prompt = (
        "Write a short Python program that computes the answer to the task below and prints ONLY the final answer.\n"
        "Be careful with arithmetic and word-problem reasoning. Compute step by step in code.\n"
        "Do not just echo numbers from the task; actually solve it.\n\n"
        "TASK: " + task + "\n\n"
        "Reply with only a Python code block."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=380)
    code = _extract_code(reply or "")
    if code:
        try:
            res = env.python(code)
            out = (res.get("stdout") or "").strip()
            if out:
                return out.split("\n")[-1].strip()
        except Exception:
            pass
    prompt2 = (
        "Solve this task by writing Python code. The code must print the final answer.\n"
        "Double-check your reasoning. For word problems, set up variables and equations in code.\n\n"
        "TASK: " + task + "\n\n"
        "Python code:"
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=380)
    code2 = _extract_code(reply2 or "")
    if code2:
        try:
            res = env.python(code2)
            out = (res.get("stdout") or "").strip()
            if out:
                return out.split("\n")[-1].strip()
        except Exception:
            pass
    ans = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200)
    return (ans or "").strip()


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
    if FENCE in reply:
        return reply.split(FENCE, 1)[1].rsplit(FENCE, 1)[0]
    return reply
