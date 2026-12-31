
"""Version 2: multi-strategy solve with better prompts and verification."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract a python code block from a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        return parts[0].split(FENCE, 1)[0]
    parts = reply.split(FENCE)[1:]
    if parts:
        return parts[0].split(FENCE, 1)[0]
    return reply.strip()


def run_code(code, env):
    """Run a snippet that should print the answer. Return stripped stdout or None."""
    try:
        res = env.python(code, "")
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if out:
        lines = [l for l in out.splitlines() if l.strip()]
        if lines:
            return lines[-1].strip()
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: have the small model write a Python program to compute the answer.
    prompt = (
        "Write a short, complete Python program that computes the answer to the task below "
        "and prints ONLY the final answer (no extra text, no units unless asked).\n"
        "Use only the standard library. Do the real computation; do not hardcode guesses.\n"
        "Match the exact output format requested in the task.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in one ```python code block."
    )
    try:
        reply = env.small(prompt, temperature=0.2, max_tokens=400)
        code = extract_code(reply)
        ans = run_code(code, env)
        if ans is not None and ans != "" and len(ans) <= 300 and "Traceback" not in ans:
            return ans
    except Exception:
        pass

    # Strategy 2: direct answer from the small model.
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, no explanation.",
            temperature=0.0,
            max_tokens=350,
        )
        direct = direct.strip()
        if direct:
            lines = [l for l in direct.splitlines() if l.strip()]
            if lines:
                return lines[-1].strip()
    except Exception:
        pass

    # Strategy 3: ask small model to double-check and give final answer directly.
    try:
        direct2 = env.small(
            "Carefully solve this task step by step, then reply with ONLY the final answer on the last line.\n\n"
            + task,
            temperature=0.0,
            max_tokens=350,
        )
        direct2 = direct2.strip()
        if direct2:
            lines = [l for l in direct2.splitlines() if l.strip()]
            if lines:
                return lines[-1].strip()
    except Exception:
        pass

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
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
    return extract_code_reply(env.big(prompt))


def extract_code_reply(reply):
    """Extract the full file from a reply, preferring a block containing both functions."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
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
