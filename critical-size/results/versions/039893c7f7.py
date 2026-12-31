
"""Version 3: a general solver that writes and runs Python programs, with verification and repair."""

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


def _clean(reply):
    """Strip code fences / leading prose from a model reply."""
    if reply is None:
        return ""
    r = reply.strip()
    if FENCE in r:
        try:
            body = r.split(FENCE, 1)[1]
            if body.startswith("python"):
                body = body[len("python"):]
            body = body.split(FENCE, 1)[0]
            r = body.strip()
        except Exception:
            pass
    return r


def _run(env, code, stdin=""):
    try:
        res = env.python(code, stdin)
        out = (res.get("stdout") or "").strip()
        err = (res.get("stderr") or "").strip()
        return out, err
    except Exception as e:
        return "", str(e)


def _looks_like_code(text):
    """Rough check whether a reply looks like a Python program rather than an answer."""
    if not text:
        return False
    markers = ("import ", "def ", "print(", "for ", "while ", " = ", "if ", "return ")
    return any(m in text for m in markers)


def solve(task, env):
    """Answer one task by asking the small model to write a program, then running it."""
    calls = 0

    # Step 1: ask for a short Python program that prints the answer.
    prog_prompt = (
        "Write a short Python 3 program (standard library only) that computes the answer to the task below "
        "and prints ONLY the final answer to stdout, with no extra text.\n"
        "Use exact integer / Fraction arithmetic where relevant. Do not hardcode the answer.\n"
        "If the task asks for a probability, print a reduced fraction or a decimal as requested.\n"
        "If the task asks for a list, print it exactly in the requested format.\n"
        "Reply with only a ```python code block.\n\n"
        "TASK:\n" + task
    )
    reply = env.small(prog_prompt, temperature=0.0, max_tokens=400)
    calls += 1
    code = _clean(reply)

    out, err = "", ""
    if code and not _looks_like_code(code) and len(code) < 200:
        # Model answered directly instead of writing a program.
        out = code
    elif code:
        out, err = _run(env, code)

    # Step 2: if the program failed or produced nothing, ask the model to fix it.
    if (not out) and code and calls < 3:
        fix_prompt = (
            "This Python program failed or printed nothing. Fix it so it prints the correct final answer.\n"
            "Reply with only a ```python code block.\n\n"
            "TASK:\n" + task + "\n\nPROGRAM:\n" + code + "\n\nERROR:\n" + (err or "no output")
        )
        reply2 = env.small(fix_prompt, temperature=0.0, max_tokens=400)
        calls += 1
        code2 = _clean(reply2)
        if code2:
            out, err = _run(env, code2)

    # Step 3: if we still have nothing, try a direct answer.
    if not out and calls < 3:
        direct_prompt = (
            "Answer the task below. If it is arithmetic, compute it carefully step by step, "
            "then reply with ONLY the final answer (no explanation, no code fence).\n\n"
            "TASK:\n" + task
        )
        reply3 = env.small(direct_prompt, temperature=0.0, max_tokens=400)
        calls += 1
        out = _clean(reply3)

    return out.strip()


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
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
