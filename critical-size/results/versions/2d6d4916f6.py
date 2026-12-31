
"""Version 1: solve() delegates to Python programs written by the small model,
executed with env.python, with retries and a direct-answer fallback."""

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


def _clean(text):
    """Trim a model reply down to a bare answer string."""
    text = text.strip()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return ""
    # Prefer a line that looks like a bare final answer.
    for l in reversed(lines):
        if len(l) <= 80 and not l.endswith(":") and not l.lower().startswith(("the answer", "answer:", "final answer")):
            return l.strip(" .")
    return lines[-1].strip(" .")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: have the small model write a Python program that computes the answer.
    prog_prompt = (
        "Write a short Python program (standard library only) that solves this task "
        "and prints the final answer with print(). No input(), no arguments, no explanation.\n\n"
        "TASK: " + task + "\n\n"
        "Reply with only the program in one " + FENCE + "python code block."
    )
    for attempt in range(2):
        reply = env.small(prog_prompt, temperature=0.0 if attempt == 0 else 0.4, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        code = None
        if parts:
            code = parts[0].split(FENCE, 1)[0]
        if not code:
            continue
        try:
            result = env.python(code)
        except Exception:
            continue
        out = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
        if out:
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            return lines[-1].strip()
        if err:
            # Rerun with the error visible so the next attempt can fix it.
            prog_prompt = (
                "Write a short Python program (standard library only) that solves this task "
                "and prints the final answer with print(). No input(), no arguments.\n\n"
                "TASK: " + task + "\n\n"
                "A previous attempt failed. Its stderr was:\n" + err[:300] +
                "\n\nReply with only the fixed program in one " + FENCE + "python code block."
            )
    # Strategy 2: ask the small model directly for the answer.
    reply = env.small(task + "\n\nReply with only the final answer, nothing else.", max_tokens=400)
    return _clean(reply)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    right = [r for r in report["results"] if r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r["got"] or ("ERROR: " + str(r.get("error")))) for r in wrong)
    okcases = "\n".join("TASK: " + r["task"][:120] for r in right)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method, not just these cases.\n"
        "Constraints solve() must respect: at most 3 env.small calls per task (each max 400 tokens), at most 6 env.python runs per task.\n"
        "Current best strategy: have env.small write a Python program that computes the answer, run it with env.python, retry on failure, fall back to asking env.small directly. Consider when to skip the program and answer directly (e.g. plain wording questions), and how to extract the answer reliably.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nTASKS THAT PASSED:\n" + okcases
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
