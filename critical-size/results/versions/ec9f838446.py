
"""Version 3: better code extraction, case/format fidelity, retry with prior code, verify pass."""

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


def _extract_code(reply):
    """Pull Python code out of a small-model reply, tolerating many fence styles."""
    # Try ```python ... ``` blocks, then bare ``` ... ``` blocks, then raw text.
    cands = []
    for tag in (FENCE + "python", FENCE):
        parts = reply.split(tag)[1:]
        if parts:
            cands.append(tag.join(parts).rsplit(FENCE, 1)[0])
            cands.extend(p.split(FENCE, 1)[0] for p in parts)
    text = reply.strip()
    cands.append(text)
    if text.startswith(("def ", "import ", "from ", "print", "ans")):
        cands.insert(0, text)
    for b in cands:
        b = b.strip()
        if not b:
            continue
        try:
            compile(b, "task.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return text


def _clean(stdout):
    """Extract the answer line from program stdout."""
    if stdout is None:
        return ""
    lines = [l.strip() for l in stdout.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]  # the final print is the answer; earlier lines are noise
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1]
    # A trailing period on a bare number / short token is almost never wanted.
    if ans.endswith(".") and not ans.endswith("..."):
        rest = ans[:-1]
        try:
            float(rest)
            ans = rest
        except ValueError:
            pass
    return ans.strip()


def _prog_prompt(task):
    return (
        "Write a short Python 3 program (standard library only, no input()) that "
        "COMPUTES the answer to the task below and prints it.\n"
        "STRICT REQUIREMENTS:\n"
        "- The program must print exactly one line: the final answer, and nothing else.\n"
        "- First restate the given data as Python variables, then compute the answer with "
        "code (loops, itertools, math, fractions, string ops). Never hardcode a guessed "
        "answer; never do arithmetic in your head - put it in the code.\n"
        "- Double-check the arithmetic and logic before printing.\n"
        "- Follow the task's formatting instructions EXACTLY and LITERALLY: if it says "
        "'reduced fraction', print e.g. 31/120 (use fractions.Fraction, never a decimal); "
        "if it says a comma-separated list, use ', ' between items; if it says one word or "
        "a number, print only that.\n"
        "- PRESERVE CAPITALIZATION: if the task gives text in UPPERCASE (e.g. a cipher to "
        "decrypt), the answer must be in the same case. Never lowercase or uppercase text "
        "the task did not ask you to change.\n"
        "- Do not print explanations, labels, units, sentences, or surrounding quotes.\n\n"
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
    # Retry with the error / problem shown, including the previous code for context.
    detail = (out.get("stderr") or "").strip()[-400:]
    if not detail:
        detail = "the program printed nothing (or only whitespace)"
    retry = _extract_code(env.small(
        prompt + "\n\nYour previous attempt failed.\nYOUR PREVIOUS CODE:\n" + code[:800] +
        "\nPROBLEM:\n" + detail +
        "\nWrite a corrected complete program. Print exactly one line: the final answer "
        "in the exact format the task requests.",
        temperature=0.0, max_tokens=400))
    out2 = env.python(retry)
    ans2 = _clean(out2.get("stdout"))
    if ans2 and not (out2.get("stderr") or "").strip():
        return ans2
    # Last resort: ask the small model directly for the answer.
    direct = env.small(
        "Answer this task. Reply with ONLY the final answer, exactly in the format the "
        "task requests: no explanation, no quotes, no label, no trailing period, same "
        "capitalization as the task's text.\n\nTASK:\n" + task,
        temperature=0.0, max_tokens=400).strip()
    return _clean(direct) or ans2 or ans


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
