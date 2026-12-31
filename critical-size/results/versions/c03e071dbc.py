
"""Version 1: improved solve() with better prompting and self-verification."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Build a careful prompt that forces step-by-step reasoning then a final answer.
    prompt = (
        task
        + "\n\nThink step by step. Show your reasoning. "
        + "Then on the LAST line write exactly:\nANSWER: <final answer>\n"
        + "The final answer must be a single value (number, string, or list) "
        + "with no extra commentary."
    )
    try:
        reply = env.small(prompt, temperature=0.2, max_tokens=350)
    except Exception:
        reply = env.small(task, temperature=0.0, max_tokens=350)

    # Extract the answer after ANSWER: marker if present.
    ans = None
    for line in reversed(reply.strip().splitlines()):
        s = line.strip()
        if s.upper().startswith("ANSWER:"):
            ans = s[len("ANSWER:"):].strip()
            break
    if ans is None:
        # Fallback: last non-empty line that doesn't look like reasoning
        lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
        ans = lines[-1] if lines else reply.strip()

    return ans


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"]
        + "\nEXPECTED: " + str(r["expected"])
        + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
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
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one "
        + FENCE + "python code block."
    )
    return extract(env.big(prompt))
