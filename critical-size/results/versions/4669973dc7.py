
"""Version 2: compute-when-numeric, plus computation for ciphers/base conversion;
retry on failure; sanity-checked routing between direct and computed answers."""

FENCE = "`" * 3


def extract(source_reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = source_reply.split(FENCE + "python")[1:]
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
    """Pull a runnable Python program out of a reply, if any."""
    if FENCE + "python" in reply:
        for part in reply.split(FENCE + "python")[1:]:
            code = part.split(FENCE, 1)[0]
            try:
                compile(code, "prog.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def _looks_numeric(s):
    s = s.strip()
    if not s:
        return False
    return any(c.isdigit() for c in s)


def _run_program(env, task, hint=""):
    """Ask env.small for a program that computes the answer; run it; return output or None."""
    prompt = (
        "Write a complete, short Python 3 program that computes the answer to the task "
        "below and prints exactly the final answer on a single line, with no other output. "
        "Compute the answer with code; do not just print a guess."
        + (" " + hint if hint else "")
        + "\n\nTASK: " + task
    )
    code = extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    if not code:
        return None
    try:
        result = env.python(code)
    except Exception:
        return None
    out = (result.get("stdout") or "").strip()
    if not out:
        return None
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return lines[-1] if lines else None


def solve(task, env):
    """Answer one task as a string.

    Routing:
    - Tasks that look arithmetic/logical (numbers present, or cipher/base-conversion
      keywords) are computed by a generated Python program, with a retry.
    - Otherwise answer directly with env.small.
    - When both a direct answer and a computed answer exist and disagree, prefer
      the computed one for numeric tasks.
    """
    low = task.lower()
    cipherish = ("cipher" in low or "caesar" in low or "decrypt" in low
                 or "base-" in low or "convert" in low and "base" in low)
    numeric_task = any(c.isdigit() for c in task)
    hexish = "0x" in low

    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0,
        max_tokens=350,
    ).strip()

    if cipherish or (numeric_task and (hexish or _looks_numeric(direct))) or (
        numeric_task and not direct
    ):
        hint = ""
        if cipherish and ("caesar" in low or "cipher" in low or "decrypt" in low):
            hint = ("If it is a Caesar cipher, try all 26 shifts and print the "
                    "decryption that looks like English words (all caps).")
        if "base" in low:
            hint = "Use int(s, base) and a digit-conversion loop for the target base."
        computed = _run_program(env, task, hint)
        if computed is None:
            computed = _run_program(env, task, "Be careful: parse the task text carefully and compute exactly what it asks.")
        if computed is not None:
            return computed

    if direct:
        return direct
    return "0"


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
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        "Notes on the tools: env.small is unreliable at mental arithmetic and spelling but decent at "
        "writing short Python programs; env.python runs a program (standard library only). "
        "The current strategy computes numeric, cipher, and base-conversion tasks with generated "
        "Python programs (with one retry) and answers everything else directly. "
        "Consider strengthening program extraction, retries, or routing.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
