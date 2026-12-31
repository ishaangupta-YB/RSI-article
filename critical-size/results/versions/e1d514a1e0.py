
"""Version 2: solve() has the small model write a Python program that computes
the answer, runs it with env.python, retries once with the error message, and
only then falls back to asking the small model directly."""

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
    """Trim a raw answer to a short final-answer string."""
    text = text.strip()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines: return ""
    return lines[-1]


def _blocks(reply):
    parts = reply.split(FENCE + "python")[1:]
    blocks = []
    for p in parts:
        b = p.split(FENCE, 1)[0]
        if b.strip(): blocks.append(b)
    if not blocks and reply.strip():
        blocks = [reply]
    return blocks


def _run_first(blocks, env):
    """Try each candidate block; return (answer, error) of the first that runs."""
    last_err = ""
    for b in blocks:
        try:
            out = env.python(b)
        except Exception as e:
            last_err = str(e)
            continue
        stdout = (out.get("stdout") or "").strip()
        err = (out.get("stderr") or "").strip()
        if stdout:
            return _clean(stdout), ""
        last_err = err or "program printed nothing"
    return None, last_err


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    code_prompt = (
        "Write a self-contained Python 3 program (standard library only) that "
        "computes the answer to the task below and prints ONLY the final answer "
        "with print() — no explanation, no labels, no units, no extra text.\n"
        "Guidelines:\n"
        "- Do arithmetic with code, never in your head. Use fractions.Fraction "
        "for exact probabilities and reduce them; print a fraction like 5227/18000 "
        "if the task asks for a probability as a fraction.\n"
        "- For word problems, encode every fact from the task as a variable or "
        "data in the code, then compute.\n"
        "- For counting problems (legs, objects, people), enumerate the items "
        "explicitly in a list and count with code.\n"
        "- For spelling tasks (reverse a word, count letters), do it with string "
        "operations in code, not by hand.\n"
        "- For puzzles about people and relationships, model them with code "
        "(lists/sets) and derive the answer.\n"
        "- Print the answer in the exact format the task requests.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in one ```python code block."
    )
    reply = env.small(code_prompt, max_tokens=400)
    answer, err = _run_first(_blocks(reply), env)
    if answer is not None:
        return answer
    # Retry once, feeding the error back to the small model.
    if err:
        fix_prompt = (
            "The following program failed:\n" + reply[:1200] +
            "\n\nError: " + err[:400] +
            "\n\nTask it must answer:\n" + task +
            "\n\nWrite a corrected, simpler, self-contained Python 3 program "
            "(standard library only) that prints ONLY the final answer with "
            "print(). Reply with it in one ```python code block."
        )
        reply2 = env.small(fix_prompt, max_tokens=400)
        answer, _ = _run_first(_blocks(reply2), env)
        if answer is not None:
            return answer
    # Final fallback: ask the small model directly.
    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        max_tokens=400,
    )
    return _clean(direct)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The small model is weak at arithmetic and spelling but decent at writing short Python programs, so solve() should usually have it write a program that computes the answer, run that with env.python, and only fall back to answering directly.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
