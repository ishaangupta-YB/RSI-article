
"""Version 2: solve by writing and running Python; verify results; use multiple strategies."""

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
    """Pull a python code block out of a small-model reply (or the whole reply)."""
    if FENCE in reply:
        parts = reply.split(FENCE + "python")
        if len(parts) > 1:
            return parts[1].split(FENCE, 1)[0]
        parts = reply.split(FENCE)
        if len(parts) >= 3:
            return parts[1]
    return reply.strip()


def clean_stdout(s):
    """Take the last non-empty line of stdout as the answer."""
    lines = [ln.strip() for ln in s.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def run_program(env, code, stdin=""):
    """Compile and run code; return (stdout_last_line, stderr_text, ok)."""
    try:
        compile(code, "prog.py", "exec")
    except (SyntaxError, ValueError) as e:
        return "", str(e), False
    try:
        res = env.python(code, stdin=stdin)
    except Exception as e:
        return "", str(e), False
    out = clean_stdout(res.get("stdout", "") or "")
    err = (res.get("stderr", "") or "").strip()
    return out, err, True


def ask_program(env, task, extra="", max_tokens=400):
    """Ask small model to write a program that prints the answer."""
    prompt = (
        "Write a short Python 3 program (standard library only) that computes the answer to this task "
        "and prints ONLY the final answer on the last line. Do not use input(). "
        "Do not hardcode the answer; compute it from the task data.\n\n"
        "TASK:\n" + task + "\n\n" + extra +
        "Reply with only a ```python code block."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=max_tokens)
    return extract_code(reply)


def ask_direct(env, task, extra="", max_tokens=300):
    """Ask small model directly for the final answer."""
    prompt = task + "\n\n" + extra + "Think briefly, then reply with ONLY the final answer."
    reply = env.small(prompt, temperature=0.0, max_tokens=max_tokens)
    return clean_stdout(reply)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    candidates = []

    # Attempt 1: program that computes the answer.
    code = ask_program(env, task)
    out, err, ok = run_program(env, code) if code else ("", "no code", False)
    if ok and out and not err:
        candidates.append(out)
        # If program succeeded cleanly, trust it.
        return out

    # Attempt 2: direct answer from small model.
    ans = ask_direct(env, task)
    if ans:
        candidates.append(ans)

    # Attempt 3: retry program generation with error feedback.
    if code is not None and err:
        extra = (
            "PREVIOUS CODE:\n" + FENCE + "python\n" + code + "\n" + FENCE + "\n\n"
            "ERROR:\n" + err[-500:] + "\n\nFix the program so it prints ONLY the final answer.\n\n"
        )
        code3 = ask_program(env, task, extra=extra)
        out3, err3, ok3 = run_program(env, code3) if code3 else ("", "no code", False)
        if ok3 and out3 and not err3:
            return out3

    if candidates:
        return candidates[0]
    return ans or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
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
    try:
        return extract(env.big(prompt))
    except Exception:
        return source
