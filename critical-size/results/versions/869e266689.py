
"""Version 3: validate program output, prefer direct reasoning when output looks bad."""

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


def _clean(ans):
    """Normalize a candidate answer string."""
    if ans is None:
        return None
    s = str(ans).strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1].strip()
    return s


def _run(code, env, stdin=""):
    """Run code with env.python, returning (ok, stdout, stderr)."""
    try:
        r = env.python(code, stdin)
    except Exception as e:  # noqa
        return False, "", str(e)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    return (not err), out, err


def _plausible(ans):
    """Reject obviously broken answers (empty, huge, or tracebacks)."""
    if not ans:
        return False
    if len(ans) > 200:
        return False
    if "Traceback" in ans or "Error" in ans:
        return False
    return True


PROG_PROMPT = (
    "Write a short, correct Python 3 program that prints the answer to the "
    "problem below. The program must read nothing from stdin and print only "
    "the final answer (no explanation, no extra text). Use the standard "
    "library only.\n\n"
    "Guidance for common traps:\n"
    "- Letter counting: use sum(ch == 'x' for ch in text) on the exact quoted text.\n"
    "- Family relationships: model the family explicitly (e.g. a set of siblings); "
    "remember that Mary's sisters are also sisters of her brothers.\n"
    "- Rate/time problems: time = distance / rate; compute each time separately "
    "then subtract, and print the difference (not a distance).\n"
    "- Base conversion: use int(s, base_from) then convert to base_to with a loop; "
    "digits above 9 are lowercase a-z.\n"
    "- Probability: count outcomes explicitly rather than using formulas.\n\n"
    "PROBLEM:\n{task}\n\n"
    "Reply with only the Python program in one ```python code block."
)

FIX_PROMPT = (
    "The following Python program was meant to solve the problem but failed "
    "or produced a suspicious answer.\n\n"
    "PROBLEM:\n{task}\n\nPROGRAM:\n{code}\n\nSTDERR:\n{err}\nSTDOUT:\n{out}\n\n"
    "A previous attempt suggested the answer might be: {hint}\n\n"
    "Write a corrected Python 3 program that prints only the final answer. "
    "Reply with only the program in one ```python code block."
)

DIRECT_PROMPT = (
    "Solve the problem below carefully. Think step by step, then on the "
    "last line output exactly the final answer with no extra words.\n\n"
    "PROBLEM:\n{task}\n\n"
    "End your reply with a line of the form:\nANSWER: <final answer>"
)


def _ask_program(task, env):
    reply = env.small(PROG_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
    return extract_code(reply)


def _ask_direct(task, env):
    reply = env.small(DIRECT_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
    if "ANSWER:" in reply:
        return _clean(reply.rsplit("ANSWER:", 1)[1].splitlines()[0])
    lines = [l for l in reply.strip().splitlines() if l.strip()]
    return _clean(lines[-1]) if lines else None


def _last_line(out):
    lines = [l for l in out.splitlines() if l.strip()]
    return _clean(lines[-1]) if lines else None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    calls = 0
    candidates = []

    # Attempt 1: write a program and run it.
    code1 = _ask_program(task, env)
    calls += 1
    ok, out, err = _run(code1, env)
    ans1 = _last_line(out) if ok else None
    if _plausible(ans1):
        return ans1
    if ans1:
        candidates.append(ans1)

    # Attempt 2: reason directly (small model is often better at word problems).
    direct = None
    if calls < 3:
        direct = _ask_direct(task, env)
        calls += 1
        if _plausible(direct):
            return direct

    # Attempt 3: fix the program using the error/output and the direct hint.
    if calls < 3:
        reply = env.small(
            FIX_PROMPT.format(
                task=task, code=code1, err=err, out=out,
                hint=direct or "unknown",
            ),
            temperature=0.0, max_tokens=400,
        )
        code2 = extract_code(reply)
        calls += 1
        ok2, out2, err2 = _run(code2, env)
        ans2 = _last_line(out2) if ok2 else None
        if _plausible(ans2):
            return ans2
        if ans2:
            candidates.append(ans2)

    # Last resort: return any plausible candidate, else empty.
    for c in candidates:
        if _plausible(c):
            return c
    if direct:
        return direct
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    right = [r for r in report["results"] if r["correct"]][:2]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    good = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"]
        for r in right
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
        + "\n\nSOME TASKS YOU GOT RIGHT (for reference):\n" + good
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
