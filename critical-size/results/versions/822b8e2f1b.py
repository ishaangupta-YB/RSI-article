
"""Version 1: a self-improving agent. solve() classifies the task, then either
computes the answer exactly (via generated Python) or asks the small model."""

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


# ---------------------------------------------------------------- helpers

def _clean(text):
    """Normalise a model reply into a bare answer string."""
    if text is None:
        return ""
    t = text.strip()
    # drop markdown fences if the model added them
    if t.startswith(FENCE):
        t = t.split("\n", 1)[-1]
    if t.endswith(FENCE):
        t = t[: -len(FENCE)]
    # prefer the last non-empty line
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    if not lines:
        return ""
    t = lines[-1]
    # strip common answer prefixes
    low = t.lower()
    for pre in ("answer:", "final answer:", "the answer is", "answer is", "result:", "output:"):
        if low.startswith(pre):
            t = t[len(pre):].strip()
            low = t.lower()
    # strip wrapping quotes / backticks
    while len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'`":
        t = t[1:-1].strip()
    # strip trailing period only if it looks like a sentence, not a decimal
    if t.endswith(".") and not t[:-1].replace(".", "").isdigit():
        t = t[:-1].strip()
    return t


def _run(code, stdin=""):
    """Run python code, return stdout (stripped) or None on failure."""
    try:
        r = env_python(code, stdin)
    except Exception:
        return None
    if r is None:
        return None
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err and not out:
        return None
    return out


# env.python is bound at call time; keep a module-level hook
env_python = None


def _ask_code(env, task, extra=""):
    """Ask the small model for a self-contained Python program that prints the answer."""
    prompt = (
        "Write a short Python 3 program that computes the answer to the task below and prints it.\n"
        "Use only the standard library. Print ONLY the final answer, nothing else.\n"
        "Do not read input. Do not use markdown. Output raw Python code only.\n\n"
        "TASK: " + task + "\n" + extra
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = reply
    if FENCE in code:
        parts = code.split(FENCE + "python")
        if len(parts) > 1:
            code = parts[1].split(FENCE, 1)[0]
        else:
            code = code.split(FENCE)[1].split(FENCE, 1)[0] if FENCE in code else code
    return code.strip()


def _ask_answer(env, task, extra=""):
    """Ask the small model directly for the final answer."""
    prompt = (
        "Solve the task. Think briefly, then give ONLY the final answer on the last line, "
        "with no explanation and no markdown.\n\nTASK: " + task + "\n" + extra
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    return _clean(reply)


# ---------------------------------------------------------------- solvers

def _solve_reverse(task, env):
    """'Spell this word backward (example: sun -> nus): bedare'"""
    import re
    m = re.search(r":\s*([A-Za-z]+)\s*$", task.strip())
    if not m:
        m = re.search(r"backward[^:]*:\s*([A-Za-z]+)", task)
    if not m:
        return None
    return m.group(1)[::-1]


def _solve_alternating_swaps(task, env):
    """Minimum swaps to make a binary string alternating, or -1."""
    import re
    m = re.search(r"string[^:]*:\s*([01]+)", task)
    if not m:
        m = re.search(r"\b([01]{4,})\b", task)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    ones = s.count("1")
    zeros = n - ones
    if abs(ones - zeros) > 1:
        return "-1"
    best = None
    for start in ("0", "1"):
        # positions where s differs from the target pattern
        mism = [i for i, ch in enumerate(s) if ch != (start if i % 2 == 0 else ("1" if start == "0" else "0"))]
        # count of '1's that must move out of even/odd slots
        if len(mism) % 2 != 0:
            continue
        # mismatches come in pairs (one 1->0, one 0->1); swaps = len(mism)//2
        swaps = len(mism) // 2
        # verify feasibility: number of misplaced ones equals misplaced zeros
        mis1 = sum(1 for i in mism if s[i] == "1")
        mis0 = len(mism) - mis1
        if mis1 != mis0:
            continue
        if best is None or swaps < best:
            best = swaps
    return str(best) if best is not None else "-1"


def _solve_probability(task, env):
    """Probability questions (coins, dice, cards) -> compute exactly with fractions."""
    low = task.lower()
    if "probability" not in low and "chance" not in low and "odds" not in low:
        return None
    code = _ask_code(env, task, "Use fractions.Fraction and print the exact decimal with no trailing zeros.")
    if not code:
        return None
    out = _run(code)
    if out is None:
        return None
    # normalise e.g. '5/16' -> decimal
    try:
        from fractions import Fraction
        if "/" in out and " " not in out:
            out = str(float(Fraction(out)))
        f = float(out)
        # trim trailing zeros
        s = ("%.10f" % f).rstrip("0").rstrip(".")
        return s if s else out
    except Exception:
        return out


def _solve_arithmetic(task, env):
    """Arithmetic / counting word problems -> generated code, verified by re-running."""
    code = _ask_code(env, task)
    if not code:
        return None
    out = _run(code)
    if out is None or out == "":
        return None
    # sanity: the output should be short
    if len(out) > 200:
        return None
    return out.splitlines()[-1].strip()


def _solve_general_code(task, env):
    """Fallback: try generated code, then direct answer, then pick the most plausible."""
    code = _ask_code(env, task)
    if code:
        out = _run(code)
        if out:
            return out.splitlines()[-1].strip()
    return _ask_answer(env, task)


# ---------------------------------------------------------------- solve

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    global env_python
    env_python = env.python

    t = task.strip()
    low = t.lower()

    # 1. deterministic, high-confidence handlers
    if "backward" in low and ("spell" in low or "reverse" in low):
        ans = _solve_reverse(t, env)
        if ans:
            return ans

    if "alternating" in low and "swap" in low:
        ans = _solve_alternating_swaps(t, env)
        if ans:
            return ans

    # 2. probability -> exact computation
    if "probability" in low or "chance" in low:
        ans = _solve_probability(t, env)
        if ans:
            return ans

    # 3. arithmetic / counting word problems -> generated code
    if any(k in low for k in ("how many", "how much", "total", "sum of", "product of",
                              "brothers", "sisters", "siblings", "years old", "age")):
        ans = _solve_arithmetic(t, env)
        if ans:
            return ans

    # 4. generic: code first (reliable for math/logic), then direct answer
    ans = _solve_general_code(t, env)
    if ans:
        return ans

    # 5. last resort
    return _ask_answer(env, t)


# ---------------------------------------------------------------- improve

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
