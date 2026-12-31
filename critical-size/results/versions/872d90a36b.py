
"""Version 2: stronger prompting, better extraction, self-checking, and smarter fallbacks."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # try generic fenced block
        parts = reply.split(FENCE)[1:]
        for i in range(0, len(parts), 2):
            b = parts[i]
            try:
                compile(b, "agent.py", "exec")
            except (SyntaxError, ValueError):
                continue
            if "def solve" in b and "def improve" in b:
                return b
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


def extract_code(reply):
    """Pull a python code block out of a reply, or the whole reply if it looks like code."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            if "print" in parts[i] or "import" in parts[i] or "=" in parts[i] or "def " in parts[i]:
                return parts[i]
    return reply


def run_code(code, env):
    """Run code and return stdout, or None on failure."""
    if not code or not code.strip():
        return None
    try:
        res = env.python(code)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None
    return out if out else None


def clean_answer(s):
    """Strip common noise from a direct-model answer."""
    if s is None:
        return None
    s = s.strip()
    # remove surrounding quotes/backticks
    s = s.strip("`").strip()
    if s.startswith('"') and s.endswith('"') and len(s) >= 2:
        s = s[1:-1]
    if s.startswith("'") and s.endswith("'") and len(s) >= 2:
        s = s[1:-1]
    # take last non-empty line if multi-line
    lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
    if not lines:
        return None
    # prefer a line that looks like an answer (short, no prose)
    for ln in reversed(lines):
        if len(ln) <= 80 and not ln.lower().startswith(("the answer", "answer:", "final answer")):
            return ln
    return lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: ask for a program that prints the answer.
    prompt = (
        "Write a short Python 3 program that computes the answer to the task below and prints it "
        "(print only the final answer, no extra text). Use only the standard library.\n"
        "Be careful: read the problem statement precisely, handle edge cases, and verify your logic.\n\n"
        "Task: " + task + "\n\n"
        "Reply with only a ```python code block."
    )
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        out = run_code(code, env)
        if out:
            return out
    except Exception:
        pass

    # Attempt 2: ask for a program again, with stronger emphasis on correctness.
    prompt2 = (
        "Write a Python 3 program that solves the task below and prints only the final answer. "
        "Think step by step inside the program (comments are fine), be careful with arithmetic, "
        "bit operations, counting, and probability. Standard library only.\n\n"
        "Task: " + task + "\n\n"
        "Reply with only a ```python code block."
    )
    try:
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
        code2 = extract_code(reply2)
        out2 = run_code(code2, env)
        if out2:
            return out2
    except Exception:
        pass

    # Attempt 3: fall back to asking for the answer directly, with a concise-answer instruction.
    try:
        reply3 = env.small(
            task + "\n\nReply with only the final answer, no explanation.",
            temperature=0.0,
            max_tokens=400,
        )
        ans = clean_answer(reply3)
        if ans:
            return ans
        return reply3.strip()
    except Exception:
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
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
