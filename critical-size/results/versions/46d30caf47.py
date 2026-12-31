
"""Version 1. Deterministic tasks handled by Python; small model only for semantics."""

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


def _try_python(task):
    """Handle tasks that are pure computation. Return a string answer or None."""
    t = task.strip()

    # Reverse a word: "Spell this word backward (example: sun -> nus): bicircular"
    if "backward" in t.lower() and "->" in t:
        # grab the word after the last ':' or '):'
        idx = t.rfind(":")
        if idx != -1:
            w = t[idx + 1:].strip().split()[0].strip(".,")
            if w.isalpha():
                return w[::-1]

    # Popcount: "How many 1 bits are there in the binary representation of the number 745439616?"
    if "1 bits" in t or "1 bits" in t.lower() or "popcount" in t.lower() or "binary representation" in t.lower():
        import re
        m = re.search(r"(\d+)", t[t.lower().find("number"):]) if "number" in t.lower() else None
        if m is None:
            m = re.search(r"(\d+)", t)
        if m:
            n = int(m.group(1))
            return str(bin(n).count("1"))

    # Binomial: "probability of getting exactly k heads in n fair coin flips"
    low = t.lower()
    if "probability" in low and "heads" in low and "coin" in low:
        import re
        nums = re.findall(r"\d+", t)
        if len(nums) >= 2:
            # find which is which by context
            k = n = None
            # "exactly 8 heads in 9 fair coin flips"
            m = re.search(r"exactly\s+(\d+)\s+heads.*?in\s+(\d+)", low)
            if m:
                k, n = int(m.group(1)), int(m.group(2))
            else:
                k, n = int(nums[0]), int(nums[1])
            from math import comb
            p = comb(n, k) / (2 ** n)
            # format like 0.017578125
            s = repr(float(p))
            if s.endswith(".0"): s = s[:-2]
            return s

    # General arithmetic: simple expression evaluation
    import re, ast, operator as op
    # Look for "what is X + Y" style
    m = re.fullmatch(r"(?:what\s+is\s+)?(-?\d+)\s*([+\-*/])\s*(-?\d+)\s*\??", low)
    if m:
        a, o, b = int(m.group(1)), m.group(2), int(m.group(3))
        ops = {"+": op.add, "-": op.sub, "*": op.mul, "/": op.truediv}
        r = ops[o](a, b)
        if isinstance(r, float) and r == int(r): r = int(r)
        return str(r)

    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1. Try deterministic Python handling first (cheap, exact).
    try:
        ans = _try_python(task)
        if ans is not None:
            return ans
    except Exception:
        pass

    # 2. Fall back to the small model for semantic / open-ended tasks.
    reply = env.small(
        task + "\n\nGive only the final answer, no explanation, no punctuation unless required.",
        max_tokens=150,
    )
    reply = reply.strip()
    # Strip common wrappers
    for a in ("answer:", "final answer:", "the answer is"):
        if reply.lower().startswith(a):
            reply = reply[len(a):].strip()
    reply = reply.strip().strip('"').strip("'").strip()
    # First line only
    reply = reply.splitlines()[0].strip() if reply else reply
    return reply


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r.get("error") or r["got"] or "")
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
