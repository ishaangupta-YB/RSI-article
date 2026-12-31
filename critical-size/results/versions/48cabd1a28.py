
"""Version 2. Improved answer extraction and strategy ordering."""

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
    # Strategy 1: Ask the small model directly for the answer (fast, works for many tasks)
    try:
        direct_prompt = (
            task.strip() +
            "\n\nGive ONLY the final answer, nothing else. No explanation, no 'Answer:' prefix, just the answer itself."
        )
        reply = env.small(direct_prompt, max_tokens=350)
        ans = _extract_clean_answer(reply)
        if ans:
            return ans
    except Exception:
        pass

    # Strategy 2: Ask the small model to write a Python program that solves it
    try:
        prog_prompt = (
            "Write a short Python program that computes and prints the answer to this task. "
            "The program must print ONLY the final answer value, nothing else.\n\n"
            "TASK:\n" + task.strip() + "\n\n"
            "Reply with only the Python code in a ```python block."
        )
        reply = env.small(prog_prompt, max_tokens=400)
        code = _extract_code(reply)
        if code:
            res = env.python(code, stdin="")
            out = (res.get("stdout") or "").strip()
            err = (res.get("stderr") or "")
            if out and "Traceback" not in err:
                ans = _extract_clean_answer(out)
                if ans:
                    return ans
    except Exception:
        pass

    # Strategy 3: Last resort - try direct again with different phrasing
    try:
        reply = env.small(
            "Task: " + task.strip() + "\nAnswer:",
            max_tokens=350,
        )
        ans = _extract_clean_answer(reply)
        if ans:
            return ans
    except Exception:
        pass

    return ""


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


def _extract_clean_answer(text):
    """Extract a clean final answer from potentially noisy text."""
    if not text:
        return None
    t = text.strip()
    if not t:
        return None

    # Remove common prefixes
    lower = t.lower()
    for p in ("answer:", "final answer:", "the answer is", "result:", "output:",
              "solution:", "answer is", "is", "="):
        if lower.startswith(p):
            t = t[len(p):].strip()
            lower = t.lower()

    # Get first non-empty line
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if not lines:
        return None

    first = lines[0]

    # Remove trailing period if not part of a number
    if first.endswith(".") and len(first) > 1 and not first[-2].isdigit():
        first = first[:-1].strip()

    # Remove surrounding quotes
    if len(first) >= 2 and first[0] in '"\'' and first[-1] == first[0]:
        first = first[1:-1]

    # If it's a long sentence, it's probably not a clean answer
    # But keep it if it looks like a list or short answer
    if len(first) > 200:
        return None

    return first if first else None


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
