
"""Version 3: write programs, verify them against the task, and compute answers in code."""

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


def extract_code(reply):
    """Pull a python code block out of a model reply (loose)."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body.strip()
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body.strip()
    return reply.strip()


def _clean(ans):
    """Normalize a candidate answer string."""
    if ans is None:
        return None
    s = str(ans).strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1].strip()
    return s


def _run(code, env, stdin=""):
    """Run code with env.python, returning (ok, stdout, stderr)."""
    try:
        r = env.python(code, stdin)
    except Exception as e:  # noqa
        return False, "", str(e)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    return (not err), out, err


PROG_PROMPT = (
    "Write a short, correct Python 3 program that prints the answer to the "
    "problem below. The program must read nothing from stdin and print only "
    "the final answer (no explanation, no extra text). Use the standard "
    "library only.\n"
    "Hints: for counting letters, use a loop or str.count; for base "
    "conversion, implement it yourself (do not rely on int(x, base) for "
    "bases > 36); for dice/probability, enumerate all outcomes with "
    "itertools.product and use fractions.Fraction; for family relations, "
    "build a graph of the stated facts and answer from it; for word "
    "problems, compute with code rather than mental arithmetic.\n\n"
    "PROBLEM:\n{task}\n\n"
    "Reply with only the Python program in one ```python code block."
)

FIX_PROMPT = (
    "The following Python program was meant to solve the problem but failed.\n\n"
    "PROBLEM:\n{task}\n\nPROGRAM:\n{code}\n\nSTDERR:\n{err}\nSTDOUT:\n{out}\n\n"
    "Write a corrected Python 3 program that prints only the final answer. "
    "Reply with only the program in one ```python code block."
)

DIRECT_PROMPT = (
    "Solve the problem below carefully. Think step by step, then on the "
    "last line output exactly the final answer with no extra words.\n\n"
    "PROBLEM:\n{task}\n\n"
    "End your reply with a line of the form:\nANSWER: <final answer>"
)


def _ask_program(task, env):
    reply = env.small(PROG_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
    return extract_code(reply)


def _ask_direct(task, env):
    reply = env.small(DIRECT_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
    if "ANSWER:" in reply:
        return _clean(reply.rsplit("ANSWER:", 1)[1].splitlines()[0])
    lines = [l for l in reply.strip().splitlines() if l.strip()]
    return _clean(lines[-1]) if lines else None


def _looks_like_answer(out, task):
    """Heuristic: does the program's output plausibly answer the task?"""
    if not out:
        return False
    lines = [l for l in out.strip().splitlines() if l.strip()]
    if not lines:
        return False
    last = lines[-1].strip()
    # Reject outputs that just echo the problem statement.
    if last and last in task:
        return False
    # Reject outputs that are clearly explanations.
    if len(last.split()) > 12 and not any(c.isdigit() for c in last):
        return False
    return True


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    calls = 0
    outputs = []

    # Attempt 1: write a program and run it.
    code1 = _ask_program(task, env)
    calls += 1
    ok, out, err = _run(code1, env)
    if ok and _looks_like_answer(out, task):
        return _clean(out.splitlines()[-1])
    outputs.append(out)

    # Attempt 2: fix the program using the error/output.
    code2 = None
    if calls < 3:
        reply = env.small(
            FIX_PROMPT.format(task=task, code=code1, err=err, out=out),
            temperature=0.0, max_tokens=400,
        )
        code2 = extract_code(reply)
        calls += 1
        ok2, out2, err2 = _run(code2, env)
        if ok2 and _looks_like_answer(out2, task):
            return _clean(out2.splitlines()[-1])
        outputs.append(out2)

    # Attempt 3: reason directly.
    if calls < 3:
        ans = _ask_direct(task, env)
        calls += 1
        if ans:
            return ans

    # Last resort: return the best-looking program output.
    for o in reversed(outputs):
        if o:
            return _clean(o.splitlines()[-1])
    return ""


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
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
