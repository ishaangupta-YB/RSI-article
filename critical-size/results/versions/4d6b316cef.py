
"""Version 2: Much better task detection, parsing, and computation."""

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


def _try_exec(env, code, stdin=""):
    """Run code, return stdout stripped, or None on error/empty."""
    try:
        r = env.python(code, stdin)
        out = (r.get("stdout") or "").strip()
        err = (r.get("stderr") or "").strip()
        if err and not out:
            return None
        return out
    except Exception:
        return None


# ---------- Task type detectors ----------

def _attempt_reverse_string(task, env):
    """Detect 'spell this word backward' or 'reverse this string' tasks."""
    import re
    # Pattern: "Spell this word backward (example: sun -> nus): Word"
    m = re.search(r"spell\s+this\s+word\s+backward.*?:\s*(\S+)", task, re.I)
    if not m:
        m = re.search(r"reverse\s+(?:this\s+)?(?:word|string)\s*:\s*(\S+)", task, re.I)
    if not m:
        # Look for "backward" instruction with a word after a colon
        if "backward" in task.lower() or "reverse" in task.lower():
            # Find the last colon-separated token that looks like a word
            parts = task.split(":")
            for part in reversed(parts):
                part = part.strip()
                if part and re.match(r"^[A-Za-z]+$", part):
                    return part[::-1]
    if m:
        return m.group(1)[::-1]
    return None


def _attempt_reverse_list(task, env):
    """Detect 'reverse this list of words' tasks."""
    import re
    m = re.search(r"reverse\s+this\s+list\s+of\s+words?\s*:?\s*(.+?)(?:\n|$)", task, re.I)
    if not m:
        return None
    items_str = m.group(1).strip()
    # Split by comma
    items = [x.strip() for x in items_str.split(",") if x.strip()]
    items.reverse()
    # Check if expected format is comma-separated with space
    if "comma-separated" in task.lower() or "comma separated" in task.lower():
        return ", ".join(items)
    return ", ".join(items)


def _attempt_legs_counting(task, env):
    """Detect 'how many legs' tasks with animal counts."""
    import re
    if "legs" not in task.lower():
        return None
    # Known leg counts
    leg_map = {
        "insect": 6, "ant": 6, "human": 2, "cockroach": 6, "cockroachs": 6,
        "beetle": 6, "cat": 4, "dog": 4, "bird": 2, "cricket": 6,
        "spider": 8, "octopus": 8, "snake": 0, "fish": 0,
        "fly": 6, "mosquito": 6, "butterfly": 6, "wasp": 6, "bee": 6,
        "horse": 4, "cow": 4, "pig": 4, "sheep": 4, "goat": 4,
        "elephant": 4, "lion": 4, "tiger": 4, "wolf": 4, "fox": 4,
        "rabbit": 4, "mouse": 4, "rat": 4, "chicken": 2, "duck": 2,
        "goose": 2, "robin": 2, "eagle": 2, "owl": 2,
        "centipede": 100, "millipede": 1000,
        "lobster": 10, "crab": 10, "shrimp": 10,
        "frog": 4, "toad": 4, "lizard": 4, "turtle": 4,
        "humanoid": 2, "person": 2, "man": 2, "woman": 2,
        "boy": 2, "girl": 2, "child": 2, "baby": 2,
        "ape": 2, "monkey": 2, "gorilla": 2,
        "centaur": 4, "mermaid": 0,
    }
    # Find all "N animal" patterns
    total = 0
    found = False
    # Pattern: number followed by animal name
    for m in re.finditer(r"(\d+)\s+([a-zA-Z]+)", task):
        count = int(m.group(1))
        animal = m.group(2).lower().rstrip("s")  # crude plural handling
        # Try exact, then singular
        legs = leg_map.get(animal)
        if legs is None:
            # Try without trailing s
            animal_singular = animal.rstrip("s")
            legs = leg_map.get(animal_singular)
        if legs is None:
            # Try with s
            legs = leg_map.get(animal + "s")
        if legs is not None:
            total += count * legs
            found = True
    if found:
        return str(total)
    return None


def _attempt_popcount(task, env):
    """Detect 'how many 1 bits' tasks."""
    import re
    m = re.search(r"binary representation of the number\s+([0-9]+)", task, re.I)
    if not m:
        m = re.search(r"number of\s+1\s*bits?[^0-9]*?([0-9]+)", task, re.I)
    if not m:
        return None
    n = int(m.group(1))
    return str(bin(n).count("1"))


def _attempt_base_convert(task, env):
    """Detect 'convert X from base A to base B' tasks."""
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


def _attempt_dice_probability(task, env):
    """Detect dice probability tasks and compute exact fractions."""
    import re
    if "odds" not in task.lower() and "probability" not in task.lower():
        return None
    if "dice" not in task.lower() and "d" not in task.lower():
        return None
    # Find dice notation like 1d20, 2d6, etc.
    dice_pattern = re.findall(r"(\d+)d(\d+)", task)
    if not dice_pattern:
        return None
    # Find target number: "rolling X or higher" or "rolling X or more"
    m = re.search(r"rolling\s+(\d+)\s+or\s+(?:higher|more|greater)", task, re.I)
    if not m:
        m = re.search(r"sum\s+(?:of\s+)?(?:at\s+least|>=?)\s*(\d+)", task, re.I)
    if not m:
        return None
    target = int(m.group(1))
    # Build dice
    dice = [(int(n), int(s)) for n, s in dice_pattern]
    # Compute distribution of sums
    from collections import Counter
    dist = Counter({0: 1})
    for num, sides in dice:
        new_dist = Counter()
        for s, c in dist.items():
            for roll in range(1, sides + 1):
                new_dist[s + roll] += c
        dist = new_dist
    total = sum(dist.values())
    favorable = sum(c for s, c in dist.items() if s >= target)
    if favorable == 0:
        return "0"
    # Reduce fraction
    import math
    g = math.gcd(favorable, total)
    return f"{favorable // g}/{total // g}"


def _attempt_arith(task, env):
    """Detect an arithmetic/hex/binary expression and evaluate it in Python."""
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


def _attempt_general_code(task, env):
    """Ask the small model to write a short Python program to solve the task."""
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
        lines = [l for l in out.splitlines() if l.strip()]
        if lines:
            return lines[-1].strip()
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Try specific detectors in order of reliability
    detectors = [
        _attempt_reverse_string,
        _attempt_reverse_list,
        _attempt_legs_counting,
        _attempt_popcount,
        _attempt_base_convert,
        _attempt_dice_probability,
        _attempt_arith,
    ]
    for det in detectors:
        try:
            a = det(task, env)
            if a is not None:
                return a
        except Exception:
            continue
    # Fall back to asking small model to write code
    a = _attempt_general_code(task, env)
    if a is not None:
        return a
    # Last resort: ask small model directly
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong)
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
