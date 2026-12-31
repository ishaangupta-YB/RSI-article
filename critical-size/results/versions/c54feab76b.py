
"""Version 1: solve() has the small model write a Python program and runs it,
so exact answers come from real computation, not mental arithmetic."""

FENCE = "`" * 3


def extract_code(reply):
    """Return the first plausible Python code block from a reply."""
    blocks = []
    parts = reply.split(FENCE)
    for i in range(1, len(parts) - 1, 2):
        b = parts[i]
        if b.startswith("python"):
            b = b[len("python"):]
        blocks.append(b)
    if not blocks:
        blocks = [reply]
    # prefer blocks that compile
    for b in blocks:
        try:
            compile(b, "prog.py", "exec")
        except (SyntaxError, ValueError):
            continue
        return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = (
        "Write a short Python 3 program (standard library only) that computes the "
        "answer to the task below and prints exactly one line: the final answer.\n"
        "Rules:\n"
        "- Do all computation in code, never in your head.\n"
        "- No input(); hard-code the data from the task.\n"
        "- Print only the final answer, in the exact format the task asks for "
        "(e.g. if it asks for hex, print hex like 0x2e6d3b080; if it asks for a "
        "decimal probability, print e.g. 0.125).\n"
        "- Print nothing else: no explanation, no labels.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in a " + FENCE + "python code block."
    )
    seen_code = set()
    for attempt in range(2):
        reply = env.small(prompt, temperature=0.0 if attempt == 0 else 0.6,
                          max_tokens=400)
        code = extract_code(reply)
        if not code or code in seen_code:
            continue
        seen_code.add(code)
        r = env.python(code)
        out = (r.get("stdout") or "").strip()
        if out:
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            if lines:
                ans = lines[-1]
                # strip a common label if the model added one anyway
                if ans.lower().startswith("answer:"):
                    ans = ans.split(":", 1)[1].strip()
                return ans
    # Fallback: ask the small model directly for the answer.
    reply = env.small(task + "\n\nReply with only the final answer.")
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "Key facts about the environment:\n"
        "- env.small is weak at mental arithmetic and spelling but decent at writing "
        "short Python programs; env.python executes code reliably. Prefer computing "
        "answers in code over asking the model to reason.\n"
        "- Answers are compared by exact string match after trimming, so formatting "
        "matters.\n"
        "- solve() may call env.small at most 3 times (<=400 tokens) and env.python "
        "at most 6 times per task.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    # extract the file the same way extract_code does, but require solve/improve
    try:
        candidate = extract_code(reply)
        compile(candidate, "agent.py", "exec")
        if "def solve" in candidate and "def improve" in candidate:
            return candidate
    except (SyntaxError, ValueError):
        pass
    return source
