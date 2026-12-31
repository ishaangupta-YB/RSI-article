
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
    """Pull the first python code block (or bare code) out of a model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    return reply


PROMPT = (
    "Write a short Python 3 program (standard library only) that reads the problem below "
    "from standard input and prints ONLY the final answer, with no extra words.\n"
    "The program must compute the answer exactly (use integer arithmetic, fractions, etc.).\n"
    "Do not hardcode the answer; the program must work for any similar input.\n"
    "Reply with only a ```python code block.\n\n"
    "PROBLEM:\n{task}\n"
)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    try:
        reply = env.small(PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        out = env.python(code, stdin=task)
        text = (out.get("stdout") or "").strip()
        if text:
            # take the last non-empty line as the answer
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            if lines:
                return lines[-1]
    except Exception:
        pass
    try:
        return env.small(task + "\n\nReply with only the final answer.").strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
