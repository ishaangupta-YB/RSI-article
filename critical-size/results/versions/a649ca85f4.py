
"""Version 1. General method: ask the small model to write a Python program that
computes the answer, run it, and return the printed output. Fall back to asking
the model for the answer directly if the program fails."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        return None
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
    """Extract the first python code block from a reply (not necessarily the whole file)."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body
    return reply


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Step 1: ask the small model to write a Python program that solves the task.
    prog_prompt = (
        "Write a short Python 3 program (standard library only) that computes the answer to the task below "
        "and prints ONLY the final answer (no extra text, no explanation).\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    try:
        reply = env.small(prog_prompt, temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    code = extract_code(reply)
    if code and "print" in code:
        try:
            res = env.python(code)
            out = (res.get("stdout") or "").strip()
            if out and not (res.get("stderr") or "").strip():
                # Take the last non-empty line as the answer.
                lines = [l.strip() for l in out.splitlines() if l.strip()]
                if lines:
                    return lines[-1]
        except Exception:
            pass

    # Step 2: fall back to asking the model directly for the answer.
    direct_prompt = (
        "TASK:\n" + task + "\n\n"
        "Think step by step, then reply with ONLY the final answer, nothing else."
    )
    try:
        ans = env.small(direct_prompt, temperature=0.0, max_tokens=200)
        ans = (ans or "").strip()
        if ans:
            # Strip common prefixes.
            for pref in ("Answer:", "Final answer:", "The answer is", "The answer is:"):
                if ans.lower().startswith(pref.lower()):
                    ans = ans[len(pref):].strip()
            return ans.splitlines()[-1].strip() if ans else ""
    except Exception:
        pass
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
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    new_source = extract(reply)
    if new_source:
        return new_source
    return source
