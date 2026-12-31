
"""Version 2: more robust prompting, code extraction, retries, and answer cleanup."""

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


def _extract_code(reply):
    """Pull Python code out of a small-model reply."""
    parts = reply.split(FENCE + "python")[1:]
    cands = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in cands:
        b = b.strip()
        if b.startswith(FENCE):
            b = b.strip("`").lstrip("python").strip()
        try:
            compile(b, "task.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    # Last resort: try to grab indented code-looking lines.
    return reply.strip()


def _clean(ans):
    """Tidy a raw stdout answer: strip quotes, reduce fractions, ints."""
    a = ans.strip().strip('"').strip("'").strip()
    # Reduce a fraction like 6/6 -> 1, 707/2704 stays.
    if "/" in a:
        parts = a.split("/")
        if len(parts) == 2:
            try:
                from fractions import Fraction

                f = Fraction(parts[0].strip(), parts[1].strip())
                if f.denominator == 1:
                    return str(f.numerator)
                return "{}/{}".format(f.numerator, f.denominator)
            except (ValueError, ZeroDivisionError):
                pass
    # Plain decimal that is integral, e.g. "7.0" -> "7".
    try:
        f = float(a)
        if f == int(f) and abs(f) < 1e15 and "." in a:
            return str(int(f))
    except ValueError:
        pass
    return a


_PROG_PROMPT = (
    "Write a short Python 3 program (standard library only, no input()) that "
    "computes the answer to the TASK below and prints EXACTLY the final answer "
    "to stdout — one line, nothing else, no labels or explanations.\n"
    "Rules:\n"
    "- If the task gives text to transform (decrypt, decode, count words in, "
    "etc.), process the ENTIRE given text and print the full result.\n"
    "- For probabilities or counts, enumerate possibilities exactly when "
    "feasible and print an exact reduced fraction using fractions.Fraction "
    "(format 'num/den').\n"
    "- For puzzles with small search spaces, brute-force them in code rather "
    "than trusting a formula; double-check edge cases (e.g. is -1 truly "
    "impossible, or just your assumption?).\n"
    "- Print the answer in the exact format the task requests.\n"
    "- Print the value directly; never print a placeholder.\n\n"
    "TASK:\n"
)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prog_prompt = _PROG_PROMPT + task
    small_calls = 0
    py_calls = 0

    code = _extract_code(env.small(prog_prompt, temperature=0.0, max_tokens=400))
    small_calls += 1

    attempts = [code]
    best = ""
    for attempt in attempts:
        if py_calls >= 6:
            break
        out = env.python(attempt)
        py_calls += 1
        ans = (out.get("stdout") or "").strip()
        err = (out.get("stderr") or "").strip()
        if ans and not err:
            best = ans
            break
        if ans and err:
            # Something printed but warnings/errors also occurred; keep as
            # candidate but try to fix.
            if not best:
                best = ans
        if small_calls < 3:
            retry = _extract_code(env.small(
                prog_prompt + "\n\nYour previous program failed.\nCODE:\n"
                + attempt[:600] + "\nSTDERR:\n" + err[:300]
                + "\nWrite a corrected full program.",
                temperature=0.0, max_tokens=400))
            small_calls += 1
            attempts.append(retry)

    if best:
        return _clean(best)

    # Fallback: ask the small model directly for the answer.
    direct = env.small(
        "Answer this task. Reply with ONLY the final answer in the exact "
        "format requested, no explanation.\n\nTASK:\n" + task,
        temperature=0.0, max_tokens=400)
    return _clean(direct.strip())


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: "
        + str(r.get("got", r.get("error", ""))) for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one "
        "Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have "
        "not seen, so improve the general method.\n"
        "Keep the general strategy: solve() asks the small model to write a "
        "Python program that computes the answer, runs it with env.python, "
        "and returns its stdout. Fix any bugs you see and improve robustness "
        "(prompting, code extraction, retries, answer formatting, fallbacks). "
        "Do not exceed 3 env.small calls or 6 env.python calls per task.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE
        + "python code block."
    )
    return extract(env.big(prompt))
