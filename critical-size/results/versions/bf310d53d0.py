
"""Version 1: compute answers with Python where possible."""

FENCE = "`" * "```".count("`") * 0 + "`" * 3
import re, itertools, string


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


# ---------- task-specific solvers ----------

def try_caesar(task, env):
    m = re.search(r"Decrypt this Caesar cipher text:\s*(.+?\.?)\s*Provide", task, re.S)
    if not m:
        return None
    cipher = m.group(1).strip()
    best = None
    best_score = -1
    for shift in range(26):
        out = []
        for ch in cipher:
            if ch.isalpha():
                base = ord('A') if ch.isupper() else ord('a')
                out.append(chr((ord(ch) - base - shift) % 26 + base))
            else:
                out.append(ch)
        cand = "".join(out)
        # score by common English words
        words = re.findall(r"[A-Za-z']+", cand)
        score = sum(1 for w in words if w.lower() in _COMMON)
        if score > best_score:
            best_score = score
            best = cand
    return best


_COMMON = set("""the of and to in a is that for it as be with this are on or not you an by can from at if will your one all has they do his when who we more has""".split())


def try_count_letter(task, env):
    m = re.search(r'How many times does the letter "(\w)" appear in the text:\s*"([^"]*)"', task)
    if not m:
        return None
    letter, text = m.group(1), m.group(2)
    return str(text.count(letter))


def try_binary_swaps(task, env):
    m = re.search(r"minimum number of character swaps to make the following binary string alternating:\s*([01]+)", task)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    ones = s.count('1')
    zeros = n - ones
    # target patterns: start with 0 or start with 1
    def mismatches(target):
        return sum(1 for i in range(n) if s[i] != target[i])
    # pattern starting with 0: positions even=0, odd=1
    t0 = "".join('0' if i % 2 == 0 else '1' for i in range(n))
    t1 = "".join('1' if i % 2 == 0 else '0' for i in range(n))
    # each swap fixes 2 mismatches
    cands = []
    for t in (t0, t1):
        ones_t = t.count('1')
        if ones_t == ones:
            mm = mismatches(t)
            cands.append(mm // 2)
    if not cands:
        return "-1"
    return str(min(cands))


def try_dice_odds(task, env):
    m = re.search(r"I have these dice:\s*([\d]+d\d+(?:\s*,\s*\d+d\d+)*)\.\s*What are the odds of rolling (\d+) or higher", task)
    if not m:
        return None
    dice_spec = m.group(1)
    threshold = int(m.group(2))
    dice = []
    for part in dice_spec.split(","):
        part = part.strip()
        cnt, sides = part.split("d")
        for _ in range(int(cnt)):
            dice.append(int(sides))
    # enumerate all outcomes
    from fractions import Fraction
    favorable = 0
    total = 1
    for d in dice:
        total *= d
    for combo in itertools.product(*[range(1, d + 1) for d in dice]):
        if sum(combo) >= threshold:
            favorable += 1
    if favorable == 0:
        return "0"
    g = __import__('math').gcd(favorable, total)
    return f"{favorable // g}/{total // g}"


def try_caesar_shift(task, env):
    # generic: also handle "Caesar cipher" with a key
    return None


def try_simple_math(task, env):
    # try to eval simple arithmetic expressions
    m = re.search(r"(?:compute|calculate|what is|evaluate)\s+([0-9\s\+\-\*/\(\)\.\%]+)", task, re.I)
    if not m:
        return None
    expr = m.group(1).strip()
    try:
        return str(eval(expr, {"__builtins__": {}}, {}))
    except Exception:
        return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Try deterministic solvers first
    for fn in (try_count_letter, try_binary_swaps, try_dice_odds, try_caesar, try_simple_math):
        try:
            r = fn(task, env)
            if r is not None:
                return r
        except Exception:
            pass

    # Fallback: ask the small model, but encourage it to write & run code if helpful
    prompt = task + "\n\nIf this requires computation, write a short Python snippet mentally and give the final answer. Reply with only the final answer."
    return env.small(prompt)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"]) +
        ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nHISTORY:\n" + str(report.get("history", ""))
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey insight: many tasks are COMPUTABLE. Use env.python to actually run code and compute the answer rather than relying on the weak small model's mental arithmetic. Detect task patterns (cipher, counting, probability, swaps, etc.) and write Python to solve them. Fall back to env.small only for genuinely linguistic/creative tasks.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
