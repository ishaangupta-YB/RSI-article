
"""Version 2, written by an agent. The agent may rewrite every line of this file, including improve()."""

import re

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


def _extract_code(reply):
    """Pull a python code block out of a model reply, or return the whole reply."""
    m = re.search(FENCE + r"python\s*\n(.*?)" + FENCE, reply, re.S)
    if m:
        return m.group(1)
    m = re.search(FENCE + r"\s*\n(.*?)" + FENCE, reply, re.S)
    if m:
        return m.group(1)
    return reply


def _clean(out):
    out = (out or "").strip()
    # drop obvious trailing explanation lines the model sometimes adds
    lines = [ln for ln in out.splitlines() if ln.strip()]
    if not lines:
        return ""
    return lines[-1].strip() if len(lines) > 1 and not re.match(r"^[\d\.\-\s]+$", out) else out.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer.\n"
        "The program will be run and its stdout is the answer. Use only the standard library.\n"
        "Do not print explanations, only the answer.\n"
        "Hints: use exact arithmetic (fractions, integers) not floats when possible; "
        "for probability use math.comb; for ciphers try all shifts; "
        "for word problems compute step by step in code; "
        "for relationship questions reason about the family tree and output a single word.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    try:
        compile(code, "sol.py", "exec")
    except Exception:
        code = None
    if code is not None:
        res = env.python(code)
        out = _clean(res.get("stdout") or "")
        if out:
            return out
    # second attempt: ask the small model to write code again with a nudge
    prompt2 = (
        "The previous program failed or printed nothing. Write a correct short Python program "
        "that prints ONLY the final answer to this task. Use exact arithmetic.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = _extract_code(reply2)
    try:
        compile(code2, "sol2.py", "exec")
    except Exception:
        code2 = None
    if code2 is not None:
        res = env.python(code2)
        out = _clean(res.get("stdout") or "")
        if out:
            return out
    # fallback: ask small model directly for the answer
    return env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0,
        max_tokens=400,
    ).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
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
