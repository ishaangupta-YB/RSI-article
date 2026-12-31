
"""Version 2: route tasks to specialised solvers (deterministic Python first, then LLM code, then LLM answer)."""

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


SOLVER_SYSTEM = """You write small Python 3 programs that answer a task exactly.
Rules:
- Read the task text, which is given in the variable TASK.
- Print ONLY the final answer to stdout, nothing else.
- Use the standard library only. No network, no input().
- Do arithmetic, counting, base conversion, and probability with Python code, never by guessing.
- For bit/counting tasks use int.bit_count(), bin(), etc.
- For probability/combinatorics use math.comb and fractions, then print a decimal.
- For hex/bitwise tasks with arbitrary precision, Python ints are already arbitrary precision; print with hex() or format(x, 'x'), and use a leading '-' for negative results.
- For "minimum swaps to make alternating" style tasks, implement the standard check: counts must differ by at most 1; then count mismatches against the two possible alternating patterns and take the min over valid patterns.
- If the task is a general algorithm problem, implement the algorithm.
Output the program in one ```python code block.
"""


def run_program(code, task, env):
    """Run a candidate program with TASK defined; return stripped stdout or None."""
    wrapped = "TASK = " + repr(task) + "\n" + code
    try:
        res = env.python(wrapped)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None
    return out if out else None


# ---------- deterministic specialised solvers ----------

def try_caesar(task, env):
    """Detect a Caesar-cipher task and brute-force the shift using a small English word list."""
    low = task.lower()
    if "caesar" not in low and "cipher" not in low and "decrypt" not in low:
        return None
    # The ciphertext is usually the long uppercase run in the task.
    import re
    candidates = re.findall(r"[A-Za-z][A-Za-z' ]{10,}", task)
    if not candidates:
        return None
    ct = max(candidates, key=lambda s: sum(c.isalpha() for c in s)).strip()
    letters = [c for c in ct if c.isalpha()]
    if len(letters) < 8:
        return None
    common = {"the", "and", "that", "with", "this", "from", "have", "they", "were", "when",
              "what", "your", "which", "their", "there", "about", "would", "could", "should",
              "as", "he", "she", "it", "is", "to", "of", "in", "on", "at", "be", "by", "or",
              "an", "we", "you", "not", "but", "for", "are", "was", "all", "one", "had", "has"}
    best = None
    best_score = -1
    for shift in range(26):
        out = []
        for c in ct:
            if c.isalpha():
                base = ord('A') if c.isupper() else ord('a')
                out.append(chr((ord(c) - base - shift) % 26 + base))
            else:
                out.append(c)
        text = "".join(out)
        words = re.findall(r"[A-Za-z]+", text.lower())
        score = sum(1 for w in words if w in common)
        if score > best_score:
            best_score = score
            best = text
    if best is None:
        return None
    # Preserve original case pattern of ciphertext (it's usually all caps).
    return best


def try_dice(task, env):
    """Detect a dice probability task and compute the exact fraction."""
    low = task.lower()
    if "dice" not in low and "die" not in low and "d20" not in low and "d6" not in low:
        return None
    import re
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", low)
    if not dice:
        return None
    m = re.search(r"(\d+)\s*(?:or\s+(?:higher|more|greater))", low)
    if not m:
        return None
    threshold = int(m.group(1))
    # Build distribution using convolution.
    from fractions import Fraction
    dist = {0: 1}
    total = 1
    for count_s, sides_s in dice:
        count = int(count_s)
        sides = int(sides_s)
        for _ in range(count):
            new = {}
            for s, ways in dist.items():
                for face in range(1, sides + 1):
                    new[s + face] = new.get(s + face, 0) + ways
            dist = new
            total *= sides
    good = sum(ways for s, ways in dist.items() if s >= threshold)
    frac = Fraction(good, total)
    return f"{frac.numerator}/{frac.denominator}"


def try_reverse_list(task, env):
    """Detect 'reverse this list of words' style tasks."""
    low = task.lower()
    if "reverse" not in low:
        return None
    if "list" not in low and "words" not in low:
        return None
    import re
    # Find the list after a colon or after 'words' / 'list'.
    m = re.search(r":\s*(.+)$", task.strip())
    if not m:
        return None
    body = m.group(1).strip().rstrip(".")
    # Split on commas, keep spaces.
    parts = [p.strip() for p in body.split(",") if p.strip()]
    if len(parts) < 2:
        return None
    return ", ".join(reversed(parts))


def try_relation(task, env):
    """Detect simple family-relation questions and answer with a single word."""
    low = task.lower()
    if "married" not in low and "child" not in low and "son" not in low and "daughter" not in low:
        return None
    if "relation" not in low and "what relation" not in low:
        return None
    import re
    # Extract names and relations: "X is married to Y", "Y is married to Z", "They have a child called W"
    names = set()
    spouses = {}
    parents = {}
    for m in re.finditer(r"([A-Z][a-z]+)\s+is\s+married\s+to\s+([A-Z][a-z]+)", task):
        a, b = m.group(1), m.group(2)
        names.update([a, b])
        spouses[a] = b
        spouses[b] = a
    for m in re.finditer(r"([A-Z][a-z]+)\s+and\s+([A-Z][a-z]+)\s+have\s+a\s+child\s+called\s+([A-Z][a-z]+)", task):
        a, b, c = m.group(1), m.group(2), m.group(3)
        names.update([a, b, c])
        parents[c] = {a, b}
    for m in re.finditer(r"([A-Z][a-z]+)\s+is\s+married\s+to\s+([A-Z][a-z]+)", task):
        pass
    # Question: "What relation is X to Y?"
    q = re.search(r"relation\s+is\s+([A-Z][a-z]+)\s+to\s+([A-Z][a-z]+)", task)
    if not q:
        return None
    x, y = q.group(1), q.group(2)
    if y in parents and x in parents[y]:
        return "father" if x in [a for a in parents[y]] else "mother"
    if x in spouses and spouses[x] == y:
        return "husband" if x in spouses else "wife"
    # Fallback: check if x is parent of y's spouse etc. Keep simple.
    if x in parents:
        return "parent"
    return None


def try_arithmetic(task, env):
    """Detect simple 'what is X + Y' style tasks and compute them."""
    import re
    low = task.lower()
    m = re.search(r"(?:what\s+is|compute|calculate|evaluate)\s+([0-9+\-*/().\s^%]+?)(?:\?|\.|$)", low)
    if not m:
        return None
    expr = m.group(1).strip().replace("^", "**")
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val)


def try_base_conversion(task, env):
    """Detect 'convert X to base/hex/binary' tasks."""
    import re
    low = task.lower()
    m = re.search(r"convert\s+([0-9a-fA-Fx]+)\s+(?:to|into)\s+(binary|hex|hexadecimal|octal|decimal|base\s*\d+)", low)
    if not m:
        return None
    num_s, target = m.group(1), m.group(2)
    try:
        if num_s.lower().startswith("0x"):
            val = int(num_s, 16)
        elif num_s.lower().startswith("0b"):
            val = int(num_s, 2)
        elif num_s.lower().startswith("0o"):
            val = int(num_s, 8)
        else:
            val = int(num_s)
    except Exception:
        return None
    if target.startswith("binary"):
        return bin(val)[2:]
    if target.startswith("hex"):
        return hex(val)[2:]
    if target.startswith("octal"):
        return oct(val)[2:]
    if target.startswith("decimal"):
        return str(val)
    bm = re.search(r"base\s*(\d+)", target)
    if bm:
        base = int(bm.group(1))
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        if val == 0:
            return "0"
        out = []
        neg = val < 0
        val = abs(val)
        while val:
            out.append(digits[val % base])
            val //= base
        s = "".join(reversed(out))
        return ("-" + s) if neg else s
    return None


DETERMINISTIC_SOLVERS = [
    try_caesar,
    try_dice,
    try_reverse_list,
    try_relation,
    try_base_conversion,
    try_arithmetic,
]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for solver in DETERMINISTIC_SOLVERS:
        try:
            ans = solver(task, env)
        except Exception:
            ans = None
        if ans is not None and str(ans).strip():
            return str(ans).strip()

    # Otherwise: ask the small model for a program.
    prompt = SOLVER_SYSTEM + "\n\nTASK:\n" + task
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = None
    if FENCE in reply:
        try:
            code = extract(reply)
        except Exception:
            code = None
    if code:
        out = run_program(code, task, env)
        if out is not None:
            return out
    # Second attempt: ask for a simpler program.
    prompt2 = (
        "Write a Python 3 program that prints only the answer to this task. "
        "Use Python to compute it. Standard library only.\n\nTASK:\n" + task
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    if FENCE in reply2:
        try:
            code2 = extract(reply2)
        except Exception:
            code2 = None
        if code2:
            out = run_program(code2, task, env)
            if out is not None:
                return out
    # Fallback: direct answer from the small model.
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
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
    return extract(env.big(prompt))
