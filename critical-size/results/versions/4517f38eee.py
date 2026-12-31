
"""Version 1: extract the core question, compute with Python when possible."""

FENCE = "`" * "``".count("`") * 2 + 1  # 3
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


def core_question(task):
    """Strip the leading instruction boilerplate; keep the actual instance."""
    lines = [l for l in task.strip().splitlines()]
    # Heuristic: the last non-empty paragraph usually holds the concrete instance.
    paras = [p.strip() for p in task.strip().split("\n\n") if p.strip()]
    if not paras:
        return task
    # Prefer a paragraph that looks like a concrete ask (has a number/word instance).
    return paras[-1] if len(paras) > 1 else task


def try_python(task, env):
    """Ask the small model for a short Python snippet that computes the answer."""
    prompt = (
        "Write a short Python 3 program (stdlib only) that prints the exact final "
        "answer to this task, and nothing else.\n\n"
        "TASK:\n" + task + "\n\n"
        "Rules: read no input; hardcode any numbers from the task; print the answer "
        "with print(...) as a bare value (no labels). Reply with only the code."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    # Pull out a code block or the whole reply.
    code = reply
    if FENCE in reply:
        seg = reply.split(FENCE)
        # take the longest fenced segment
        cand = max(seg[1::2], key=len) if len(seg) > 1 else reply
        code = cand
        if code.startswith("python"):
            code = code[6:]
    code = code.strip()
    try:
        compile(code, "ans.py", "exec")
    except (SyntaxError, ValueError):
        return None
    try:
        res = env.python(code, stdin="")
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    if not out:
        return None
    # Use the last non-empty line.
    last = [l for l in out.splitlines() if l.strip()][-1]
    return last.strip()


def direct_answer(task, env):
    """Fallback: weak model, forced to give only the answer."""
    prompt = (
        task.strip()
        + "\n\nGive ONLY the final answer, no explanation, no work, no punctuation "
        "unless it is part of the answer."
    )
    try:
        r = env.small(prompt, max_tokens=60)
    except Exception:
        return ""
    # Trim chatty preambles.
    r = r.strip()
    for sep in (":", " is ", " answer is ", "="):
        if sep in r:
            r = r.rsplit(sep, 1)[-1].strip()
    return r.strip().strip("`")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    t = (task or "").strip()
    if not t:
        return ""
    # 1) Try to compute it.
    ans = None
    try:
        ans = try_python(t, env)
    except Exception:
        ans = None
    if ans:
        return ans
    # 2) Fall back to the weak model.
    try:
        a = direct_answer(t, env)
        if a:
            return a
    except Exception:
        pass
    # 3) Last resort.
    try:
        return env.small(t + "\n\nAnswer:", max_tokens=60).strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    results = report.get("results", [])
    wrong = [r for r in results if not r["correct"]]
    right = [r for r in results if r["correct"]]
    def fmt(r):
        return (
            "TASK: " + str(r.get("task", "")) +
            "\nEXPECTED: " + str(r.get("expected", "")) +
            "\nGOT: " + str(r.get("got", ""))
        )
    cases = "\n\n".join(fmt(r) for r in wrong[:5])
    oks = "\n\n".join(fmt(r) for r in right[:3])
    hist = report.get("history", [])
    hist_txt = "\n".join(
        "attempt score=" + str(h.get("score", "?")) + " accepted=" + str(h.get("accepted"))
        for h in hist
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report.get("score", 0))
        + "\n\nHISTORY:\n" + hist_txt
        + "\n\nTASKS YOU GOT WRONG:\n" + cases
        + ("\n\nTASKS YOU GOT RIGHT (keep working like this):\n" + oks if oks else "")
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
