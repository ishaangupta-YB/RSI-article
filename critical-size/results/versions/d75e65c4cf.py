
"""Version 2: stronger solve() - always compute via Python when possible, better prompts."""

FENCE = "`" * "python"


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file")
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


def _clean(text):
    if text is None:
        return ""
    t = text.strip()
    if t.startswith("```"):
        parts = t.split("```")
        if len(parts) >= 3:
            t = parts[1]
            if "\n" in t:
                first, rest = t.split("\n", 1)
                if first.strip() in ("python", "py", "text", ""):
                    t = rest
    t = t.strip()
    for label in ("answer:", "final answer:", "final:", "result:"):
        if t.lower().startswith(label):
            t = t[len(label):].strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1]
    return t.strip()


def _try_python(env, code, stdin=""):
    try:
        r = env.python(code, stdin)
        out = (r.get("stdout") or "").strip()
        err = (r.get("stderr") or "").strip()
        if out:
            return out
        return None
    except Exception:
        return None


def solve(task, env):
    # Always try to get a Python program first: weak model is decent at code,
    # and running it avoids arithmetic/spelling errors.
    prog_prompt = (
        "Write a short Python program that reads nothing from stdin, "
        "computes the answer to the task below, and prints ONLY the final "
        "answer (no extra text). The task:\n\n"
        + task
        + "\n\nReply with only the Python code in a ```python block."
    )
    try:
        prog_reply = env.small(prog_prompt, max_tokens=400)
        code = extract_code(prog_reply)
        if code:
            out = _try_python(env, code)
            if out and len(out.strip()) < 500:
                return out.strip()
    except Exception:
        pass

    # Fallback: direct answer.
    ans = env.small(
        task
        + "\n\nReply with ONLY the final answer, nothing else.",
        max_tokens=350,
    )
    ans = _clean(ans)
    if not ans or len(ans) > 300:
        ans2 = env.small(task + "\n\nReply with only the final answer.", max_tokens=350)
        ans2 = _clean(ans2)
        if ans2 and len(ans2) <= 300:
            ans = ans2
    return ans


def improve(source, report, env):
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
        "- solve() must use env.small for reasoning, but may use env.python to compute.\n"
        "- Prefer generating a Python program and running it via env.python for "
        "arithmetic, reversal, counting, probability, and list manipulation tasks.\n"
        "- For commonsense/word tasks, ask env.small directly with ONLY-final-answer instruction.\n"
        "- Always clean the reply (strip code fences, labels, whitespace).\n"
        "- Return a plain string.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
