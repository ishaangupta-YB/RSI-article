
"""Version 1: solve() has the small model write a Python program that computes
the answer, runs it, and falls back to a direct answer. improve() rewrites the
file using the failure report."""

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


def extract_code(reply):
    """Pull a Python program out of a model reply (strip code fences)."""
    if not reply:
        return ""
    if FENCE in reply:
        parts = reply.split(FENCE)
        # prefer fenced blocks; pick the longest compilable one
        candidates = [p for p in parts[1::2]] if len(parts) >= 3 else [p for p in parts]
        best = ""
        for c in candidates:
            c = c.splitlines()
            if c and c[0].strip().startswith("python"):
                c = c[1:]
            c = "\n".join(c).strip()
            try:
                compile(c, "task.py", "exec")
            except (SyntaxError, ValueError):
                continue
            if len(c) > len(best):
                best = c
        if best:
            return best
    body = reply.strip()
    try:
        compile(body, "task.py", "exec")
        return body
    except (SyntaxError, ValueError):
        return ""


def run_code(env, code):
    """Run a candidate program; return its last stdout line or None."""
    if not code:
        return None
    try:
        r = env.python(code)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if out:
        return out.splitlines()[-1].strip()
    return None


def solve(task, env):
    """Answer one task by having the small model write a program, then running it."""
    prompt = (
        "Write a complete Python 3 program (standard library only) that computes the "
        "final answer to the task below. The program must take no input and must print "
        "exactly one line: the final answer only, with no labels, units, or explanation. "
        "Compute the answer in the program; do not just hardcode a guess unless the task "
        "is pure trivia with no computation.\n\nTask:\n" + task
    )
    code = extract_code(env.small(prompt, max_tokens=400))
    ans = run_code(env, code)
    if ans is None and code:
        # one repair attempt: show the error to the model
        try:
            r = env.python(code)
            err = (r.get("stderr") or "no output")[:300]
        except Exception:
            err = "unknown error"
        fix = env.small(
            prompt + "\n\nYour previous program was:\n" + FENCE + "python\n" + code + "\n" + FENCE +
            "\nIt failed with this error:\n" + err +
            "\n\nWrite a corrected complete Python 3 program that prints exactly one line: the final answer.",
            max_tokens=400,
        )
        ans = run_code(env, extract_code(fix))
    if ans is not None and ans != "":
        return ans
    # fallback: ask the small model directly for the answer
    reply = env.small(task + "\n\nReply with only the final answer, nothing else.").strip()
    return reply.splitlines()[-1].strip() if reply else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) for r in wrong
    )
    history = ""
    for h in report.get("history", [])[-2:]:
        history += "\nEARLIER ATTEMPT score " + str(h.get("score")) + " accepted=" + str(h.get("accepted"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method, not just these cases.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Notes: env.small is weak at arithmetic and spelling but decent at writing short Python programs; "
        "solve() already asks it to write a program and runs it with env.python. Consider when that strategy fails "
        "(e.g. pure trivia, string formatting of answers) and how to recover.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
