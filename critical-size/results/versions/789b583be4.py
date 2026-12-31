
"""Version 1: use the small model to write Python programs, run them, and retry on failure."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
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
    """Pull a python code block out of a model reply (loose)."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body.strip()
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body.strip()
    return reply.strip()


def run_code(code, stdin=""):
    """Run code with env.python, returning (ok, stdout, stderr)."""
    try:
        r = env_python(code, stdin)
    except Exception as e:  # noqa
        return False, "", str(e)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    return (not err), out, err


# A tiny indirection so run_code can reach env without passing it everywhere.
env_python = None


def _clean(ans):
    """Normalize a candidate answer string."""
    if ans is None:
        return None
    s = str(ans).strip()
    # Strip common wrapping quotes / whitespace / trailing periods.
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1].strip()
    return s


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    global env_python
    env_python = env.python

    # Attempt 1: ask the small model to write a self-contained Python program
    # that prints the answer, then run it.
    prompt1 = (
        "Write a short, correct Python 3 program that prints the answer to the "
        "problem below. The program must read nothing from stdin and print only "
        "the final answer (no explanation, no extra text). Use the standard "
        "library only. Be careful with arithmetic, base conversion, and "
        "counting problems.\n\n"
        "PROBLEM:\n" + task + "\n\n"
        "Reply with only the Python program in one ```python code block."
    )
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=400)
    code1 = extract_code(reply1)
    ok, out, err = run_code(code1)
    if ok and out:
        return _clean(out.splitlines()[-1])

    # Attempt 2: ask the model to reason step by step and give the final answer
    # directly (good for problems where a program is overkill).
    prompt2 = (
        "Solve the problem below carefully. Think step by step, then on the "
        "last line output exactly the final answer with no extra words.\n\n"
        "PROBLEM:\n" + task + "\n\n"
        "End your reply with a line of the form:\nANSWER: <final answer>"
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    ans2 = None
    if "ANSWER:" in reply2:
        ans2 = _clean(reply2.rsplit("ANSWER:", 1)[1].splitlines()[0])
    elif reply2.strip():
        ans2 = _clean(reply2.strip().splitlines()[-1])

    # Attempt 3: fix the first program using the error / wrong output.
    if ans2 is None or not ans2:
        prompt3 = (
            "The following Python program was meant to solve the problem but "
            "failed.\n\nPROBLEM:\n" + task + "\n\nPROGRAM:\n" + code1 +
            "\n\nSTDERR:\n" + err + "\nSTDOUT:\n" + out +
            "\n\nWrite a corrected Python 3 program that prints only the final "
            "answer. Reply with only the program in one ```python code block."
        )
        reply3 = env.small(prompt3, temperature=0.0, max_tokens=400)
        code3 = extract_code(reply3)
        ok3, out3, err3 = run_code(code3)
        if ok3 and out3:
            return _clean(out3.splitlines()[-1])

    if ans2:
        return ans2
    # Last resort: return whatever we have.
    return _clean(out) if out else ""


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
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
