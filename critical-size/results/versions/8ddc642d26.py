
"""Version 1: use the small model to write a Python program, then run it with env.python."""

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


def extract_code(reply):
    """Pull a Python program out of a model reply (fenced or bare)."""
    if FENCE in reply:
        parts = reply.split(FENCE)
        # fenced blocks are odd indices
        for i in range(1, len(parts), 2):
            body = parts[i]
            # drop a language tag line
            lines = body.split("\n")
            if lines and lines[0].strip().lower() in ("python", "py", "python3"):
                body = "\n".join(lines[1:])
            body = body.strip("\n")
            if body.strip():
                return body
    return reply.strip()


PROMPT = """Write a short Python 3 program that solves the task below.

Rules:
- Read nothing from stdin; the task's data is already given in the task text.
- Print ONLY the final answer to stdout, nothing else (no explanation, no quotes).
- Use only the standard library.
- Be careful with arithmetic and number bases; let Python do the computation.
- Put the whole program inside one ```python code block.

TASK:
{task}
"""


def solve(task, env):
    """Answer one task: ask the small model for a program, run it, fall back to a direct answer."""
    answer = None
    try:
        reply = env.small(PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        if code and ("print" in code):
            res = env.python(code)
            out = (res.get("stdout") or "").strip()
            err = (res.get("stderr") or "").strip()
            if out and not err:
                # take the last non-empty line as the answer
                lines = [l for l in out.splitlines() if l.strip()]
                if lines:
                    answer = lines[-1].strip()
    except Exception:
        answer = None

    if answer:
        return answer

    # Fallback: ask the model for the answer directly.
    try:
        reply = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            temperature=0.0,
            max_tokens=200,
        )
        lines = [l.strip() for l in reply.splitlines() if l.strip()]
        if lines:
            return lines[-1]
        return reply.strip()
    except Exception:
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
        + "\n\nYOUR CURRENT FILE:\n"
        + source
        + "\n\nYOUR SCORE: "
        + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one "
        + FENCE
        + "python code block."
    )
    return extract(env.big(prompt))
