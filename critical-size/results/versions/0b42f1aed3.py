
"""Version 2: more robust extraction, retries, and verification of answers."""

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


def extract_code(reply):
    """Pull a python code block out of a reply, or the whole reply if it looks like code."""
    if not reply:
        return ""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            if "print" in parts[i] or "import" in parts[i] or "=" in parts[i]:
                return parts[i]
    return reply


def run_code(code, env, stdin=""):
    """Run code and return stdout, or None on failure."""
    if not code or not code.strip():
        return None
    try:
        res = env.python(code, stdin)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None
    return out if out else None


def looks_like_answer(text):
    """Reject obviously broken answers (empty, tracebacks, code, etc.)."""
    if not text:
        return False
    t = text.strip()
    if not t:
        return False
    bad_markers = ["Traceback", "Error:", "SyntaxError", "NameError", "Exception",
                   "```", "def solve", "import ", "print("]
    for m in bad_markers:
        if m in t:
            return False
    return True


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: ask the small model for a program that prints the answer.
    prompt = (
        "Write a short Python 3 program that computes the answer to the task below and prints it "
        "(print only the final answer, no extra text). Use only the standard library.\n"
        "Read the task carefully: preserve exact formatting, ordering, capitalization, and separators "
        "requested by the task (e.g. 'comma-separated list', 'reply only with the final value').\n\n"
        "Task: " + task + "\n\n"
        "Reply with only a ```python code block."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    out = run_code(code, env)
    if out and looks_like_answer(out):
        return out

    # Attempt 2: ask for a program again, with a nudge toward care with arithmetic and edge cases.
    prompt2 = (
        "Write a Python 3 program that solves the task below and prints only the final answer. "
        "Be careful with arithmetic, bit operations, counting, and edge cases (e.g. impossible cases). "
        "Follow the task's requested output format exactly. Standard library only.\n\n"
        "Task: " + task + "\n\n"
        "Reply with only a ```python code block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = extract_code(reply2)
    out2 = run_code(code2, env)
    if out2 and looks_like_answer(out2):
        return out2

    # Attempt 3: fall back to asking for the answer directly.
    reply3 = env.small(
        task + "\n\nReply with only the final answer, following the requested format exactly.",
        temperature=0.0, max_tokens=400,
    )
    ans = (reply3 or "").strip()
    if looks_like_answer(ans):
        return ans
    # Last resort: return whatever we have.
    return ans or (out2 or out or "")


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
