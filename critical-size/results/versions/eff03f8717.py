
"""Version 2: improved solve() with better prompting and verification."""

FENCE = "`" * 3


def _clean(text):
    """Strip common wrappers from a model reply."""
    if text is None:
        return ""
    t = text.strip()
    # Strip code fences
    while t.startswith("```"):
        parts = t.split("```")
        if len(parts) >= 3:
            t = parts[1]
            if "\n" in t:
                first, rest = t.split("\n", 1)
                if first.strip() in ("python", "py", "text", ""):
                    t = rest
        else:
            break
    t = t.strip()
    # Strip leading labels
    lowered = t.lower()
    for label in ("answer:", "final answer:", "final:", "result:", "output:"):
        if lowered.startswith(label):
            t = t[len(label):].strip()
            lowered = t.lower()
    # Strip surrounding quotes
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1]
    # If it's a multi-line reply, take the last non-empty line (often the answer)
    lines = [l.strip() for l in t.split("\n") if l.strip()]
    if len(lines) > 1:
        # Heuristic: if last line is short and doesn't look like prose, use it
        last = lines[-1]
        if len(last) < 100 and not last.endswith("."):
            t = last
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


def _try_python(env, code, stdin=""):
    """Run python safely, return stdout or None."""
    try:
        r = env.python(code, stdin)
        out = (r.get("stdout") or "").strip()
        err = (r.get("stderr") or "").strip()
        if err and not out:
            return None
        return out
    except Exception:
        return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    lowered = task.lower()

    # Categorize the task
    computational_hints = [
        "how many", "count", "total", "sum", "reverse", "minimum",
        "maximum", "swap", "given a", "return", "solve", "compute",
        "calculate", "list of", "binary", "probability", "convert",
        "base-", "exactly", "flips", "coin", "alternating",
    ]
    word_hints = [
        "spell", "backward", "word", "anagram", "letter",
    ]

    looks_computational = sum(h in lowered for h in computational_hints) >= 1
    looks_word = sum(h in lowered for h in word_hints) >= 1

    # For word tasks like "spell backward", just ask the small model directly
    if looks_word and not looks_computational:
        ans = env.small(
            task + "\n\nReply with ONLY the final answer, nothing else.",
            max_tokens=350,
        )
        ans = _clean(ans)
        if ans:
            return ans

    # Attempt 1: generate a Python program for computational tasks
    if looks_computational:
        prog_prompt = (
            "Write a short Python program that computes the answer to the task below. "
            "The program should print ONLY the final answer (no extra text, no input()). "
            "Handle all the details of the task in the code.\n\n"
            "Task:\n" + task + "\n\n"
            "Reply with only the Python code in a ```python block."
        )
        try:
            prog_reply = env.small(prog_prompt, max_tokens=400)
            code = extract_code(prog_reply)
            if code:
                out = _try_python(env, code)
                if out is not None and out.strip() and len(out.strip()) < 500:
                    # Take just the last line if multiple lines
                    lines = [l for l in out.strip().split("\n") if l.strip()]
                    if lines:
                        return lines[-1].strip()
        except Exception:
            pass

    # Attempt 2: direct answer from the small model
    ans = env.small(
        task
        + "\n\nThink step by step briefly, then reply with ONLY the final answer "
        "on the last line, nothing else after it.",
        max_tokens=350,
    )
    ans = _clean(ans)

    # Attempt 3: verification if answer looks uncertain or too long
    if not ans or len(ans) > 200:
        ans2 = env.small(
            task + "\n\nReply with only the final answer on the last line.",
            max_tokens=350,
        )
        ans2 = _clean(ans2)
        if ans2 and len(ans2) <= 200:
            ans = ans2

    return ans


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

    # Also include correct ones for pattern recognition
    right = [r for r in report["results"] if r["correct"]][:3]
    rlines = []
    for r in right:
        rlines.append(
            "TASK: " + str(r["task"])
            + "\nEXPECTED: " + str(r["expected"])
        )
    rcases = "\n\n".join(rlines)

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
        + "\n\nTASKS YOU GOT WRONG:\n" + cases
        + "\n\nTASKS YOU GOT RIGHT (for reference):\n" + rcases
        + "\n\nIMPORTANT GUIDANCE:\n"
        "- solve() must use env.small (the weak model) for reasoning.\n"
        "- For arithmetic / logic / reversal / counting / conversion tasks, "
        "generate a small Python program and run it via env.python to get exact answers.\n"
        "- For commonsense / relation / word tasks, ask env.small directly.\n"
        "- Always clean the reply (strip code fences, labels, extra whitespace).\n"
        "- The weak model is bad at mental arithmetic - ALWAYS use code for math.\n"
        "- Return a plain string.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
