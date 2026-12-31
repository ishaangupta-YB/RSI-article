
"""Version 1: solve() turns tasks into tiny Python programs when possible, else asks the small model directly."""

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
    """Pull a runnable Python snippet out of a model reply, or return None."""
    candidates = []
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i, p in enumerate(parts):
            body = p
            if body.lstrip().lower().startswith("python"):
                body = body.lstrip()[6:]
            body = body.strip("\n")
            if body: candidates.append(body)
    candidates.append(reply.strip())
    for c in candidates:
        try:
            compile(c, "snippet.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "print" in c:
            return c
    return None


def clean_output(text):
    """Take the last non-empty line of program output, trimmed."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines: return ""
    ans = lines[-1].strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
    return ans


def solve(task, env):
    """Answer one task. Prefer computing with Python; fall back to the small model."""
    code_prompt = (
        task
        + "\n\nWrite a short Python 3 program (standard library only, no input(), no network) "
          "that computes the answer to the task above and prints it. "
          "Print ONLY the final answer, formatted exactly as the task requests "
          "(e.g. if it asks for a hexadecimal value, print it with hex(); if it asks for a number, just print the number; "
          "if it asks for a probability, print the exact value). "
          "Do all arithmetic in Python, never in your head. "
          "Reply with only one " + FENCE + "python code block."
    )
    try:
        reply = env.small(code_prompt)
    except Exception:
        reply = ""
    code = extract_code(reply) if reply else None
    if code:
        try:
            run = env.python(code)
        except Exception:
            run = None
        if run is not None:
            out = clean_output(run.get("stdout") or "")
            if out:
                return out
    # Fallback: ask the small model directly for the answer.
    try:
        ans = env.small(task + "\n\nReply with only the final answer.")
    except Exception:
        ans = ""
    return (ans or "").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Current design notes: solve() asks the small model to write a Python program that prints the answer, runs it with env.python, "
        "and falls back to asking the small model directly. Keep that core; fix whatever the failures below reveal.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
