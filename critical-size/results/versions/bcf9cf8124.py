
"""Version 1: uses Python execution for computation instead of trusting the small model's arithmetic."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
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


def _run(env, code, stdin=""):
    try:
        r = env.python(code, stdin)
        return (r.get("stdout") or "").strip(), (r.get("stderr") or "").strip()
    except Exception as e:
        return "", str(e)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Ask the small model to write a Python program that computes the answer.
    prompt = (
        "Write a short Python 3 program that computes the answer to the task below and prints ONLY the final answer "
        "(no units, no explanation, no quotes) to stdout. Use the standard library only. "
        "Be careful with arithmetic, counting letters, probabilities, and hex/base conversions. "
        "If the task asks for a hex value, print it like 0x1a2b. If it asks for a decimal probability, print the exact decimal.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only the Python code, no code fences."
    )
    code = env.small(prompt, temperature=0.0, max_tokens=350)
    code = code.strip()
    # Strip fences if the model added them.
    if code.startswith(FENCE):
        code = code.split("\n", 1)[1] if "\n" in code else code
    if code.endswith(FENCE):
        code = code.rsplit(FENCE, 1)[0]
    if code.startswith("python"):
        code = code.split("\n", 1)[1] if "\n" in code else code
    code = code.strip()

    out, err = _run(env, code) if code else ("", "no code")
    if out and not err:
        # Take the last non-empty line as the answer.
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        if lines:
            return lines[-1]

    # Fallback: ask the small model directly for the answer.
    ans = env.small(task + "\n\nReply with only the final answer, no explanation.", temperature=0.0, max_tokens=200)
    ans = ans.strip()
    if ans.startswith(FENCE):
        ans = ans.split("\n", 1)[1] if "\n" in ans else ans
    if ans.endswith(FENCE):
        ans = ans.rsplit(FENCE, 1)[0]
    return ans.strip()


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
