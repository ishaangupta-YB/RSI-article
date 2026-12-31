
"""Version 2. Better prompting, verification, and answer formatting."""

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
    # Strategy 1: Ask small model to write a Python program, run it, verify output
    try:
        prog_prompt = (
            "Write a Python program that computes and prints the answer to this task. "
            "The program must print ONLY the final answer with no extra text, no labels, no explanations.\n\n"
            "TASK:\n" + task + "\n\n"
            "Reply with only the Python code in a ```python block."
        )
        reply = env.small(prog_prompt, max_tokens=400)
        code = _extract_code(reply)
        if code:
            res = env.python(code, stdin="")
            out = (res.get("stdout") or "").strip()
            err = (res.get("stderr") or "")
            if out and "Traceback" not in err:
                # Get last non-empty line (in case of warnings) or first
                lines = [l.strip() for l in out.splitlines() if l.strip()]
                if lines:
                    ans = lines[-1]
                    if _looks_valid(ans, task):
                        return ans
    except Exception:
        pass

    # Strategy 2: Ask small model directly with clearer formatting instructions
    try:
        direct_prompt = (
            "TASK:\n" + task + "\n\n"
            "Reply with ONLY the final answer. No explanation, no labels, no extra text."
        )
        direct = env.small(direct_prompt, max_tokens=350)
        ans = _clean_answer(direct, task)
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


def _looks_valid(ans, task):
    """Basic sanity check on an answer."""
    if not ans:
        return False
    # Reject obvious errors
    bad = ["error", "traceback", "none", "null", "undefined"]
    if ans.lower() in bad:
        return False
    return True


def _clean_answer(text, task):
    """Clean up a direct answer from the model."""
    t = text.strip()
    if not t:
        return None
    # Strip code fences
    if t.startswith(FENCE):
        t = t.split(FENCE)[-1].strip() if t.count(FENCE) >= 2 else t
    # Strip common prefixes
    prefixes = ["answer:", "final answer:", "the answer is", "result:", "output:", "i think"]
    tl = t.lower()
    for p in prefixes:
        if tl.startswith(p):
            t = t[len(p):].strip()
            tl = t.lower()
            break
    # Take first line if multi-line
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if lines:
        t = lines[0]
    # Remove trailing period (but not decimal points)
    if t.endswith(".") and len(t) > 1 and not t[-2].isdigit():
        t = t[:-1].strip()
    # Check format requirements from task
    if "comma-separated" in task.lower() and "," not in t:
        # Task wants comma-separated but we didn't get it - probably wrong
        pass
    return t if t else None


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:8]
    cases = "\n\n".join(
        "TASK: " + str(r["task"]) +
        "\nEXPECTED: " + str(r["expected"]) +
        "\nGOT: " + str(r["got"]) +
        (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on unseen task types, so improve the general method.\n"
        "You may also change improve(). Keep both functions and their arguments.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
