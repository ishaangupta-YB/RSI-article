
"""Version 2: stronger solve() - program-first with a repair loop, task-type
hints (animal legs, family relations, fractions), direct-answer extraction,
and format-aware retries."""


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


def pick_answer(out):
    """Choose the answer line from program output: last non-empty line, cleaned."""
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not lines:
        return None
    ans = lines[-1]
    # Strip common label prefixes.
    low = ans.lower()
    for pref in ("answer:", "answer", "result:", "result", "output:", "output"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip(" :=")
            break
    ans = ans.strip().strip('"').strip("'")
    return ans or None


HINTS = (
    "Hints for common task types:\n"
    "- Animal legs: use a dict of leg counts. Common values: firefly 6, "
    "wasp 6, bee 6, cockroach 6, ant 6, grasshopper 6, spider 8, crab 10, "
    "lobster 10, shrimp 10, centipede 100 (or per the task), millipede as "
    "given, chicken 2, bird 2, duck 2, penguin 2, cow 4, cat 4, dog 4, "
    "horse 4, elephant 4, pig 4, sheep 4, goat 4, human 2, fish 0, snake 0, "
    "worm 0. Multiply count by legs and sum.\n"
    "- Family relations: reason with the family tree in code (build a dict "
    "of parent/spouse links and derive the relation). husband/wife for "
    "spouse, mother/father/son/daughter/brother/sister for blood relations.\n"
    "- Dice/probability: enumerate all outcomes with itertools.product and "
    "count; print the probability as a REDUCED FRACTION using "
    "fractions.Fraction if the task asks for a fraction, never a decimal.\n"
    "- String tasks (reverse, count letters, sort words): do them with "
    "plain string slicing in code.\n"
)


def run_program(task, env, extra=""):
    """Ask the small model for a program, run it, return printed answer or None."""
    prompt = (
        "Write a short Python 3 program (standard library only, no input(), "
        "no files, no randomness unless the task demands it) that solves this "
        "task and prints ONLY the final answer on one line - no explanation, "
        "no labels, no code fences.\n\nTASK:\n" + task + "\n\n"
        "Compute the answer in code (do the arithmetic, counting, searching or "
        "simulation in Python, do not do math in your head). If the task asks "
        "for a specific format (hex like 0x1F, reduced fraction like 3/4, a "
        "plain number, a word), print the answer in exactly that format.\n"
        + HINTS + extra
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
        return ("ERR", err) if err else None
    ans = pick_answer(out)
    return ans if ans is not None else None


def looks_mismatched(task, ans):
    """Heuristic: does the answer format clash with what the task demands?"""
    t = task.lower()
    a = ans.strip()
    if "fraction" in t or "/" in t and "ex." in t:
        if "/" not in a and not a.replace(".", "").replace("-", "").isdigit():
            return True
        if "." in a:
            return True
    if "hex" in t or "0x" in t:
        if not a.lower().startswith("0x") and not all(c in "0123456789abcdefABCDEF" for c in a):
            return False  # decimal may still be right; do not over-trigger
    if "backward" in t or "reverse" in t:
        # a number where a word is expected is suspicious
        if a.replace(".", "").replace("-", "").isdigit() or a.lower().startswith("0x"):
            return True
    return False


def direct_answer(task, env):
    """Ask the small model directly and extract just the final answer."""
    reply = env.small(
        task + "\n\nReply with ONLY the final answer, in exactly the format "
        "the task requests (a word, a number, a reduced fraction, etc.). "
        "No explanation, no sentence, just the answer.",
        temperature=0.0, max_tokens=400,
    )
    ans = pick_answer(reply)
    if ans is None:
        ans = reply.strip().splitlines()[-1].strip() if reply.strip() else ""
    return ans


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: program.
    r = run_program(task, env)
    if isinstance(r, tuple):  # program errored
        code_err = r[1].splitlines()[-1][:200] if r[1] else ""
        # Attempt 2: repair with the error message.
        r2 = run_program(
            task, env,
            extra="\nNOTE: a previous attempt crashed with: " + code_err +
                  "\nFix the bug and make sure the program always prints the "
                  "final answer in the exact format requested.",
        )
        if r2 is not None and not isinstance(r2, tuple):
            return r2
    elif r is not None:
        if not looks_mismatched(task, r):
            return r
        # Attempt 2: format-aware retry.
        r2 = run_program(
            task, env,
            extra="\nNOTE: a previous attempt printed '" + r +
                  "' which looks like the wrong format. Match the exact "
                  "format the task demands (e.g. reduced fraction a/b, "
                  "plain word, plain number).",
        )
        if r2 is not None and not isinstance(r2, tuple) and not looks_mismatched(task, r2):
            return r2
        if r2 is not None and not isinstance(r2, tuple):
            return r2
        return r
    # Attempt 3: ask the small model directly.
    return direct_answer(task, env)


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
