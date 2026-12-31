
"""Version 2. solve() now uses a multi-strategy approach: generate and run a Python
script, get a direct step-by-step answer, and if they disagree, produce a third
candidate and take a majority vote. Handles ciphers, math, logic and text tasks."""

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


def _code_from(reply):
    """Extract Python code from a model reply."""
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python")[1].split(FENCE)[0].strip()
    if FENCE in reply:
        return reply.split(FENCE)[1].split(FENCE)[0].strip()
    return reply.strip()


def _run_code(code, env):
    """Run code and return the last non-empty stdout line, or None."""
    if not code:
        return None
    try:
        r = env.python(code)
    except Exception:
        return None
    if not r or r.get("stderr"):
        return None
    out = (r.get("stdout") or "").strip()
    if not out:
        return None
    return out.splitlines()[-1].strip()


def _final(text):
    """Pull the final answer out of a step-by-step reply."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    for line in reversed(lines):
        up = line.upper()
        if up.startswith("FINAL:") or up.startswith("ANSWER:"):
            return line.split(":", 1)[1].strip()
    return lines[-1] if lines else text.strip()


def _norm(a):
    """Light normalization for comparison."""
    if a is None:
        return None
    a = a.strip()
    a = a.strip('"').strip("'")
    while a.endswith("."):
        a = a[:-1].rstrip()
    return a.strip()


def solve(task, env):
    """
    Multi-strategy solving:
      1. Ask the small model for a Python program that computes the answer; run it.
      2. Ask the small model directly (step by step) for the answer.
      3. If the two disagree, make one more careful attempt and take a majority vote.
    """
    answers = []

    # --- Strategy A: code ---
    p1 = (
        "Task: " + task + "\n\n"
        "Write a complete Python 3 program (standard library only) that computes the answer to this task.\n"
        "Rules for the program:\n"
        "- If the task is arithmetic, a word problem with numbers, a probability, a base conversion, "
        "or anything countable: compute it exactly with code, do not hard-code a guess.\n"
        "- If the task involves a cipher or encoded text: write code that tries all plausible shifts/"
        "transformations and selects the correct one (e.g. the shift that yields real English words).\n"
        "- If the task is a string/algorithm puzzle (swaps, alternating strings, sorting, etc.): "
        "implement the algorithm correctly, including impossible cases.\n"
        "- Read the task text very carefully; use exactly the numbers and names given.\n"
        "- The program must print ONLY the final answer on the last line, with no extra text, "
        "no units unless the task asks for them."
    )
    reply = env.small(p1, temperature=0.0)
    code = _code_from(reply)
    a = _run_code(code, env)
    if a is None and code:
        # One repair attempt using the actual error message.
        try:
            r = env.python(code)
            err = (r.get("stderr") or "no output")[:300]
        except Exception:
            err = "execution failed"
        p_fix = (
            "Task: " + task + "\n\nThis program failed:\n" + code +
            "\nError:\n" + err + "\n\nRewrite it so it runs correctly and prints ONLY the final answer on the last line."
        )
        code2 = _code_from(env.small(p_fix, temperature=0.0))
        a = _run_code(code2, env)
    if a is not None:
        answers.append(_norm(a))

    # --- Strategy B: direct step-by-step answer ---
    p2 = (
        "Task: " + task + "\n\n"
        "Solve this step by step. Be very careful with arithmetic and with reading exactly "
        "what the task asks. End your reply with a line of the form:\n"
        "FINAL: <the final answer only>"
    )
    b = _final(env.small(p2, temperature=0.0))
    answers.append(_norm(b))

    if len(answers) >= 2 and answers[0] is not None and answers[0] == answers[1]:
        return answers[0]

    # --- Strategy C: a second, more careful code attempt; then majority vote ---
    p3 = (
        "Task: " + task + "\n\n"
        "Two candidate answers were produced but they disagree. Re-read the task very carefully "
        "(pay attention to every number, condition and what is actually being asked) and write a "
        "Python 3 program that computes the correct answer. Print ONLY the final answer on the last line."
    )
    c = _run_code(_code_from(env.small(p3, temperature=0.0)), env)
    if c is not None:
        answers.append(_norm(c))

    # Majority vote among the non-None answers.
    votes = [x for x in answers if x is not None]
    if votes:
        from collections import Counter
        top, n = Counter(votes).most_common(1)[0]
        if n >= 2:
            return top
        # No majority: prefer the code answers (they at least ran), then direct.
        code_answers = [x for x in (answers[0], answers[2] if len(answers) > 2 else None) if x is not None]
        if code_answers:
            return code_answers[0]
        return votes[0]

    # Last resort: plain direct answer.
    return _norm(env.small(task + "\n\nReply with only the final answer.", temperature=0.0)) or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy hints:\n"
        "- The small model is weak at arithmetic and spelling but decent at writing short Python programs, so solve() should "
        "prefer running generated code, but ALSO get an independent direct answer and compare them.\n"
        "- When the two disagree, spend the third small-model call on a careful re-read/recompute attempt and take a majority vote.\n"
        "- Keep solve() robust: never raise, always return a string; handle missing code blocks, failed runs, and empty output.\n"
        "- Make the code-generation prompts cover many task kinds: word problems, ciphers (try all shifts), string algorithms, "
        "probability, base conversions, logic puzzles.\n"
        "- Keep improve() passing the full doc and current file to env.big, and keep the extract() helper.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
