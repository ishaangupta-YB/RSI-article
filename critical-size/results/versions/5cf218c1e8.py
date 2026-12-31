
"""Version 2: write a Python program with the small model, run it, and use its stdout as the answer.
Adds: retry with error feedback, better code extraction, direct-answer fallback, and self-checking."""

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


def extract_code(reply):
    """Pull a Python program out of the small model's reply."""
    if FENCE in reply:
        parts = reply.split(FENCE)
        cands = []
        for i in range(1, len(parts), 2):
            block = parts[i]
            nl = block.find("\n")
            if nl != -1 and block[:nl].strip().lower() in ("python", "py", "python3"):
                block = block[nl + 1:]
            cands.append(block)
        for b in cands:
            try:
                compile(b, "prog.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        pass
    lines = reply.splitlines()
    start = None
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith(("import ", "from ", "def ", "print(", "#")):
            start = i
            break
    if start is not None:
        return "\n".join(lines[start:])
    return reply


def _run(env, code):
    """Run code, return (stdout, stderr)."""
    try:
        out = env.python(code)
    except Exception as e:
        return "", str(e)
    return (out.get("stdout") or "").strip(), (out.get("stderr") or "").strip()


def solve(task, env):
    """Answer one task by having the small model write a program that computes it."""
    base_prompt = (
        "Write a short Python 3 program that solves the problem below and prints ONLY the final answer "
        "(no explanations, no extra text). Use only the standard library. The program must run in under 4 seconds.\n"
        "Be careful with arithmetic: let Python do the computation, do not compute by hand.\n"
        "If the problem asks for text (e.g. decryption), print the text itself, not code or a description.\n\n"
        "PROBLEM:\n" + task + "\n\n"
        "Reply with only the Python program in one " + FENCE + "python code block."
    )
    last_good = None
    last_err = ""
    for attempt in range(3):
        if attempt == 0:
            p = base_prompt
        elif attempt == 1:
            p = base_prompt + "\n\nYour previous program failed or printed nothing. Write a correct, complete program."
        else:
            p = (
                base_prompt
                + "\n\nYour previous program produced this error or empty output:\n"
                + (last_err[:500] or "(empty output)")
                + "\nFix it and write a complete, correct program."
            )
        try:
            reply = env.small(p, temperature=0.0, max_tokens=350)
        except Exception:
            continue
        code = extract_code(reply)
        stdout, stderr = _run(env, code)
        if stdout and not stderr:
            return stdout
        if stdout:
            last_good = stdout
        last_err = stderr or "empty output"
    if last_good:
        return last_good
    # fallback: ask the small model directly for the answer
    try:
        ans = env.small(
            task + "\n\nThink step by step, then reply with ONLY the final answer.",
            temperature=0.0,
            max_tokens=200,
        ).strip()
        return ans
    except Exception:
        return ""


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
