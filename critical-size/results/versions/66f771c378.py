
"""Version 1: solve() asks the small model for a Python program, runs it, and
falls back to a direct answer. improve() proposes a new version and keeps it
only if it does worse on practice tasks."""

FENCE = "`" * 3


def extract_code(reply):
    """Return the last python code block in a reply, or None."""
    if not reply:
        return None
    blocks = []
    for marker in (FENCE + "python", FENCE):
        parts = reply.split(marker)[1:]
        for p in parts:
            b = p.split(FENCE, 1)[0]
            if b.strip():
                blocks.append(b)
    for b in reversed(blocks):
        try:
            compile(b, "prog.py", "exec")
        except (SyntaxError, ValueError):
            continue
        return b
    return None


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


def _run(code, env):
    try:
        r = env.python(code)
    except Exception:
        return None
    if not isinstance(r, dict):
        return None
    out = r.get("stdout") or ""
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    fmt = (
        "Write a short, self-contained Python 3 program (standard library only) that "
        "computes the answer to the task below and prints ONLY the final answer, "
        "exactly in the format the task requests (for example: a plain integer, or a "
        "hexadecimal value like 0x1a2b, or a word). Put all reasoning inside the code "
        "as comments or intermediate variables; do not print anything except the "
        "final answer. Reply with a single code block and nothing else."
    )
    prompts = [
        "Task:\n" + task + "\n\n" + fmt,
        "Task:\n" + task + "\n\n" + fmt + "\nFirst think about the reasoning, then write the program.",
    ]
    for p in prompts:
        try:
            reply = env.small(p, temperature=0.0, max_tokens=400)
        except Exception:
            reply = ""
        code = extract_code(reply)
        if code:
            ans = _run(code, env)
            if ans is not None:
                return ans
        elif reply and FENCE not in reply:
            # The model answered directly.
            lines = [l.strip() for l in reply.splitlines() if l.strip()]
            if lines:
                return lines[-1]
    # Last resort: ask for the answer directly.
    try:
        reply = env.small(
            task + "\n\nReply with only the final answer, in exactly the format requested. No explanation.",
            temperature=0.0,
            max_tokens=200,
        )
    except Exception:
        reply = ""
    lines = [l.strip() for l in (reply or "").splitlines() if l.strip()]
    return lines[-1] if lines else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n"
        + source
        + "\n\nYOUR SCORE: "
        + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nStrategy hint: a strong general method is to have solve() ask the small "
        "model to write a Python program that computes the answer, run that program with "
        "env.python, and return its printed output; fall back to asking for the answer "
        "directly. Also make the answer formatting match the task instructions exactly.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        candidate = extract(env.big(prompt))
    except Exception:
        return source
    if not candidate or "def solve" not in candidate or "def improve" not in candidate:
        return source
    try:
        new_report = env.trial(candidate)
    except Exception:
        return candidate
    if new_report.get("score", 0) >= report.get("score", 0):
        return candidate
    return source
