
"""Version 2: stronger solve() with a robust code-generation path and better answer extraction."""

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


def _try_python(env, code, stdin=""):
    """Run python safely, return stdout or None."""
    try:
        r = env.python(code, stdin)
        out = (r.get("stdout") or "").strip()
        err = (r.get("stderr") or "").strip()
        if out:
            return out
        if err:
            return None
        return out
    except Exception:
        return None


def _looks_computational(task):
    lowered = task.lower()
    hints = [
        "how many", "count", "total", "sum", "reverse", "minimum",
        "maximum", "swap", "given a", "return", "solve", "compute",
        "calculate", "list of", "string", "binary", "legs", "convert",
        "base-", "probability", "odds", "fraction", "decrypt", "cipher",
        "caesar", "flip", "dice", "roll", "exactly", "at least",
        "modulo", "gcd", "lcm", "factorial", "prime", "fibonacci",
        "equation", "algebra", "percent", "average", "median",
    ]
    return sum(h in lowered for h in hints) >= 1


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: try to generate and run a Python program.
    if _looks_computational(task):
        prog_prompt = (
            "Write a short, self-contained Python program that reads nothing "
            "from stdin, computes the answer to the task below, and prints "
            "ONLY the final answer (no extra text, no explanation). "
            "Use only the standard library. The task:\n\n"
            + task
            + "\n\nReply with only the Python code in a ```python block."
        )
        try:
            prog_reply = env.small(prog_prompt, max_tokens=400)
            code = extract_code(prog_reply)
            if code:
                out = _try_python(env, code)
                if out is not None and out.strip() and len(out.strip()) < 500:
                    return out.strip()
        except Exception:
            pass

    # Attempt 2: direct answer from the small model.
    ans = env.small(
        task
        + "\n\nThink step by step briefly, then reply with ONLY the final "
        "answer on the last line, nothing else. No explanation, no "
        "punctuation unless required.",
        max_tokens=350,
    )
    ans = _clean(ans)

    # Attempt 3: second opinion if the first answer looks uncertain or too long.
    if not ans or len(ans) > 200:
        ans2 = env.small(
            task + "\n\nReply with only the final answer.",
            max_tokens=350,
        )
        ans2 = _clean(ans2)
        if ans2 and len(ans2) <= 200:
            ans = ans2

    return ans


def _clean(text):
    """Strip common wrappers from a model reply."""
    if text is None:
        return ""
    t = text.strip()
    # Strip code fences
    if t.startswith("```"):
        parts = t.split("```")
        if len(parts) >= 3:
            t = parts[1]
            if "\n" in t:
                first, rest = t.split("\n", 1)
                if first.strip() in ("python", "py", "text", ""):
                    t = rest
    t = t.strip()
    # Strip leading labels like "Answer:" or "FINAL:"
    for label in ("answer:", "final answer:", "final:", "result:"):
        if t.lower().startswith(label):
            t = t[len(label):].strip()
    # Strip surrounding quotes
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1]
    # If multiline, take the last non-empty line (likely the final answer).
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    if len(lines) > 1:
        t = lines[-1]
    return t.strip()


def extract_code(reply):
    """Extract a python code block from a reply, or None."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            return None
        code = parts[0]
        if code.startswith("python\n"):
            code = code[len("python\n"):]
        candidates = [code]
    else:
        candidates = [p.split(FENCE, 1)[0] for p in parts]
    for c in candidates:
        try:
            compile(c, "snippet.py", "exec")
            return c
        except (SyntaxError, ValueError):
            continue
    return candidates[0] if candidates else None


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    lines = []
    for r in wrong:
        lines.append(
            "TASK: " + str(r["task"])
            + "\nEXPECTED: " + str(r["expected"])
            + "\nGOT: " + str(r.get("got", ""))
            + "\nERROR: " + str(r.get("error", ""))
        )
    cases = "\n\n".join(lines)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nIMPORTANT GUIDANCE:\n"
        "- solve() must use env.small (the weak model) for reasoning, but may use "
        "env.python to verify or compute answers.\n"
        "- For arithmetic / logic / reversal / counting / base-conversion / cipher "
        "tasks, prefer generating a small Python program and running it via "
        "env.python.\n"
        "- For commonsense / relation / word tasks, ask env.small directly but "
        "instruct it to reply with ONLY the final answer.\n"
        "- Always clean the reply (strip code fences, labels, extra whitespace).\n"
        "- Return a plain string.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
