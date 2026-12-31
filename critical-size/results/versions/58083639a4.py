
"""Version 2. Better prompting, multiple strategies, answer validation."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Detect if the task embeds a specific input to process (code-like task)
    needs_code = _looks_like_coding_task(task)

    if needs_code:
        ans = _try_code(task, env)
        if ans is not None:
            return ans

    # Direct answer from small model
    ans = _try_direct(task, env)
    if ans is not None:
        return ans

    # If direct failed and we haven't tried code yet, try it
    if not needs_code:
        ans = _try_code(task, env)
        if ans is not None:
            return ans

    return ""


def _looks_like_coding_task(task):
    t = task.lower()
    markers = [
        "return the", "write a function", "def ", "given a",
        "determine the", "now, determine", "following binary string",
        "input:", "stdin",
    ]
    return any(m in t for m in markers)


def _try_code(task, env):
    """Ask small model to write a program, run it, return first output line."""
    try:
        prompt = (
            "Write a short Python program that computes the answer to the task below. "
            "Print ONLY the final answer, nothing else. No input() calls; hardcode any given input.\n\n"
            "TASK:\n" + task + "\n\n"
            "Think briefly about the correct approach, then reply with the Python code "
            "in a ```python block."
        )
        reply = env.small(prompt, max_tokens=400)
        code = _extract_code(reply)
        if not code:
            return None
        res = env.python(code, stdin="")
        out = (res.get("stdout") or "").strip()
        err = (res.get("stderr") or "")
        if out and "Traceback" not in err:
            for line in out.splitlines():
                line = line.strip()
                if line:
                    return _clean(line)
    except Exception:
        pass
    return None


def _try_direct(task, env):
    """Ask small model directly for the answer."""
    try:
        prompt = (
            "Answer the task below. Reply with ONLY the final answer, no explanation.\n\n"
            "TASK:\n" + task
        )
        reply = env.small(prompt, max_tokens=350)
        ans = _salvage_answer(reply)
        if ans:
            return ans
    except Exception:
        pass
    return None


def _extract_code(text):
    """Pull a python code block out of text."""
    for fence in (FENCE + "python", FENCE):
        if fence in text:
            try:
                after = text.split(fence, 1)[1]
                code = after.split(FENCE, 1)[0]
                compile(code, "<x>", "exec")
                return code
            except Exception:
                continue
    try:
        compile(text, "<x>", "exec")
        if "print" in text:
            return text
    except Exception:
        pass
    return None


def _clean(line):
    """Light cleanup of an output line."""
    t = line.strip()
    for p in ("answer:", "final answer:", "the answer is", "result:", "output:"):
        if t.lower().startswith(p):
            t = t[len(p):].strip()
    if t.endswith(".") and not t[-2:-1].isdigit():
        t = t[:-1].strip()
    return t


def _salvage_answer(text):
    """Try to pull a clean final answer out of a noisy reply."""
    t = text.strip()
    if not t:
        return None
    t = _clean(t)
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if lines:
        return _clean(lines[0])
    return None


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
