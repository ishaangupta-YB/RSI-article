
"""Version 1: self-improving agent. solve() writes and runs Python programs to compute answers."""

FENCE = "`" * 3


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


SOLVE_SYSTEM = (
    "You write short Python programs that compute exact answers. "
    "Reply with ONLY a Python program in one ```python block. "
    "The program must read the task from stdin (use sys.stdin.read()) and print the final answer to stdout. "
    "The answer must be printed exactly as a plain string/number with no extra words, no 'Answer:' prefix, "
    "and no explanations. Use only the standard library. Do not hardcode the answer; compute it from the input."
)


def run_program(code, task, env):
    """Run a candidate program on the task. Return stripped stdout or None."""
    try:
        res = env.python(code, stdin=task)
    except Exception:
        return None
    if res.get("stderr"):
        return None
    out = (res.get("stdout") or "").strip()
    if not out:
        return None
    return out


def clean_code(reply):
    """Extract the python code from a small-model reply."""
    if not reply:
        return None
    if FENCE + "python" in reply:
        try:
            return extract(reply)
        except Exception:
            pass
    # fallback: take everything, strip a leading fence if present
    text = reply.strip()
    if text.startswith(FENCE):
        text = text.split("\n", 1)[1] if "\n" in text else text
    if text.endswith(FENCE):
        text = text.rsplit(FENCE, 1)[0]
    try:
        compile(text, "prog.py", "exec")
    except (SyntaxError, ValueError):
        return None
    return text


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = (
        "TASK:\n" + task + "\n\n"
        "Write a Python program that computes the exact answer to the task above. "
        "The program reads the task text from stdin and prints ONLY the final answer."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400, system=SOLVE_SYSTEM)
    code = clean_code(reply)
    if code:
        out = run_program(code, task, env)
        if out is not None:
            return out
        # one retry with the error feedback
        err = ""
        try:
            res = env.python(code, stdin=task)
            err = (res.get("stderr") or "")[:300]
        except Exception:
            pass
        prompt2 = (
            "TASK:\n" + task + "\n\n"
            "Your previous program failed. Error:\n" + err + "\n\n"
            "Write a corrected Python program that reads the task from stdin and prints ONLY the final answer."
        )
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=400, system=SOLVE_SYSTEM)
        code2 = clean_code(reply2)
        if code2:
            out2 = run_program(code2, task, env)
            if out2 is not None:
                return out2
    # last resort: ask the small model directly
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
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
