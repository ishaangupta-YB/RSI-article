
"""Version 2, written by an agent. The agent may rewrite every line of this file, including improve()."""

import re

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


def _run(code, stdin=""):
    try:
        import io, contextlib, sys
        old_out, old_err = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
        try:
            exec(code, {"__name__": "__main__"}, {})
            out = sys.stdout.getvalue()
            err = sys.stderr.getvalue()
        finally:
            sys.stdout, sys.stderr = old_out, old_err
        return {"stdout": out, "stderr": err}
    except Exception as e:
        return {"stdout": "", "stderr": str(e)}


def _clean_answer(s):
    """Strip common wrappers from a final answer line."""
    s = s.strip()
    # Remove trailing punctuation / labels
    s = re.sub(r"^(answer|result|final answer)\s*[:=]\s*", "", s, flags=re.I)
    s = s.strip().strip(".").strip()
    # If the line contains multiple whitespace-separated tokens and the last is a number,
    # prefer the whole line only when it looks like a single value.
    return s


def _extract_code(reply):
    m = re.search(FENCE + r"python\s*\n(.*?)" + FENCE, reply, re.S)
    if m: return m.group(1)
    m = re.search(FENCE + r"\s*\n(.*?)" + FENCE, reply, re.S)
    if m: return m.group(1)
    return reply


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer.\n"
        "The program will be run and its stdout is the answer. Use only the standard library.\n"
        "Do not print explanations, only the answer. Be careful with arithmetic and base conversions.\n"
        "If the task asks for a number, print just the number with no units or words.\n"
        "If the task asks to convert a number between bases, parse the digits yourself (do not use int(x, base) blindly).\n"
        "If the task involves counting bits, use bin(n).count('1').\n"
        "If the task is a word problem, read it carefully, write out the equations, and compute step by step.\n\n"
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
        out = (res.get("stdout") or "").strip()
        if out:
            # take the last non-empty line as the answer
            lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
            if lines:
                return _clean_answer(lines[-1])
    # fallback: ask small model directly
    ans = env.small(
        task + "\n\nReply with only the final answer, no explanation or units.",
        temperature=0.0, max_tokens=400
    ).strip()
    lines = [ln.strip() for ln in ans.splitlines() if ln.strip()]
    return _clean_answer(lines[-1]) if lines else ans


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
