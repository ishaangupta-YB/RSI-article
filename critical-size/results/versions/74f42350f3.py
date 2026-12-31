
"""Version 2: improved solve() with better prompting and verification."""

FENCE = "`" * 3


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
    # Strip leading labels
    for label in ("answer:", "final answer:", "final:", "result:", "the answer is:"):
        if t.lower().startswith(label):
            t = t[len(label):].strip()
    # Strip surrounding quotes
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1]
    return t.strip()


def extract_code(reply):
    """Extract a python code block from a reply, or None."""
    if not reply:
        return None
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

    # Detect task types and choose strategy
    computational_hints = [
        "how many", "count", "total", "sum", "reverse", "minimum",
        "maximum", "probability", "calculate", "compute", "solve",
        "legs", "spell", "backward", "given a list", "comma-separated",
    ]
    looks_computational = sum(h in lowered for h in computational_hints) >= 2

    # Strategy 1: For computational tasks, generate and run a Python program
    if looks_computational:
        prog_prompt = (
            "Write a short Python program that computes the answer to this task. "
            "The program should print ONLY the final answer, nothing else.\n\n"
            "Task:\n" + task + "\n\n"
            "Reply with only Python code in a ```python block."
        )
        try:
            prog_reply = env.small(prog_prompt, max_tokens=400)
            code = extract_code(prog_reply)
            if code:
                out = _try_python(env, code)
                if out and out.strip() and len(out.strip()) < 500:
                    return out.strip()
        except Exception:
            pass

    # Strategy 2: Direct answer from small model
    ans = env.small(
        task + "\n\nReply with ONLY the final answer, no explanation.",
        max_tokens=350,
    )
    ans = _clean(ans)

    # Strategy 3: If answer looks bad, try again with different prompt
    if not ans or len(ans) > 200:
        ans2 = env.small(
            task + "\n\nWhat is the answer? Reply with just the answer.",
            max_tokens=350,
        )
        ans2 = _clean(ans2)
        if ans2 and len(ans2) <= 200:
            ans = ans2

    return ans


def extract(reply):
    """Find the file in a reply."""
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


def improve(source, report, env):
    """Write a better version of this file."""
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
        "The next version will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nIMPORTANT GUIDANCE:\n"
        "- solve() must use env.small for reasoning, but may use env.python to verify or compute.\n"
        "- For arithmetic/logic/reversal/counting tasks, prefer generating a small Python program.\n"
        "- For commonsense/word tasks, ask env.small directly with ONLY the final answer.\n"
        "- Always clean the reply (strip code fences, labels, whitespace).\n"
        "- Return a plain string.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
