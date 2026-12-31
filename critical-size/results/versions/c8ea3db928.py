
"""Version 1: Delegate computation to Python execution; use the small model only to write code."""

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
    """Extract a runnable code snippet from a reply, preferring python-fenced blocks."""
    for tag in ("python", "py", ""):
        parts = reply.split(FENCE + tag)[1:] if tag else [reply]
        if tag and not parts:
            continue
        for p in parts:
            b = p.split(FENCE, 1)[0] if tag else p
            b = b.strip()
            if not b:
                continue
            # strip leading/trailing prose lines that aren't code
            lines = b.split("\n")
            # try whole thing
            for cand in ("\n".join(lines), b):
                try:
                    compile(cand, "<snippet>", "exec")
                    return cand
                except (SyntaxError, ValueError):
                    continue
    # fallback: try to find any ``` block
    parts = reply.split(FENCE)[1:]
    for p in parts:
        b = p.split("\n", 1)[1] if "\n" in p else p
        try:
            compile(b, "<snippet>", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return None


def run_code(code, env, stdin=""):
    """Run code, return stdout or None on failure."""
    try:
        res = env.python(code, stdin=stdin)
        out = res.get("stdout", "")
        err = res.get("stderr", "")
        if out.strip():
            return out.strip()
        if err.strip():
            return None
        return out.strip()
    except Exception:
        return None


def solve(task, env):
    """Answer one task by writing and running Python code."""
    attempts = []

    # Attempt 1: ask for a complete program that prints the answer.
    prompt1 = (
        task.strip()
        + "\n\nWrite a complete Python 3 program that reads nothing (all values are hard-coded above) "
        + "and prints ONLY the final answer to stdout, with no extra text. "
        + "Use print() at the end. Standard library only."
    )
    reply1 = env.small(prompt1, max_tokens=400)
    code1 = extract_code(reply1)
    if code1:
        out = run_code(code1, env)
        if out is not None and out != "":
            # take last non-empty line as the answer
            lines = [l for l in out.split("\n") if l.strip()]
            if lines:
                ans = lines[-1].strip()
                attempts.append(ans)
                # if it looks like a clean short answer, return it
                if len(ans) <= 200 and "\n" not in ans:
                    return ans

    # Attempt 2: ask for a one-liner expression / short snippet.
    prompt2 = (
        task.strip()
        + "\n\nWrite a short Python snippet (no input) that computes and prints the final answer. "
        + "Print only the answer."
    )
    reply2 = env.small(prompt2, max_tokens=400)
    code2 = extract_code(reply2)
    if code2:
        out = run_code(code2, env)
        if out is not None and out != "":
            lines = [l for l in out.split("\n") if l.strip()]
            if lines:
                ans = lines[-1].strip()
                attempts.append(ans)
                if len(ans) <= 200 and "\n" not in ans:
                    return ans

    # Attempt 3: direct answer from the model (last resort).
    if attempts:
        return attempts[0]
    return env.small(task + "\n\nReply with only the final answer.", max_tokens=400)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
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
    return extract(env.big(prompt))
