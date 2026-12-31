
"""Version 1: solve() by writing and running a Python program, with fallbacks."""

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


CODE_PROMPT = (
    "Write a complete Python 3 program (standard library only) that computes the answer "
    "to the task below and prints ONLY the final answer (nothing else) on one line.\n"
    "Do all computation in code, never in your head. Be careful with exact integer arithmetic "
    "(use Python ints, //, %, bin(), format with bases, etc.).\n"
    "If the task asks for a number in a specific base or format, format it exactly as requested.\n"
    "If the answer may be negative and the task asks for hex, print it like -0x1f using Python's hex().\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one ```python code block containing the program."
)


def _clean(out):
    out = (out or "").strip()
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _try_code(task, env):
    reply = env.small(CODE_PROMPT.format(task=task))
    if "```" not in reply:
        return None
    body = reply.split("```")[1]
    if body.startswith("python"):
        body = body[6:]
    body = body.strip()
    try:
        compile(body, "prog.py", "exec")
    except (SyntaxError, ValueError):
        return None
    r = env.python(body)
    if r.get("stderr"):
        return None
    return _clean(r.get("stdout"))


def _direct(task, env):
    reply = env.small(
        task + "\n\nReply with only the final answer, nothing else. "
        "Compute carefully; if it needs arithmetic, reason step by step then give the final answer on the last line."
    )
    return _clean(reply)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for _ in range(2):
        ans = _try_code(task, env)
        if ans:
            return ans
    return _direct(task, env)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "solve(task, env) may use env.small (weak LLM, max 3 calls, 400 tokens), env.python (run code, max 6 runs), "
        "and must return the exact final answer string. Prefer computing answers by running Python code rather than trusting the weak model's arithmetic.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
