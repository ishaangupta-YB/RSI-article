
"""Version 2: solve() writes and runs Python programs, verifies the output, and falls back to direct answers."""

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


def _code_prompt(task):
    return (
        "Write a short Python 3 program that computes the answer to the task below and prints ONLY the answer "
        "(no explanation, no extra text) to stdout. Use the standard library only. Use exact integer arithmetic "
        "where possible (e.g. fractions.Fraction, math.comb) rather than floating point. If the task gives a "
        "specific input, hardcode it in the program.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only one " + FENCE + "python code block containing the program."
    )


def _run_code(reply, env):
    """Extract a python program from a reply and run it; return its stdout or None."""
    try:
        blocks = reply.split(FENCE + "python")[1:]
        if not blocks:
            blocks = reply.split(FENCE)[1:]
        if not blocks:
            return None
        code = blocks[0].split(FENCE, 1)[0]
        compile(code, "prog.py", "exec")
    except Exception:
        return None
    try:
        out = env.python(code, "")
    except Exception:
        return None
    text = (out.get("stdout") or "").strip()
    if not text:
        return None
    return text


def _looks_wrong(task, ans):
    """Heuristic: detect answers that are obviously just an echo of the task or empty."""
    if not ans:
        return True
    t = task.lower()
    a = ans.lower()
    # If the answer is a single word that appears in the task and the task asks for a relationship/role,
    # it's likely the model echoed a name instead of giving the relation.
    if "relationship" in t or "what is" in t and "to" in t:
        return False
    # If the task says "reverse this list" and the answer equals the original list, it's wrong.
    if "reverse" in t:
        # extract list from task
        import re
        m = re.search(r"reverse this list of words:\s*(.+)", task, re.I)
        if m:
            orig = m.group(1).strip().strip(".")
            if a.strip().strip(".") == orig.lower().strip():
                return True
    return False


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: ask the small model for a program, run it.
    reply = env.small(_code_prompt(task), temperature=0.0, max_tokens=400)
    ans = _run_code(reply, env)
    if ans is not None and not _looks_wrong(task, ans):
        return ans

    # Attempt 2: retry with a nudge about printing only the answer.
    reply = env.small(
        _code_prompt(task) + "\nMake sure the program prints exactly one line: the final answer. "
        "Do not just echo the input; actually compute the transformation asked for.",
        temperature=0.0, max_tokens=400,
    )
    ans2 = _run_code(reply, env)
    if ans2 is not None and not _looks_wrong(task, ans2):
        return ans2

    # Attempt 3: ask directly for the answer, with careful instructions.
    direct = env.small(
        task + "\n\nThink step by step, then reply with ONLY the final answer, nothing else.",
        temperature=0.0, max_tokens=200,
    ).strip()
    if direct and not _looks_wrong(task, direct):
        return direct

    # Fall back to whichever answer we have.
    return ans or ans2 or direct or ""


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
