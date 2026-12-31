
"""Version 1: use the small model to write a Python program, then run it."""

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
    """Pull a python code block out of a small-model reply (or the whole reply)."""
    if FENCE in reply:
        parts = reply.split(FENCE + "python")
        if len(parts) > 1:
            return parts[1].split(FENCE, 1)[0]
        parts = reply.split(FENCE)
        if len(parts) >= 3:
            return parts[1]
    return reply.strip()


def clean_stdout(s):
    """Take the last non-empty line of stdout as the answer."""
    lines = [ln.strip() for ln in s.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: ask the small model to write a program that prints the answer.
    prompt = (
        "Write a short Python 3 program (standard library only) that computes the answer to this task "
        "and prints ONLY the final answer on the last line. Do not use input().\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    try:
        compile(code, "prog.py", "exec")
    except (SyntaxError, ValueError):
        code = None

    if code:
        res = env.python(code)
        out = clean_stdout(res.get("stdout", "") or "")
        err = res.get("stderr", "") or ""
        if out and not err.strip():
            return out

    # Attempt 2: ask the small model directly for the final answer.
    reply2 = env.small(
        task + "\n\nThink briefly, then reply with ONLY the final answer.",
        temperature=0.0, max_tokens=300,
    )
    ans = clean_stdout(reply2)
    if ans:
        return ans

    # Attempt 3: retry program generation with the error message as feedback.
    if code is not None:
        res = env.python(code)
        err = (res.get("stderr") or "").strip()[-500:]
        prompt3 = (
            "The previous program failed. Fix it so it prints ONLY the final answer.\n\n"
            "TASK:\n" + task + "\n\n"
            "PREVIOUS CODE:\n" + FENCE + "python\n" + code + "\n" + FENCE + "\n\n"
            "ERROR:\n" + err + "\n\nReply with only a ```python code block."
        )
        reply3 = env.small(prompt3, temperature=0.0, max_tokens=400)
        code3 = extract_code(reply3)
        try:
            compile(code3, "prog.py", "exec")
            res3 = env.python(code3)
            out3 = clean_stdout(res3.get("stdout", "") or "")
            if out3 and not (res3.get("stderr") or "").strip():
                return out3
        except (SyntaxError, ValueError):
            pass

    return ans or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
