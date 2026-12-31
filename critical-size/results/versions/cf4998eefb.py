
"""Version 2. Better strategy ordering and program validation."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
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
    # Strategy 1: Direct answer from the small model (good for logic/word problems).
    try:
        direct = env.small(
            task
            + "\n\nGive only the final answer, as concise as possible, no explanation.",
            max_tokens=250,
        )
        ans = _salvage_answer(direct)
        if ans:
            return ans
    except Exception:
        pass

    # Strategy 2: Ask the small model to write a program that COMPUTES the answer.
    try:
        prog_prompt = (
            "Write a short Python program that computes and prints the answer to this task. "
            "Do the actual computation in Python (loops, arithmetic, etc.), don't just print a literal. "
            "Print only the final answer.\n\nTASK:\n" + task
        )
        reply = env.small(prog_prompt, max_tokens=400)
        code = _extract_code(reply)
        if code and _is_computational(code):
            res = env.python(code, stdin="")
            out = (res.get("stdout") or "").strip()
            if out and "Traceback" not in (res.get("stderr") or ""):
                for line in out.splitlines():
                    line = line.strip()
                    if line:
                        return line
    except Exception:
        pass

    # Strategy 3: Direct answer again with different phrasing (retry).
    try:
        direct = env.small(
            "Question: " + task + "\nAnswer:",
            max_tokens=250,
        )
        ans = _salvage_answer(direct)
        if ans:
            return ans
    except Exception:
        pass

    return ""


def _is_computational(code):
    """Heuristic: does the code actually compute something?"""
    lowered = code.lower()
    # must have some operation beyond a bare print of a literal
    indicators = ["for ", "while ", "+", "-", "*", "/", "=", "len(", "sum(", "range("]
    return any(i in lowered for i in indicators)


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


def _salvage_answer(text):
    """Try to pull a clean final answer out of a noisy reply."""
    t = text.strip()
    if not t:
        return None
    for p in ("answer:", "final answer:", "the answer is", "result:", "output:"):
        if t.lower().startswith(p):
            t = t[len(p):].strip()
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if lines:
        first = lines[0]
        if first.endswith(".") and not first[-2:-1].isdigit():
            first = first[:-1].strip()
        if first:
            return first
    return None


def improve(source, report, env):
    """Write a better version of this file."""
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
