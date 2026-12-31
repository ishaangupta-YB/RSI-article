
"""Version 1: classify the task; for math/code tasks have the small model write
a Python program, run it, and return its printed answer. Keep improve() robust."""

FENCE = "`" * 3
ANS = "FINAL_ANSWER:"


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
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


def _strip_md(text):
    t = text.strip()
    if t.startswith("```"):
        t = t[3:]
        if t.lower().startswith("python"):
            t = t[6:]
        if t.rstrip().endswith("```"):
            t = t.rstrip()[:-3]
    return t.strip()


def _run_code(code):
    """Run a program, return its stdout as a clean string (or None)."""
    try:
        out = env_python_run(code)
    except Exception:
        return None
    if out is None:
        return None
    s = out.strip()
    if not s:
        return None
    return s


def env_python_run(code):
    # late-bound; set in solve
    raise RuntimeError("no env")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    global env_python_run
    env_python_run = lambda code: _run(env, code)

    # 1) ask the small model to solve it by writing a short Python program
    prompt = (
        "You will be graded on the exact final answer. "
        "Solve the task below. If it involves arithmetic, counting, probability, "
        "conversions, or any computation, write a short Python program that prints "
        "ONLY the final answer (no labels, no explanation). "
        "If it needs no computation, just give the answer. "
        "End your reply with a line: FINAL_ANSWER: <answer>\n\n"
        "TASK:\n" + task
    )
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
    except Exception:
        reply = ""

    # 2) if there is a python block, run it and trust its output
    code = _code_block(reply)
    if code:
        out = _run_code(code)
        if out:
            return out.strip()

    # 3) fall back to the FINAL_ANSWER line or the last non-empty line
    ans = _last_answer(reply)
    if ans:
        return ans

    # 4) last resort: direct ask
    try:
        return env.small(task + "\n\nReply with only the final answer.", max_tokens=60).strip()
    except Exception:
        return ""


def _run(env, code):
    try:
        res = env.python(code, stdin="")
        return res.get("stdout", "")
    except Exception:
        return None


def _code_block(text):
    if not text:
        return None
    # fenced blocks
    parts = text.split(FENCE + "python")
    if len(parts) > 1:
        for p in parts[1:]:
            b = p.split(FENCE, 1)[0]
            b = b.strip()
            if b:
                return b
    # bare ``` blocks
    parts = text.split(FENCE)
    if len(parts) > 1:
        for b in parts[1:]:
            b = b.strip()
            if b and "print(" in b:
                return b
    return None


def _last_answer(text):
    if not text:
        return None
    lines = [l.strip() for l in text.splitlines()]
    for l in reversed(lines):
        if l.upper().startswith(ANS):
            return l.split(":", 1)[1].strip()
    # last non-empty, non-code line
    for l in reversed(lines):
        if not l:
            continue
        if l.startswith(FENCE) or l.startswith("import") or "print(" in l or l.startswith("def "):
            continue
        return l
    return None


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
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "Key insight from failures: the small model is bad at mental arithmetic. For any "
        "computational task, make it WRITE A SHORT PYTHON PROGRAM and run it via env.python, "
        "returning the program's printed output. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        return extract(env.big(prompt))
    except Exception:
        return source
