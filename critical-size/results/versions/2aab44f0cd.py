
"""Version 2: better code-generation prompt, error-informed retry, improved fallback."""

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
    "to the task below and prints ONLY the final answer (nothing else) on one line.\n\n"
    "Read the task very carefully and do exactly what it asks. Guidelines:\n"
    "- Do all computation in code, never in your head. Use Python ints for exact arithmetic.\n"
    "- Base conversion: parse with int(digits, from_base). To OUTPUT in base b, write a "
    "repeated-divisions loop building lowercase digits (a=10, b=11, ...). Do NOT use bin()/hex() "
    "for base conversion unless the task asks for exactly that '0b'/'0x' format.\n"
    "- If the task supplies an arithmetic expression (possibly in hex like 0x8deb), just compute "
    "that exact expression in Python and print the result in exactly the requested format "
    "(e.g. if it asks for a hexadecimal value print hex(result) giving 0x..., and if it says "
    "negatives should stay negative, print hex() of the negative value, not two's complement).\n"
    "- Ciphers (Caesar etc.): implement the transformation over letters, preserving case and "
    "non-letters. For DEcryption, shift letters BACKWARD by the key (the result must be readable "
    "English); check the direction by testing one word.\n"
    "- If the task is a word problem, riddle, or logic puzzle rather than a computation, just "
    "print the short final answer.\n"
    "- Match the requested output format exactly (units, base, prefix, wording).\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only one ```python code block containing the program.{extra}"
)

RETRY_EXTRA = (
    "\n\nIMPORTANT: an earlier attempt at this task failed or crashed. Re-read the task and be "
    "extra careful about (1) the exact output format requested, (2) the direction of any "
    "cipher shift or conversion, and (3) edge cases like negative numbers."
)


def _clean(out):
    out = (out or "").strip()
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _gen_program(task, env, extra=""):
    """Ask the small model for a program; return the compiled-ready body or None."""
    reply = env.small(CODE_PROMPT.format(task=task, extra=extra))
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
    return body


def _try_code(task, env, extra=""):
    body = _gen_program(task, env, extra)
    if body is None:
        return None
    r = env.python(body)
    if r.get("stderr"):
        return None
    return _clean(r.get("stdout"))


def _direct(task, env):
    reply = env.small(
        task + "\n\nReply with only the final answer, nothing else. "
        "If it needs arithmetic or a transformation, reason step by step and put the final answer "
        "alone on the last line. If it is a riddle or trick question, think about what is really "
        "being asked before answering."
    )
    return _clean(reply)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    ans = _try_code(task, env)
    if ans:
        return ans
    ans = _direct(task, env)
    if ans:
        return ans
    ans = _try_code(task, env, extra=RETRY_EXTRA)
    return ans or ""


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
        "The next version of you will be tested on kinds of tasks you have not seen, so improve "
        "the general method rather than overfitting to these examples.\n"
        "solve(task, env) may use env.small (weak LLM, max 3 calls, 400 tokens each), "
        "env.python (run code, max 6 runs, standard library only), and must return the exact "
        "final answer string. Prefer computing answers by running Python code rather than "
        "trusting the weak model's arithmetic. Watch the exact output format the task requests.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
