
"""Version 1: a self-improving agent. Uses the small model to write code, runs it, and checks."""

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


def _clean(text):
    """Strip common wrappers from a small model's answer."""
    if text is None: return ""
    t = text.strip()
    if t.startswith(FENCE):
        # take first fenced block content
        body = t.split("\n", 1)[1] if "\n" in t else ""
        t = body.rsplit(FENCE, 1)[0].strip()
    # drop leading labels like "Answer:" / "Final answer:"
    for pre in ("Final answer:", "Answer:", "Result:", "Output:"):
        if t.lower().startswith(pre.lower()):
            t = t[len(pre):].strip()
    # drop surrounding quotes/backticks
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'`":
        t = t[1:-1].strip()
    return t


def _ask(task, env, instruction):
    """One small-model call with a strict instruction. Returns cleaned text."""
    prompt = task + "\n\n" + instruction
    try:
        return _clean(env.small(prompt, temperature=0.0, max_tokens=400))
    except Exception:
        return ""


def _code_then_run(task, env, instruction, stdin=""):
    """Ask the small model for a Python program, run it, return stdout trimmed."""
    reply = env.small(
        task + "\n\n" + instruction +
        "\n\nWrite a complete Python 3 program that prints ONLY the final answer "
        "(no explanation, no markdown). Use only the standard library.",
        temperature=0.0, max_tokens=400,
    )
    if not reply: return ""
    code = reply
    if FENCE in code:
        # extract first fenced block (with or without language tag)
        seg = code.split(FENCE, 2)
        if len(seg) >= 3:
            body = seg[1]
            if "\n" in body:
                first_line, rest = body.split("\n", 1)
                if first_line.strip().isalpha() or first_line.strip() == "":
                    body = rest
            code = body.rsplit(FENCE, 1)[0]
    try:
        res = env.python(code, stdin=stdin)
    except Exception:
        return ""
    out = (res.get("stdout") or "").strip()
    if res.get("stderr") and not out:
        return ""
    # take the last non-empty line, in case program prints extra
    lines = [l for l in out.splitlines() if l.strip()]
    return lines[-1].strip() if lines else ""


def _looks_like_fraction(s):
    if "/" not in s: return False
    a, _, b = s.partition("/")
    return a.strip().lstrip("-").isdigit() and b.strip().isdigit()


def _looks_like_hex(s):
    t = s.strip().lower()
    if t.startswith("-"): t = t[1:]
    return t.startswith("0x") and len(t) > 2


def _is_int(s):
    t = s.strip().lstrip("-")
    return t.isdigit() and t != ""


def _direct(task, env):
    """Direct small-model answer, with a strict instruction."""
    return _ask(task, env,
                "Reply with ONLY the final answer, nothing else. "
                "No explanation, no units, no punctuation beyond what the answer needs.")


def _solve_math(task, env):
    """Ask for a Python program that computes the answer."""
    return _code_then_run(
        task, env,
        "Solve this by writing a Python program that computes the exact answer and prints it."
    )


def _solve_string(task, env):
    """Ask for a Python program that manipulates the string exactly."""
    return _code_then_run(
        task, env,
        "Solve this by writing a Python program that performs the exact string operation "
        "and prints the result."
    )


def _solve_bits(task, env):
    """Bitwise / hex arithmetic: let Python evaluate it."""
    return _code_then_run(
        task, env,
        "Evaluate the expression exactly using Python (arbitrary precision). "
        "If the answer is expected in hexadecimal, print it with the 0x prefix and a leading minus if negative."
    )


def _solve_spelling(task, env):
    """Reverse / spell words: use Python string ops, not the model's spelling."""
    return _code_then_run(
        task, env,
        "Do the string manipulation exactly with Python (e.g. s[::-1]). Print only the result."
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = task.lower()
    candidates = []

    # Decide a primary strategy from the task text.
    if any(k in t for k in ("backward", "reverse", "spell", "backwards")):
        candidates.append(lambda: _solve_spelling(task, env))
    elif any(k in t for k in ("0x", "hex", "bitwise", "signed integer", "bit depth", "two's")):
        candidates.append(lambda: _solve_bits(task, env))
    elif any(k in t for k in ("probability", "odds", "fraction", "dice", "percent", "chance")):
        candidates.append(lambda: _solve_math(task, env))
    elif any(k in t for k in ("how many", "how much", "total", "sum", "product", "calculate", "compute", "evaluate")):
        candidates.append(lambda: _solve_math(task, env))
    elif any(k in t for k in ("puzzle", "pieces", "finished", "started")):
        candidates.append(lambda: _solve_math(task, env))

    # Fallbacks.
    candidates.append(lambda: _solve_math(task, env))
    candidates.append(lambda: _direct(task, env))

    best = ""
    for i, fn in enumerate(candidates):
        if i >= 3:  # at most 3 small-model calls
            break
        try:
            ans = fn()
        except Exception:
            ans = ""
        if ans:
            best = ans
            # Heuristic: accept answers that look well-formed for the task.
            if "fraction" in t and _looks_like_fraction(ans):
                return ans
            if ("hex" in t or "0x" in t) and _looks_like_hex(ans):
                return ans
            if ("how many" in t or "total" in t or "result" in t) and _is_int(ans):
                return ans
            if any(k in t for k in ("backward", "reverse", "spell")) and ans.isalpha():
                return ans
            # Otherwise keep going to try a different strategy.
    return best


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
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
        + "\n\nKey insight: the small model is bad at arithmetic and spelling but good at writing short Python programs. "
        "So solve() should ask the small model to write a Python program that computes the answer, then run it with env.python. "
        "Categorize the task (math, string manipulation, bitwise/hex, fractions) and use the right program-writing prompt. "
        "Validate the output format (fraction, hex, integer, reversed word) and retry with a different strategy if it looks wrong. "
        "Use at most 3 small-model calls and 6 python runs.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
