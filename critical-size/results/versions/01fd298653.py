
"""Version 1: a self-improving agent. solve() uses a code-writing small model plus python execution."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]]
    blocks += [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a python program out of a small-model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    return reply


def run_code(code, stdin=""):
    """Execute a program and return stdout (or None on failure)."""
    try:
        out = env_global_python(code, stdin)
    except Exception:
        return None
    return out


# env.python is only reachable through the env object; store it per-call via a module global.
_PY = None


def _py(code, stdin=""):
    if _PY is None:
        return None
    try:
        r = _PY(code, stdin)
    except Exception:
        return None
    if r.get("stderr"):
        # still allow if stdout present
        pass
    return r.get("stdout", "")


def solve(task, env):
    """Answer one task: ask the small model for a program, run it, fall back to direct answer."""
    global _PY
    _PY = env.python

    program_prompt = (
        "Write a short Python 3 program that solves the task below. "
        "The program must read no input and print exactly the final answer (a single line, no extra text). "
        "Use only the standard library. Do not use input(). "
        "Output ONLY the code, no explanation, no markdown fences.\n\n"
        "TASK:\n" + task + "\n\nPROGRAM:"
    )
    reply = env.small(program_prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    # strip stray leading/trailing text lines that are not code
    lines = code.splitlines()
    # try whole code first
    out = _py(code)
    if out is not None and out.strip():
        return out.strip()

    # try trimming to the first plausible code line
    for i, ln in enumerate(lines):
        if ln.strip().startswith(("def ", "import ", "from ", "print", "s", "n", "a", "x")):
            sub = "\n".join(lines[i:])
            out = _py(sub)
            if out is not None and out.strip():
                return out.strip()

    # Fallback: ask for the answer directly
    direct = env.small(
        task + "\n\nThink step by step briefly, then reply with ONLY the final answer.",
        temperature=0.0,
        max_tokens=200,
    )
    ans = direct.strip().splitlines()[-1].strip() if direct.strip() else ""
    return ans


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. "
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method. "
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey ideas to consider: have solve() ask the small model to write a Python program, run it with env.python, "
        "and use the printed output as the answer; fall back to direct answering if execution fails. "
        "Keep the number of small-model calls and python runs within limits (<=3 small calls, <=6 python runs).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
