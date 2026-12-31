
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


def _extract_code(reply):
    m = re.search(FENCE + r"python\s*\n(.*?)" + FENCE, reply, re.S)
    if m:
        return m.group(1)
    m = re.search(FENCE + r"\s*\n(.*?)" + FENCE, reply, re.S)
    if m:
        return m.group(1)
    return reply


def _clean_answer(out):
    """Take the last non-empty line, strip common answer prefixes."""
    lines = [ln.strip() for ln in out.strip().splitlines() if ln.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    ans = re.sub(r"^(answer|result|output|final answer)\s*[:=]\s*", "", ans, flags=re.I)
    return ans.strip()


def _ask_for_code(task, env, hint=""):
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer.\n"
        "The program will be run and its stdout is the answer. Use only the standard library.\n"
        "Do not print explanations, only the answer.\n"
        "Be very careful: write code that COMPUTES the answer with loops/arithmetic, "
        "do not guess or hardcode numbers. Double-check the logic.\n"
        "For ciphers, implement the cipher algorithm. For base conversion, implement division by the target base. "
        "For counting problems, write a loop over the items.\n"
        + (hint + "\n" if hint else "")
        + "\nTASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    try:
        compile(code, "sol.py", "exec")
        return code
    except Exception:
        return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: write and run a program
    code = _ask_for_code(task, env)
    if code is not None:
        res = env.python(code)
        out = (res.get("stdout") or "").strip()
        if out:
            return _clean_answer(out)

    # Attempt 2: ask for code again with a stronger hint, using stderr feedback
    hint = "The previous attempt failed or produced no output. Write simpler, more explicit code."
    code = _ask_for_code(task, env, hint=hint)
    if code is not None:
        res = env.python(code)
        out = (res.get("stdout") or "").strip()
        if out:
            return _clean_answer(out)

    # Attempt 3: ask the small model directly for the answer
    reply = env.small(
        task + "\n\nThink step by step, then reply with ONLY the final answer on the last line.",
        temperature=0.0, max_tokens=400,
    )
    return _clean_answer(reply)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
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
