
"""Version 2: write a Python program with the small model, run it, and use its stdout as the answer.
Improvements: better extraction, retry with error feedback, fallback to direct answer, and a self-check."""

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


def clean(s):
    """Strip whitespace and common wrappers."""
    if s is None:
        return ""
    s = s.strip()
    # strip surrounding quotes if the model wrapped the answer
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        s = s[1:-1].strip()
    return s


def solve(task, env):
    """Answer one task by having the small model write a program that computes it."""
    base_prompt = (
        "Write a short Python 3 program that solves the problem below and prints ONLY the final answer "
        "(no explanations, no extra text, no units unless asked). Use only the standard library. "
        "The program must run in under 4 seconds.\n"
        "Be careful with arithmetic and parsing: let Python do the computation, do not compute by hand. "
        "If the problem gives data in a non-decimal base or with letters, parse it properly.\n\n"
        "PROBLEM:\n" + task + "\n\n"
        "Reply with only the Python program in one " + FENCE + "python code block."
    )
    last_good = None
    feedback = ""
    for attempt in range(2):
        p = base_prompt if attempt == 0 else (
            base_prompt
            + "\n\nYour previous program was wrong or failed. "
            + feedback
            + "\nWrite a correct, complete program that prints only the final answer."
        )
        try:
            reply = env.small(p, temperature=0.0, max_tokens=350)
        except Exception:
            continue
        code = extract_code(reply)
        try:
            out = env.python(code)
        except Exception as e:
            feedback = "It raised an error."
            continue
        stdout = clean(out.get("stdout"))
        stderr = (out.get("stderr") or "").strip()
        if stdout and not stderr:
            return stdout
        if stdout:
            last_good = stdout
            feedback = "It printed output but also wrote to stderr."
        else:
            feedback = "It printed nothing."
    if last_good:
        return last_good
    # fallback: ask the small model directly for the answer
    try:
        ans = env.small(
            task + "\n\nSolve carefully step by step, then reply with ONLY the final answer (no units unless asked).",
            temperature=0.0,
            max_tokens=200,
        )
        return clean(ans)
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
