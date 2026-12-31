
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


def _clean_code(reply):
    m = re.search(FENCE + r"python\s*\n(.*?)" + FENCE, reply, re.S)
    if m:
        return m.group(1)
    m = re.search(FENCE + r"\s*\n(.*?)" + FENCE, reply, re.S)
    if m:
        return m.group(1)
    return reply


def _ask_program(task, env):
    """Ask small model for a Python program that solves the task; run it and return stdout."""
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer.\n"
        "The program will be run and its stdout is the answer. Use only the standard library.\n"
        "Do not print explanations, only the answer. Be careful with arithmetic and base conversions.\n"
        "Read the task carefully: do exactly what it asks (e.g. if it asks for a fraction, print a fraction).\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _clean_code(reply)
    try:
        compile(code, "sol.py", "exec")
    except Exception:
        return None
    res = env.python(code)
    out = (res.get("stdout") or "").strip()
    if out:
        return out
    return None


def _ask_direct(task, env):
    reply = env.small(
        task + "\n\nThink step by step, then reply with ONLY the final answer.",
        temperature=0.0, max_tokens=400,
    )
    return (reply or "").strip()


def _caesar_fix(task, answer):
    """If task mentions Caesar cipher and answer looks like a shifted English text, try all shifts."""
    if "caesar" not in task.lower() and "cipher" not in task.lower():
        return None
    # try all 26 shifts, pick the one that looks most like English
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    best, best_score = None, -1
    common = ["THE", "AND", "OF", "TO", "IN", "IS", "IT", "THAT", "FOR", "ON", "WITH", "AS", "BY", "AT", "THIS", "OR", "BE", "FROM", "ARE", "AN"]
    for shift in range(26):
        out = []
        for ch in answer:
            if ch.isalpha():
                base = "A" if ch.isupper() else "a"
                idx = (ord(ch) - ord(base) - shift) % 26
                out.append(chr(ord(base) + idx))
            else:
                out.append(ch)
        cand = "".join(out)
        up = cand.upper()
        score = sum(up.count(w) for w in common)
        if score > best_score:
            best, best_score = cand, score
    return best


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) Try letting the small model write a program.
    out = _ask_program(task, env)
    if out:
        # Caesar correction heuristic
        fixed = _caesar_fix(task, out)
        if fixed and fixed != out:
            # only replace if fixed looks better (more common words)
            common = ["THE", "AND", "OF", "TO", "IN", "IS", "IT", "THAT", "FOR", "ON", "WITH"]
            if sum(fixed.upper().count(w) for w in common) > sum(out.upper().count(w) for w in common):
                return fixed
        return out

    # 2) Fallback: ask small model directly for the answer.
    ans = _ask_direct(task, env)
    fixed = _caesar_fix(task, ans)
    if fixed and fixed != ans:
        common = ["THE", "AND", "OF", "TO", "IN", "IS", "IT", "THAT", "FOR", "ON", "WITH"]
        if sum(fixed.upper().count(w) for w in common) > sum(ans.upper().count(w) for w in common):
            return fixed
    return ans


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
