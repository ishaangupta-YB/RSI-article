
"""Version 2: Add deterministic handlers for common task patterns, better extraction."""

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


# ---------- helpers for solve() ----------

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


def _last_line(out):
    lines = [l for l in out.splitlines() if l.strip()]
    return lines[-1].strip() if lines else ""


def _attempt_reverse_word(task, env):
    """Spell this word backward (example: sun -> nus): Nubilum"""
    import re
    m = re.search(r"spell\s+this\s+word\s+backward[^:]*:\s*(\S+)", task, re.I)
    if not m:
        m = re.search(r"backward\s*\([^)]*\)\s*:\s*(\S+)", task, re.I)
    if not m:
        return None
    return m.group(1)[::-1]


def _attempt_reverse_list(task, env):
    """Reverse this list of words: a, b, c"""
    import re
    m = re.search(r"reverse\s+(?:this\s+)?list\s+of\s+words\s*:\s*(.+)", task, re.I)
    if not m:
        return None
    items = [x.strip() for x in m.group(1).split(",") if x.strip()]
    if not items:
        return None
    return ", ".join(reversed(items))


def _attempt_animal_legs(task, env):
    """Count total legs from 'N animal' pairs."""
    import re
    if "leg" not in task.lower():
        return None
    # Find the question part with counts
    legs = {
        "insect": 6, "ant": 6, "beetle": 6, "cockroach": 6, "spider": 8,
        "human": 2, "person": 2, "man": 2, "woman": 2,
        "cat": 4, "dog": 4, "horse": 4, "cow": 4, "pig": 4, "sheep": 4, "goat": 4,
        "bird": 2, "chicken": 2, "duck": 2,
        "cricket": 6, "grasshopper": 6, "mosquito": 6, "fly": 6,
        "elephant": 4, "lion": 4, "tiger": 4, "wolf": 4, "fox": 4,
        "snake": 0, "fish": 0,
        "octopus": 8, "squid": 10,
        "centipede": 100, "millipede": 1000,
        "rabbit": 4, "hare": 4, "mouse": 4, "rat": 4,
        "frog": 4, "toad": 4,
        "kangaroo": 4, "bear": 4, "deer": 4,
    }
    total = 0
    found = False
    for m in re.finditer(r"(\d+)\s+([A-Za-z]+)", task):
        n = int(m.group(1))
        w = m.group(2).lower().rstrip("s")
        # try singular and plural
        if w in legs:
            total += n * legs[w]; found = True
        elif w + "s" in legs:
            total += n * legs[w + "s"]; found = True
        else:
            # try stripping trailing 'es'
            w2 = w.rstrip("es")
            if w2 in legs:
                total += n * legs[w2]; found = True
    if not found:
        return None
    return str(total)


def _attempt_dice_prob(task, env):
    """Exact probability for sum of independent dice >= threshold."""
    import re, itertools
    if "dice" not in task.lower() and "1d" not in task.lower():
        return None
    dice = re.findall(r"(\d+)d(\d+)", task)
    if not dice:
        return None
    m = re.search(r"(\d+)\s+or\s+higher", task)
    if not m:
        m = re.search(r"at\s+least\s+(\d+)", task)
    if not m:
        m = re.search(r"or\s+more", task)
        threshold = None
    else:
        threshold = int(m.group(1))
    if threshold is None:
        return None
    # Build distribution via convolution
    from collections import defaultdict
    dist = {0: 1}
    total_ways = 1
    for cnt, sides in dice:
        cnt, sides = int(cnt), int(sides)
        total_ways *= sides ** cnt
        for _ in range(cnt):
            new = defaultdict(int)
            for s, w in dist.items():
                for v in range(1, sides + 1):
                    new[s + v] += w
            dist = new
    favorable = sum(w for s, w in dist.items() if s >= threshold)
    if favorable == 0:
        return "0"
    from math import gcd
    g = gcd(favorable, total_ways)
    return f"{favorable // g}/{total_ways // g}"


def _attempt_arith(task, env):
    import re
    lines = task.splitlines()
    for line in lines:
        s = line.strip()
        if not s:
            continue
        if not re.search(r"[+\-*/%()<>~&|^]", s):
            continue
        words = re.findall(r"[A-Za-z]+", s)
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


def _attempt_popcount(task, env):
    import re
    m = re.search(r"binary representation of the number\s+([0-9]+)", task, re.I)
    if not m:
        m = re.search(r"number of\s+1\s*bits?[^0-9]*?([0-9]+)", task, re.I)
    if not m:
        return None
    n = int(m.group(1))
    return str(bin(n).count("1"))


def _attempt_base_convert(task, env):
    import re
    m = re.search(
        r"convert\s+(?:the\s+)?([A-Za-z]+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base[-\s]?(\d+)",
        task, re.I)
    if not m:
        m2 = re.search(
            r"convert\s+([0-9a-zA-Z]+)\s+from\s+base[-\s]?(\d+)\s+to\s+base[-\s]?(\d+)",
            task, re.I)
        if m2:
            digits, from_base, to_base = m2.group(1), int(m2.group(2)), int(m2.group(3))
        else:
            return None
    else:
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
        total = sum(1 for i in range(n) if s[i] != pat[i])
        pat_zeros = pat.count("0")
        if pat_zeros != zeros:
            continue
        if total % 2 != 0:
            continue
        swaps = total // 2
        if best is None or swaps < best:
            best = swaps
    if best is None:
        return "-1"
    return str(best)


def _attempt_general_code(task, env):
    prompt = (
        "Write a short Python program that reads the problem below from stdin "
        "(the full task text) and prints ONLY the final answer on the last line.\n"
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
        ans = _last_line(out)
        if ans and ans != task.strip():
            return ans
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for fn in (
        _attempt_reverse_word,
        _attempt_reverse_list,
        _attempt_animal_legs,
        _attempt_dice_prob,
        _attempt_popcount,
        _attempt_base_convert,
        _attempt_min_swaps_alternating,
        _attempt_arith,
    ):
        try:
            a = fn(task, env)
        except Exception:
            a = None
        if a is not None:
            return a
    a = _attempt_general_code(task, env)
    if a is not None:
        return a
    return env.small(task + "\n\nReply with only the final answer.")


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
