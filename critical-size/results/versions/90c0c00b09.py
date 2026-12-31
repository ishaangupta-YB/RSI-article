
"""Version 3: self-improving agent. solve() writes and runs code via the small model, with careful extraction, verification, and fallbacks."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]]
    blocks += [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a python program out of a small-model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    return reply


def clean_code(code):
    """Remove lines that are clearly prose, keep code-like lines."""
    lines = code.splitlines()
    out = []
    started = False
    for ln in lines:
        s = ln.strip()
        if not started:
            if s == "" or s.startswith(("#", "def ", "import ", "from ", "print", "class ", "@")):
                started = True
                out.append(ln)
            elif s.startswith(("Here", "This", "The ", "We ", "```", "Sure", "Note", "I ", "So ", "To ")):
                continue
            else:
                started = True
                out.append(ln)
        else:
            out.append(ln)
    return "\n".join(out)


def _run(env, code, stdin=""):
    """Run code with env.python, return stdout or None."""
    try:
        r = env.python(code, stdin)
    except Exception:
        return None
    if not isinstance(r, dict):
        return None
    out = r.get("stdout", "")
    if out is None:
        return None
    return out


def _last_line(out):
    if out is None:
        return ""
    lines = [l for l in out.strip().splitlines() if l.strip()]
    return lines[-1].strip() if lines else ""


def _looks_like_error(out, err):
    if not out or not out.strip():
        return True
    low = out.lower()
    if "traceback" in low or "error" in low:
        return True
    return False


def _verify(env, task, candidate):
    """Ask the small model to sanity-check an answer against the task. Returns True/False/None."""
    prompt = (
        "Decide if the proposed answer below is the correct final answer to the task. "
        "Answer with exactly one word: YES or NO. Be strict about format (e.g., fractions, hex, plain text).\n\n"
        "TASK:\n" + task + "\n\nPROPOSED ANSWER:\n" + candidate + "\n\nIs it correct? (YES/NO):"
    )
    try:
        r = env.small(prompt, temperature=0.0, max_tokens=10)
    except Exception:
        return None
    if not r:
        return None
    up = r.strip().upper()
    if up.startswith("YES"):
        return True
    if up.startswith("NO"):
        return False
    return None


def solve(task, env):
    """Answer one task: ask the small model for a program, run it, verify, fall back."""
    calls = {"n": 0}

    def small(prompt, **kw):
        calls["n"] += 1
        return env.small(prompt, **kw)

    # Attempt 1: program that computes the answer
    program_prompt = (
        "Write a short Python 3 program that solves the task below. "
        "The program must read no input and print exactly the final answer (a single line, no extra text). "
        "Use only the standard library. Do not use input(). "
        "Compute the answer programmatically — do NOT hardcode a guessed answer. "
        "Pay attention to the required output format stated in the task (fraction, hex, plain text, etc.). "
        "Output ONLY the code, no explanation, no markdown fences.\n\n"
        "TASK:\n" + task + "\n\nPROGRAM:"
    )
    reply = small(program_prompt, temperature=0.0, max_tokens=350)
    code = clean_code(extract_code(reply))
    out = _run(env, code)
    ans1 = _last_line(out)
    if ans1 and not _looks_like_error(out, ""):
        # quick sanity check only if we have budget
        if calls["n"] < 2:
            ok = _verify(env, task, ans1)
            if ok is True:
                return ans1
            if ok is None:
                return ans1
            # ok is False -> try again

    # Attempt 2: more explicit program, with hint about format
    program_prompt2 = (
        "Write a Python 3 program that prints the exact final answer for this task. "
        "Print only the answer, no labels, no extra text. Use print(...). No input(). "
        "Do not hardcode the answer; compute it. Match the required format exactly "
        "(e.g., reduced fraction like 19/40, hex like 0x12875, plain decrypted text).\n\n"
        "TASK:\n" + task + "\n\nPROGRAM:"
    )
    reply2 = small(program_prompt2, temperature=0.0, max_tokens=350)
    code2 = clean_code(extract_code(reply2))
    out2 = _run(env, code2)
    ans2 = _last_line(out2)
    if ans2 and not _looks_like_error(out2, ""):
        if ans1 and ans2 != ans1 and calls["n"] < 3:
            ok = _verify(env, task, ans2)
            if ok is True:
                return ans2
            if ok is None:
                return ans2
        else:
            return ans2

    # Fallback: direct answer
    if calls["n"] < 3:
        direct = small(
            "Solve the task and reply with ONLY the final answer, nothing else. "
            "Match the required format exactly.\n\nTASK:\n" + task + "\n\nANSWER:",
            temperature=0.0,
            max_tokens=200,
        )
        ans3 = direct.strip().splitlines()[-1].strip() if direct.strip() else ""
        if ans3:
            return ans3

    return ans1 or ans2 or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. "
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method. "
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey ideas: have solve() ask the small model to write a Python program that computes the answer "
        "(not hardcodes it), run it with env.python, take the printed last line as the answer, and verify with a "
        "cheap YES/NO check when budget allows. Clean stray prose from the model's code. Fall back to a direct "
        "answer if execution fails or verification says NO. Keep within limits (<=3 small calls, <=6 python runs).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
