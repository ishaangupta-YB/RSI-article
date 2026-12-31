
"""Version 1: self-improving agent. The agent may rewrite every line of this file, including improve()."""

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


def _run_python(code, stdin=""):
    """Run code via env.python, return stdout string or None on failure."""
    try:
        r = env.python(code, stdin)
        return r.get("stdout", "")
    except Exception:
        return None


def _counting_task(task):
    """Detect simple counting questions (letter/word counts) and answer them programmatically."""
    import re
    m = re.search(r'how many times does the letter\s+"([^a-zA-Z])"\s+appear in the text:\s*"([^"]*)"', task, re.I)
    if m:
        ch, text = m.group(1), m.group(2)
        return str(text.count(ch))
    m = re.search(r'how many times does the (?:word|phrase)\s+"([^"]+)"\s+appear in the text:\s*"([^"]*)"', task, re.I)
    if m:
        w, text = m.group(1), m.group(2)
        return str(len(re.findall(r'\b' + re.escape(w) + r'\b', text, re.I)))
    return None


def _binary_alternating(task):
    """Solve the minimum-swap-to-alternate problem for binary strings."""
    import re
    m = re.search(r'binary string alternating:\s*([01]+)', task)
    if not m:
        m = re.search(r'([01]{5,})', task)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    zeros = s.count('0')
    ones = n - zeros
    if abs(zeros - ones) > 1:
        return "-1"
    # Pattern starting with '0': positions 0,2,4,... should be '0'
    def swaps_for(pattern_start):
        mismatch = 0
        for i, c in enumerate(s):
            expected = pattern_start if i % 2 == 0 else ('1' if pattern_start == '0' else '0')
            if c != expected:
                mismatch += 1
        # Each swap fixes 2 mismatches
        return mismatch // 2
    cands = []
    if zeros >= ones:
        cands.append(swaps_for('0'))
    if ones >= zeros:
        cands.append(swaps_for('1'))
    return str(min(cands)) if cands else None


def _caesar(task):
    """Attempt to solve a Caesar cipher by trying all shifts, pick the one with most English words."""
    import re
    m = re.search(r'Decrypt this Caesar cipher text:\s*(.+?)\.?\s*Provide', task, re.S)
    if not m:
        return None
    ct = m.group(1).strip()
    common = set("the of and to in a is that for it as be with this are on or not you an by can from at if will".split())
    best, best_score = None, -1
    for shift in range(26):
        out = []
        for ch in ct:
            if 'A' <= ch <= 'Z':
                out.append(chr((ord(ch) - 65 - shift) % 26 + 65))
            elif 'a' <= ch <= 'z':
                out.append(chr((ord(ch) - 97 - shift) % 26 + 97))
            else:
                out.append(ch)
        s = ''.join(out)
        words = re.findall(r'[A-Za-z]+', s.lower())
        score = sum(1 for w in words if w in common)
        if score > best_score:
            best_score, best = score, s
    return best.upper() if best else None


def _dice_odds(task):
    """Compute dice probability exactly as a reduced fraction."""
    import re
    from fractions import Fraction
    from functools import lru_cache
    m = re.search(r'I have these dice:\s*([\d]+d\d+(?:,\s*[\d]+d\d+)*)\.\s*What are the odds of rolling (\d+)\s+or higher', task)
    if not m:
        return None
    spec, target = m.group(1), int(m.group(2))
    dice = []
    for part in spec.split(','):
        part = part.strip()
        mm = re.match(r'(\d+)d(\d+)', part)
        if mm:
            cnt, sides = int(mm.group(1)), int(mm.group(2))
            for _ in range(cnt):
                dice.append(sides)
    # total outcomes
    total = 1
    for s in dice:
        total *= s
    # count ways to reach >= target
    # dp: dict of sum -> count
    dp = {0: 1}
    for s in dice:
        ndp = {}
        for sm, c in dp.items():
            for v in range(1, s + 1):
                ndp[sm + v] = ndp.get(sm + v, 0) + c
        dp = ndp
    ways = sum(c for sm, c in dp.items() if sm >= target)
    f = Fraction(ways, total)
    return f"{f.numerator}/{f.denominator}"


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) Try deterministic programmatic solvers first
    for fn in (_counting_task, _binary_alternating, _caesar, _dice_odds):
        try:
            ans = fn(task)
        except Exception:
            ans = None
        if ans is not None:
            return ans

    # 2) Ask the small model, but with a stronger prompt encouraging exact computation
    prompt = (
        task.strip()
        + "\n\nThink step by step, but reply with ONLY the final answer, nothing else."
        + " If it requires computation, do it carefully."
    )
    return env.small(prompt).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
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
        + "\n\nHISTORY:\n" + str(report.get("history", ""))
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nGuidelines for the new version:\n"
        + "- Add programmatic solvers for task patterns you can recognize (math, counting, ciphers, combinatorics, string ops).\n"
        + "- Use env.python to compute exact answers when possible instead of asking the weak model.\n"
        + "- Keep a robust fallback to env.small for open-ended tasks.\n"
        + "- Make improve() include more failing examples and history so future improvements learn from more data.\n"
        + "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
