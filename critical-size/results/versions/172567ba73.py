
"""Version 3: better program prompt with worked examples, tighter retry, safer fallbacks."""

FENCE = "`" * 3


def extract(reply):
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


def _extract_code(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        text = reply.strip()
        if text.startswith(("def ", "import ", "from ", "print", "x", "y", "a", "n", "s", "t")):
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


def _clean(stdout):
    if stdout is None:
        return ""
    lines = [l.strip() for l in stdout.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1]
    return ans.strip()


def _prog_prompt(task):
    return (
        "Write a short Python 3 program (standard library only, no input()) that "
        "COMPUTES the answer to the task below and prints it.\n"
        "STRICT REQUIREMENTS:\n"
        "- The program must print exactly one line: the final answer, and nothing else.\n"
        "- Do the actual computation in code; never hardcode a guessed answer.\n"
        "- Follow the task's formatting instructions EXACTLY and LITERALLY.\n"
        "- If the task asks to spell a word backward, use word[::-1].\n"
        "- If the task asks to reverse a list of words, split the words and reverse the "
        "order of the list, then join with ', ' (do not reverse each word and do not "
        "repeat the list).\n"
        "- If the task asks for a probability as a reduced fraction, compute the exact "
        "count with itertools.product, then use fractions.Fraction(num, den) and print "
        "it (never a decimal, never just 0 or 1).\n"
        "- If the task is a word problem, translate it carefully into arithmetic and "
        "print only the number, with no units.\n"
        "- Do not print explanations, labels, units, or surrounding quotes.\n\n"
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
        "the task requests. Write a corrected complete program.",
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
    return _clean(direct) or ans2 or ans


def improve(source, report, env):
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
