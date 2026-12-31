
"""Version 2: Better patterns, direct simple handlers, verification for general code."""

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


def _try_exec(env, code, stdin=""):
    try:
        r = env.python(code, stdin)
        out = (r.get("stdout") or "").strip()
        err = (r.get("stderr") or "").strip()
        if err and not out:
            return None
        return out
    except Exception:
        return None


def _attempt_reverse(task, env):
    """Detect 'spell this word backward' tasks."""
    import re
    low = task.lower()
    if "backward" in low or "backwards" in low:
        m = re.search(r"backward[s]?\s*\(example[^)]*\)\s*:\s*(\S+)", task, re.I)
        if not m:
            m = re.search(r"Spell this word backward[^:]*:\s*(\S+)", task, re.I)
        if not m:
            m = re.search(r"backward[s]?\s*:\s*(\S+)", task, re.I)
        if not m:
            m = re.search(r"backward[s]?\s*:\s*([A-Za-z]+)\s*$", task, re.I | re.M)
        if m:
            w = m.group(1).strip()
            if w and w.isalpha():
                return w[::-1]
    return None


def _attempt_base_convert(task, env):
    import re
    # "convert the base-3 number 100220 to base-5"
    m = re.search(
        r"convert\s+(?:the\s+)?base[-\s]?(\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base[-\s]?(\d+)",
        task, re.I)
    if m:
        from_base, digits, to_base = int(m.group(1)), m.group(2), int(m.group(3))
    else:
        m = re.search(
            r"convert\s+(?:the\s+)?([A-Za-z]+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base[-\s]?(\d+)",
            task, re.I)
        if m:
            from_name, digits, to_base = m.group(1).lower(), m.group(2), int(m.group(3))
            name_map = {"binary": 2, "octal": 8, "decimal": 10, "hexadecimal": 16, "hex": 16}
            if from_name in name_map:
                from_base = name_map[from_name]
            else:
                mm = re.search(r"(\d+)", from_name)
                if mm:
                    from_base = int(mm.group(1))
                else:
                    return None
        else:
            m2 = re.search(
                r"convert\s+([0-9a-zA-Z]+)\s+from\s+base[-\s]?(\d+)\s+to\s+base[-\s]?(\d+)",
                task, re.I)
            if m2:
                digits, from_base, to_base = m2.group(1), int(m2.group(2)), int(m2.group(3))
            else:
                return None

    try:
        val = int(digits, from_base)
    except Exception:
        return None
    if to_base < 2 or to_base > 36:
        return None
    alphabet = "0123456789abcdefghijklmnopqrstuvwxyz"
    if val == 0:
        return "0"
    neg = val < 0
    val = abs(val)
    out = ""
    while val:
        val, r = divmod(val, to_base)
        out = alphabet[r] + out
    return ("-" if neg else "") + out


def _attempt_popcount(task, env):
    import re
    m = re.search(r"binary representation of the number\s+([0-9]+)", task, re.I)
    if not m:
        m = re.search(r"number of\s+1\s*bits?[^0-9]*?([0-9]+)", task, re.I)
    if not m:
        return None
    n = int(m.group(1))
    return str(bin(n).count("1"))


def _attempt_min_swaps_alternating(task, env):
    import re
    if "alternating" not in task.lower() or "swap" not in task.lower():
        return None
    m = re.search(r"binary string alternating:\s*([01]+)", task, re.I)
    if not m:
        m = re.search(r"binary string[^:]*:\s*([01]+)", task, re.I)
    if not m:
        m = re.search(r"\b([01]{6,})\b", task)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    zeros = s.count("0")
    ones = s.count("1")
    if abs(zeros - ones) > 1:
        return "-1"
    best = None
    for start in ("0", "1"):
        pat = "".join(start if i % 2 == 0 else ("1" if start == "0" else "0") for i in range(n))
        pat_zeros = pat.count("0")
        if pat_zeros != zeros:
            continue
        total = sum(1 for i in range(n) if s[i] != pat[i])
        if total % 2 != 0:
            continue
        swaps = total // 2
        if best is None or swaps < best:
            best = swaps
    if best is None:
        return "-1"
    return str(best)


def _attempt_arith(task, env):
    import re
    lines = task.splitlines()
    for line in lines:
        s = line.strip()
        if not s:
            continue
        if not re.search(r"[+\-*/%()<>~&|^]", s):
            continue
        stripped = re.sub(r"0[xX][0-9a-fA-F]+", "", s)
        stripped = re.sub(r"0[bB][01]+", "", stripped)
        bad_words = re.findall(r"[A-Za-z]+", stripped)
        if bad_words:
            continue
        code = "print(repr(" + s + "))"
        out = _try_exec(env, code)
        if out is None:
            continue
        if out.startswith("0x") or out.startswith("-0x"):
            return out
        try:
            val = eval(out)
        except Exception:
            return out
        if isinstance(val, int):
            low = task.lower()
            if "hexadecimal" in low or "hex" in low:
                return hex(val) if val >= 0 else "-" + hex(-val)
            return str(val)
        return out
    return None


def _attempt_dice_prob(task, env):
    """Detect dice probability tasks and compute the distribution."""
    import re
    if "dice" not in task.lower() and "d20" not in task.lower() and "odds" not in task.lower():
        return None
    m = re.findall(r"(\d+)d(\d+)", task, re.I)
    if not m:
        return None
    m2 = re.search(r"rolling\s+(\d+)\s+or\s+(higher|lower)", task, re.I)
    if not m2:
        return None
    target = int(m2.group(1))
    higher = m2.group(2).lower() == "higher"
    # Build distribution
    from collections import Counter
    dist = Counter({0: 1})
    total_ways = 1
    for count, sides in m:
        count, sides = int(count), int(sides)
        new_dist = Counter()
        for s in range(1, sides + 1):
            for prev, w in dist.items():
                new_dist[prev + s] += w
        dist = new_dist
        total_ways *= sides ** count
    if higher:
        favorable = sum(w for v, w in dist.items() if v >= target)
    else:
        favorable = sum(w for v, w in dist.items() if v <= target)
    if favorable == 0:
        return "0/1"
    # Reduce fraction
    import math
    g = math.gcd(favorable, total_ways)
    return str(favorable // g) + "/" + str(total_ways // g)


def _attempt_general_code(task, env):
    """Ask the small model to write a short Python program to solve the task."""
    prompt = (
        "Write a short Python program that reads the problem below from stdin "
        "(the full task text) and prints ONLY the final answer on its own line.\n"
        "Reply with ONLY the Python code, no explanation, no markdown fences.\n\n"
        "TASK:\n" + task + "\n\nCODE:"
    )
    try:
        code = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    if not code:
        return None
    c = code.strip()
    if c.startswith("```"):
        c = c.split("\n", 1)[1] if "\n" in c else c
        if c.rstrip().endswith("```"):
            c = c.rstrip()[:-3]
    try:
        compile(c, "gen.py", "exec")
    except Exception:
        return None
    out = _try_exec(env, c, stdin=task)
    if out:
        lines = [l for l in out.splitlines() if l.strip()]
        if lines:
            ans = lines[-1].strip()
            # Sanity: answer shouldn't be super long or echo the task
            if len(ans) <= 200 and ans not in task:
                return ans
    return None


def _attempt_direct_small(task, env):
    """Ask the small model directly for a short answer."""
    prompt = task + "\n\nReply with ONLY the final answer, very short, no explanation."
    try:
        ans = env.small(prompt, max_tokens=100)
    except Exception:
        return None
    if not ans:
        return None
    ans = ans.strip()
    # Take first line, strip punctuation
    ans = ans.splitlines()[0].strip() if ans.splitlines() else ans
    return ans if ans else None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Direct simple handlers first
    a = _attempt_reverse(task, env)
    if a is not None:
        return a
    a = _attempt_popcount(task, env)
    if a is not None:
        return a
    a = _attempt_base_convert(task, env)
    if a is not None:
        return a
    a = _attempt_min_swaps_alternating(task, env)
    if a is not None:
        return a
    a = _attempt_dice_prob(task, env)
    if a is not None:
        return a
    a = _attempt_arith(task, env)
    if a is not None:
        return a
    # General code generation
    a = _attempt_general_code(task, env)
    if a is not None:
        return a
    # Fall back to direct small model
    return _attempt_direct_small(task, env) or env.small(task)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong)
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
