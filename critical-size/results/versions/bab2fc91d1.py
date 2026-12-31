
"""Version 1: solve() asks the small model to write a Python program, runs it, and cleans up the output."""

FENCE = "`" * 3


def solve(task, env):
    """Answer one task: have the small model write a Python program that computes the answer."""
    prompt = (
        "Write a short Python 3 program (standard library only) that computes the answer to the "
        "task below and prints ONLY the final answer with print(). No explanation, no prompts, "
        "no input() calls. Do the computation in the code, not in your head.\n\n"
        "TASK: " + task + "\n\n"
        "Reply with the program in one " + FENCE + "python code block."
    )
    reply = env.small(prompt)
    code = _extract_code(reply)
    if code is None:
        code = "print(" + repr(task) + ")"  # hopeless; just echo nothing useful
    try:
        run = env.python(code)
        out = (run.get("stdout") or "").strip()
        if out:
            return _clean(out)
    except Exception:
        pass
    # Retry once with a stricter instruction, then fall back to a direct answer attempt.
    reply2 = env.small(prompt + "\nRemember: the program must print the final answer and nothing else.")
    code2 = _extract_code(reply2)
    if code2 is not None:
        try:
            run2 = env.python(code2)
            out2 = (run2.get("stdout") or "").strip()
            if out2:
                return _clean(out2)
        except Exception:
            pass
    # Last resort: ask the small model directly for the answer.
    direct = env.small("Answer this question with only the final answer, nothing else.\n\n" + task)
    return _clean(direct) or out if (out := "") else _clean(direct)


def _extract_code(reply):
    """Pull a Python program out of a model reply."""
    if not reply:
        return None
    blocks = []
    if "```" in reply:
        parts = reply.split("```")
        for i in range(1, len(parts), 2):
            b = parts[i]
            if b.lower().startswith("python"):
                b = b[6:]
            blocks.append(b)
    else:
        blocks = [reply]
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "task.py", "exec")
        except (SyntaxError, ValueError):
            continue
        return b
    # try stripping a leading prose line
    for b in blocks:
        lines = b.strip().splitlines()
        for i in range(min(3, len(lines))):
            try:
                compile("\n".join(lines[i:]), "task.py", "exec")
                return "\n".join(lines[i:])
            except (SyntaxError, ValueError):
                continue
    return None


def _clean(text):
    """Return the last non-empty line, trimmed of stray formatting."""
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    ans = ans.strip().strip('"').strip("'")
    return ans


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + repr(r["got"])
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
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    for _ in range(3):
        reply = env.big(prompt)
        code = _extract_improve_file(reply)
        if code is not None:
            return code
    return source  # keep current version if extraction fails


def _extract_improve_file(reply):
    """Find a complete file (with solve and improve) in a reply."""
    if not reply or "```" not in reply:
        return None
    parts = reply.split("```")
    candidates = []
    for i in range(1, len(parts), 2):
        b = parts[i]
        if b.lower().startswith("python"):
            b = b[6:]
        candidates.append(b)
    for b in candidates:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return None
