
"""Version 2: Try multiple strategies, validate, pick best answer."""

FENCE = "`" * "3"


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file")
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


def try_python_answer(task, env):
    prompt = (
        "Write a Python program to solve this task. Print ONLY the final answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with just Python code in a ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0]
            result = env.python(code)
            out = result.get("stdout", "").strip()
            if out:
                lines = [l for l in out.splitlines() if l.strip()]
                if lines:
                    return lines[-1].strip()
    except Exception:
        pass
    return None


def direct_answer(task, env):
    prompt = (
        task + "\n\n"
        "Think step by step. Then on the LAST line, give ONLY the final answer "
        "with no explanation. Do not copy examples - solve the actual task."
    )
    reply = env.small(prompt, max_tokens=350)
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return reply.strip()


def solve(task, env):
    # Try Python approach
    py_answer = try_python_answer(task, env)

    # Try direct approach
    direct = direct_answer(task, env)

    # Pick: prefer Python if it looks reasonable, else direct
    if py_answer and len(py_answer) < 500 and py_answer != task.strip():
        # Check if Python answer looks like a real answer (not empty/error)
        if not py_answer.startswith("Traceback") and "Error" not in py_answer[:50]:
            return py_answer

    if direct:
        return direct

    return py_answer or direct or ""


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
