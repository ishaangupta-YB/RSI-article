
"""Version 2: Reason-first with small model; use code execution as a tool with verification."""

FENCE = "`" * 3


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


def extract_code(reply):
    """Extract a runnable code snippet from a reply."""
    for tag in ("python", "py"):
        parts = reply.split(FENCE + tag)[1:]
        if not parts:
            continue
        for p in parts:
            b = p.split(FENCE, 1)[0].strip()
            if not b:
                continue
            try:
                compile(b, "<snippet>", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    # fallback: try any fenced block
    parts = reply.split(FENCE)[1:]
    for p in parts:
        b = p.split("\n", 1)[1] if "\n" in p else p
        try:
            compile(b, "<snippet>", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    # try whole reply as code
    r = reply.strip()
    try:
        compile(r, "<snippet>", "exec")
        return r
    except (SyntaxError, ValueError):
        pass
    return None


def run_code(code, env, stdin=""):
    """Run code, return stdout (stripped) or None on failure."""
    try:
        res = env.python(code, stdin=stdin)
        out = res.get("stdout", "")
        err = res.get("stderr", "")
        if err.strip() and not out.strip():
            return None
        return out.strip()
    except Exception:
        return None


def last_line(out):
    """Get the last non-empty line of output."""
    lines = [l.strip() for l in out.split("\n") if l.strip()]
    return lines[-1] if lines else ""


def is_code_task(task):
    """Heuristic: does this look like it needs computation?"""
    indicators = [
        "calculate", "compute", "how many", "what is the", "probability",
        "sum", "count", "reverse", "string", "list", "number", "swap",
        "minimum", "maximum", "total", "algorithm", "return", "given a",
        "binary", "solve the following", "flip", "coin", "dice",
    ]
    t = task.lower()
    return any(ind in t for ind in indicators)


def solve(task, env):
    """Answer one task using reasoning and/or code execution."""
    task = task.strip()

    # Strategy 1: Direct reasoning for non-computational tasks
    # (relationships, logic puzzles, word problems that need understanding)
    prompt1 = (
        task
        + "\n\nThink step by step, then give ONLY the final answer on the last line. "
        + "The last line must be just the answer with no extra words."
    )
    reply1 = env.small(prompt1, max_tokens=400)
    if reply1:
        lines = [l.strip() for l in reply1.strip().split("\n") if l.strip()]
        if lines:
            candidate = lines[-1]
            # Clean up common artifacts
            candidate = candidate.strip('"').strip("'").strip()
            if candidate and len(candidate) < 300:
                # Check if it doesn't look like code/prose
                if not candidate.startswith(("def ", "import ", "print(", "#")):
                    return candidate

    # Strategy 2: Code execution
    prompt2 = (
        task
        + "\n\nWrite a complete Python 3 program that computes and prints ONLY the final answer. "
        + "No input, all values hard-coded. Print just the answer, nothing else. "
        + "Standard library only."
    )
    reply2 = env.small(prompt2, max_tokens=400)
    code2 = extract_code(reply2)
    if code2:
        out = run_code(code2, env)
        if out:
            ans = last_line(out)
            if ans:
                return ans

    # Strategy 3: Another direct attempt with different phrasing
    prompt3 = (
        task
        + "\n\nWhat is the answer? Reply with only the answer, nothing else."
    )
    reply3 = env.small(prompt3, max_tokens=400)
    if reply3:
        lines = [l.strip() for l in reply3.strip().split("\n") if l.strip()]
        if lines:
            ans = lines[-1].strip('"').strip("'").strip()
            if ans:
                return ans

    # Fallback
    return reply1.strip() if reply1 else ""


def improve(source, report, env):
    """Write a better version. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:8]
    cases = "\n\n".join(
        "TASK: " + r["task"]
        + "\nEXPECTED: " + str(r["expected"])
        + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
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
