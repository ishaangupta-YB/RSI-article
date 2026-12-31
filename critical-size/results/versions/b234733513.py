
"""Version 3: better answer-line selection, numeric normalization, stronger prompt."""

FENCE = "`" * 3


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def _extract_code(reply):
    """Pull Python code out of a small-model reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        text = reply.strip()
        # Strip a bare ``` fence pair if present without the word python.
        if text.startswith(FENCE):
            text = text.strip(FENCE).strip()
        if text.startswith(("def ", "import ", "from ", "print", "class ")):
            try:
                compile(text, "task.py", "exec")
                return text
            except (SyntaxError, ValueError):
                pass
        return text
    cands = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in cands:
        b = b.strip()
        try:
            compile(b, "task.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return reply.strip()


def _norm(ans):
    """Normalize a numeric-looking answer: 981.0 -> 981, 723.00 -> 723."""
    a = ans.strip()
    if len(a) >= 2 and a[0] == a[-1] and a[0] in "\"'":
        a = a[1:-1].strip()
    try:
        f = float(a)
        if f == int(f) and abs(f) < 1e15 and "e" not in a.lower():
            return str(int(f))
    except (ValueError, OverflowError):
        pass
    return a


def _clean(stdout):
    """Pick the answer line from program stdout."""
    if not stdout or not stdout.strip():
        return ""
    lines = [l.strip() for l in stdout.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    # A line containing " = " is usually an explanation, not the answer.
    # Prefer the last line that does not look like a derivation.
    if "=" in ans:
        for l in reversed(lines):
            if "=" not in l:
                ans = l
                break
    # Drop common label prefixes.
    low = ans.lower()
    for pref in ("answer:", "answer ", "result:", "output:"):
        if low.startswith(pref):
            ans = ans[len(pref):].strip()
    return _norm(ans)


def _prog_prompt(task):
    return (
        "Write a short Python 3 program (standard library only, no input()) that "
        "COMPUTES the answer to the task below and prints it.\n"
        "STRICT REQUIREMENTS:\n"
        "- The program must print exactly one line: the final answer, and nothing else.\n"
        "- Print integers as plain integers (never 723.0; use int() or // when needed).\n"
        "- Follow the task's formatting instructions EXACTLY and LITERALLY: if it says "
        "'reduced fraction', print e.g. 31/120 (use fractions.Fraction, never a decimal); "
        "if it says 'comma-separated list of words with a space after the comma', print "
        "'a, b, c' with ', ' between items; if it says lowercase hex or base-N digits, "
        "match that exactly.\n"
        "- Do the actual computation in code (loops, itertools, math), never hardcode a "
        "guessed answer.\n"
        "- Do not print explanations, labels, units, equal signs, or surrounding quotes.\n\n"
        "TASK:\n" + task
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = _prog_prompt(task)
    code = _extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    out = env.python(code)
    ans = _clean(out.get("stdout"))
    if ans and not (out.get("stderr") or "").strip():
        return ans
    # Retry with the error / problem shown.
    detail = (out.get("stderr") or "").strip()[-400:]
    if not detail:
        detail = "the program printed nothing (or only whitespace)"
    retry = _extract_code(env.small(
        prompt + "\n\nYour previous attempt failed.\nPROBLEM:\n" + detail +
        "\nRemember: print exactly one line, the final answer, in the exact format "
        "the task requests, as a plain value with no labels or quotes. Write a "
        "corrected complete program.",
        temperature=0.0, max_tokens=400))
    out2 = env.python(retry)
    ans2 = _clean(out2.get("stdout"))
    if ans2 and not (out2.get("stderr") or "").strip():
        return ans2
    # Last resort: ask the small model directly for the answer.
    direct = env.small(
        "Answer this task. Reply with ONLY the final answer, exactly in the format "
        "the task requests, with no explanation, no quotes, no extra text.\n\nTASK:\n" + task,
        temperature=0.0, max_tokens=400).strip()
    d = _clean(direct)
    return d or ans2 or ans


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Keep the general strategy: solve() asks the small model to write a Python program that computes the answer, runs it with env.python, and returns its stdout. Fix any bugs you see and improve robustness (prompting, code extraction, retries, answer formatting, fallbacks). Do not exceed 3 env.small calls or 6 env.python calls per task.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
