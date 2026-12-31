
"""Version 2: stronger program-generation prompt (exact output format, no
explanations, Fraction for probabilities), error-aware retry, and a direct
small-model fallback. Arithmetic is still always done by env.python."""


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    fence = "`" * 3
    parts = reply.split(fence + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(fence + "python").join(parts).rsplit(fence, 1)[0]] + [
        p.split(fence, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a runnable Python program out of a model reply."""
    fence = "`" * 3
    if fence in reply:
        parts = reply.split(fence)
        for i in range(1, len(parts), 2):
            b = parts[i]
            if b.startswith("python"):
                b = b[len("python"):]
            b = b.strip("\n").strip()
            try:
                compile(b, "prog.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    r = reply.strip()
    if r.startswith(fence):
        r = r.lstrip(fence)
        if r.startswith("python"):
            r = r[len("python"):]
        r = r.rsplit(fence, 1)[0]
    try:
        compile(r, "prog.py", "exec")
        return r
    except (SyntaxError, ValueError):
        return None


def format_hints(task):
    """Detect required output formats from the task text."""
    t = task.lower()
    hints = []
    if "fraction" in t or "odds" in t or "probability" in t:
        hints.append(
            "If the answer is a probability or odds, compute it EXACTLY with "
            "fractions.Fraction (never floats) and print it as 'num/den' "
            "reduced, e.g. print(f) where f = Fraction(...). If asked for a "
            "percentage, print the number followed by %."
        )
    if "comma" in t:
        hints.append(
            "If the answer is a list, print items joined exactly as the task "
            "specifies (e.g. ', ' with a space after each comma)."
        )
    if "backward" in t or "reverse" in t or "spell" in t or "anagram" in t:
        hints.append(
            "For word/string manipulation, build the answer with Python string "
            "operations ([::-1], split, join) - never guess by hand."
        )
    if "how many" in t or "count" in t or "total" in t:
        hints.append(
            "For counting problems, define the data as Python structures "
            "(lists/dicts) and compute the total in code."
        )
    if "hex" in t or "0x" in t:
        hints.append("For hex answers, print hex(n) exactly as requested.")
    if "binary" in t:
        hints.append("For binary answers, print bin(n) or format as requested.")
    return " ".join(hints)


def run_program(task, env, extra=""):
    """Ask the small model for a program, run it, return printed answer or None."""
    prompt = (
        "Write a short Python 3 program (standard library only, no input(), "
        "no files, no randomness unless the task demands it) that solves this "
        "task and prints the final answer.\n\nTASK:\n" + task + "\n\n"
        "STRICT RULES:\n"
        "1. The program's ONLY output must be the final answer: exactly one "
        "print() call of the answer alone. NEVER print the task, the question, "
        "explanations, labels, units the task didn't ask for, or 'The answer "
        "is ...'. No code comments are printed, obviously.\n"
        "2. Do ALL arithmetic, counting, string manipulation, searching and "
        "simulation in Python code. Do not do any math in your head.\n"
        "3. Print the answer in EXACTLY the format the task requests (plain "
        "number, reduced fraction like 3/4, comma-separated list, a word, "
        "hex, etc.). Match capitalization and separators exactly.\n"
        "4. If the task gives a list of items, embed that list literally in "
        "the code as data, then compute on it.\n"
        + format_hints(task) + " " + extra
    )
    code = extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    if not code:
        return None
    try:
        r = env.python(code)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if not out:
        return None
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not lines:
        return None
    ans = lines[-1]
    # Reject answers that look like explanations rather than a bare answer.
    if len(lines) > 1 and len(ans) > 200:
        return None
    low = ans.lower()
    if low.startswith(("the answer", "answer:", "output:", "result:")):
        return None
    return ans


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    ans = run_program(task, env)
    if ans is not None:
        return ans
    # One retry, telling the model what went wrong.
    ans = run_program(
        task, env,
        extra="NOTE: a previous attempt failed to produce a clean answer. "
              "Double-check the logic and the exact required output format, "
              "and make sure the program prints ONLY the final answer on one "
              "line with a single print().",
    )
    if ans is not None:
        return ans
    # Fallback: ask the small model directly, demanding just the answer.
    return env.small(
        "Answer this task. Reply with ONLY the final answer, nothing else - "
        "no explanation, no restating the question, no 'The answer is'.\n\n"
        + task,
        temperature=0.0, max_tokens=400,
    ).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: "
        + str(r["got"]) for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "The current solve() asks a small model to write a Python program, runs it with "
        "env.python, and falls back to asking the small model directly. Keep that "
        "strength (never trust the small model's mental arithmetic), but fix whatever "
        "made tasks below fail: wrong output format, program errors, bad code "
        "extraction, or tasks that need a different strategy.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Limits per task: at most 3 env.small calls "
        "(400 tokens each), at most 6 env.python runs.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one " + "`" * 3 + "python code block."
    )
    return extract(env.big(prompt))
