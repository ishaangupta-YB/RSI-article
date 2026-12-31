
"""Version 2: Multi-strategy solver with verification and better extraction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def _blocks(reply):
    """Extract all code blocks from a reply."""
    result = []
    for tag in ("python", "py"):
        parts = reply.split(FENCE + tag)[1:]
        for p in parts:
            b = p.split(FENCE, 1)[0]
            if b.strip():
                result.append(b)
    # unlabeled blocks
    parts = reply.split(FENCE)[1:]
    for p in parts:
        if p.startswith("python") or p.startswith("py"):
            continue
        b = p.split("\n", 1)[1] if "\n" in p else p
        if b.strip() and not b.strip().startswith("python"):
            result.append(b)
    return result


def _try_compile(code):
    try:
        compile(code, "<snippet>", "exec")
        return True
    except (SyntaxError, ValueError):
        return False


def extract_code(reply):
    """Extract runnable code, trying blocks in order of preference."""
    candidates = _blocks(reply)
    # Also try stripping prose
    for b in list(candidates):
        lines = b.split("\n")
        code_lines = []
        started = False
        for l in lines:
            stripped = l.strip()
            if not started and (stripped.startswith(("import ", "from ", "def ", "class ", "#", "print(", "print (", "[", "{", "(", '"', "'", "for ", "if ", "while ", "x=", "result", "ans", "output")) or "=" in stripped or "(" in stripped):
                started = True
            if started:
                code_lines.append(l)
        if code_lines:
            candidates.append("\n".join(code_lines))
    for b in candidates:
        if _try_compile(b):
            return b
    return None


def run_code(code, env, stdin=""):
    """Run code, return (stdout, stderr)."""
    try:
        res = env.python(code, stdin=stdin)
        return res.get("stdout", ""), res.get("stderr", "")
    except Exception as e:
        return "", str(e)


def _clean_answer(out):
    """Extract the answer from stdout."""
    lines = [l.strip() for l in out.split("\n") if l.strip()]
    if not lines:
        return None
    return lines[-1]


def _is_suspicious(ans, task):
    """Heuristic: is this answer suspiciously wrong?"""
    if ans is None:
        return True
    if ans in ("0", "0.0", "None", "Error", ""):
        # 0 might be valid but often indicates failure
        return True
    return False


def solve(task, env):
    """Answer one task using multiple strategies."""
    task = task.strip()
    answers = []

    # Strategy 1: Code with error feedback loop
    prompt = (
        task
        + "\n\nWrite a complete Python 3 program that prints ONLY the final answer to stdout. "
        + "No input, no extra text, just print(answer). Standard library only."
    )
    reply = env.small(prompt, max_tokens=400)
    code = extract_code(reply)
    if code:
        out, err = run_code(code, env)
        ans = _clean_answer(out)
        if ans and not err.strip():
            answers.append(ans)
        elif err.strip():
            # Retry with error feedback
            prompt2 = (
                task
                + "\n\nYour previous code had this error:\n" + err[:300]
                + "\n\nFix it. Write a complete Python 3 program that prints ONLY the final answer."
            )
            reply2 = env.small(prompt2, max_tokens=400)
            code2 = extract_code(reply2)
            if code2:
                out2, err2 = run_code(code2, env)
                ans2 = _clean_answer(out2)
                if ans2 and not err2.strip():
                    answers.append(ans2)

    # Strategy 2: Direct answer from model (good for simple tasks like string reversal)
    if not answers or _is_suspicious(answers[0], task):
        reply3 = env.small(task + "\n\nReply with ONLY the final answer, nothing else.", max_tokens=400)
        direct = reply3.strip()
        if direct and "\n" not in direct and len(direct) < 300:
            answers.append(direct)

    # Return the best answer
    if answers:
        # Prefer non-suspicious answers
        for a in answers:
            if not _is_suspicious(a, task):
                return a
        return answers[0]
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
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
