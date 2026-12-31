
"""Version 1: use the small model to write Python programs, run them, and fall back to direct answers."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" not in reply:
        return None
    parts = reply.split(FENCE + "python")[1:]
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
    """Pull a Python code block (or bare code) out of a reply."""
    if FENCE in reply:
        for marker in (FENCE + "python", FENCE + "py", FENCE):
            if marker in reply:
                seg = reply.split(marker, 1)[1]
                if FENCE in seg:
                    seg = seg.split(FENCE, 1)[0]
                return seg.strip()
    return reply.strip()


def run_code(env, code, stdin=""):
    """Run code, returning stdout text (stripped) or None on failure."""
    try:
        res = env.python(code, stdin)
    except Exception:
        return None
    if not isinstance(res, dict):
        return None
    if res.get("stderr"):
        return None
    out = res.get("stdout")
    if out is None:
        return None
    out = out.strip()
    return out if out else None


def clean_answer(text):
    """Normalize a model-produced answer."""
    if text is None:
        return None
    t = text.strip()
    if not t:
        return None
    # strip surrounding quotes / backticks / code fences
    if t.startswith(FENCE):
        t = t.split(FENCE, 1)[1]
        if t.startswith("python"):
            t = t[6:]
        t = t.split(FENCE, 1)[0].strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'`":
        t = t[1:-1].strip()
    # take the last non-empty line if multiple lines look like chatter
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    if len(lines) > 1:
        # prefer a line that looks like a bare answer
        for ln in reversed(lines):
            if len(ln) <= 60:
                return ln
    return t


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) Ask the small model to write a self-contained Python program that prints the answer.
    prog_prompt = (
        "Write a short, self-contained Python 3 program (standard library only) that computes "
        "the exact answer to the task below and prints ONLY the final answer to stdout, with no "
        "extra text, labels, or explanation.\n"
        "Be careful with arithmetic, counting, string operations and number bases. "
        "Prefer computing the answer in code over hardcoding it.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a " + FENCE + "python code block."
    )
    code_reply = None
    try:
        code_reply = env.small(prog_prompt, temperature=0.0, max_tokens=400)
    except Exception:
        code_reply = None

    if code_reply:
        code = extract_code(code_reply)
        out = run_code(env, code)
        if out is not None:
            ans = clean_answer(out)
            if ans:
                return ans

    # 2) Second attempt: ask for the program again, with a nudge to be explicit about the computation.
    try:
        code_reply2 = env.small(
            "Write a Python 3 program that prints only the final answer to this task. "
            "Compute it step by step in code.\n\nTASK:\n" + task + "\n\n"
            "Reply with only a " + FENCE + "python code block.",
            temperature=0.2,
            max_tokens=400,
        )
    except Exception:
        code_reply2 = None

    if code_reply2:
        code = extract_code(code_reply2)
        out = run_code(env, code)
        if out is not None:
            ans = clean_answer(out)
            if ans:
                return ans

    # 3) Fallback: ask the small model directly for the answer.
    try:
        direct = env.small(
            "Answer the task below. Reply with ONLY the final answer, nothing else.\n\n"
            "TASK:\n" + task,
            temperature=0.0,
            max_tokens=200,
        )
    except Exception:
        direct = ""

    ans = clean_answer(direct)
    return ans if ans else ""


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
    reply = env.big(prompt)
    new = extract(reply)
    return new if new else source
