
"""Version 3: Smarter strategy selection, robust extraction, better prompts."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_code(reply):
    """Extract python code from a reply."""
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    elif FENCE in reply:
        code = reply.split(FENCE, 1)[1].split(FENCE, 1)[0]
    else:
        # Try to find code-like content
        code = reply
        # Remove any leading/trailing explanation
        lines = code.splitlines()
        # Find first line that looks like code
        start = 0
        for i, l in enumerate(lines):
            stripped = l.strip()
            if stripped.startswith(("import ", "def ", "print(", "for ", "if ", "class ", "#", "with ")):
                start = i
                break
        code = "\n".join(lines[start:])
    return code.strip()


def _try_python(task, env, prompt_style=0):
    """Ask the small model for a Python program, run it, return the result."""
    if prompt_style == 0:
        prompt = (
            "Write a complete Python program that solves this task and prints the answer.\n"
            "The program must print ONLY the final answer - no extra text, no labels, no explanations.\n"
            "Use only the standard library. Be careful with the logic.\n\n"
            "TASK:\n" + task + "\n\n"
            "Reply with one " + FENCE + "python code block containing the complete program."
        )
    else:
        prompt = (
            "TASK: " + task + "\n\n"
            "Write a Python program to solve this. Print the answer only.\n"
            FENCE + "python\n"
        )
    try:
        reply = env.small(prompt, max_tokens=350)
    except Exception:
        return None

    code = _extract_code(reply)
    if not code:
        return None
    if "def solve" in code and "def improve" in code:
        return None  # It wrote an agent file, not a solver

    try:
        res = env.python(code, "")
    except Exception:
        return None

    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()

    if err and not out:
        return None

    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    return None


def _direct_answer(task, env):
    """Ask the small model directly for the final answer."""
    prompt = (
        task + "\n\n"
        "Think step by step. Then on the very last line, write ONLY the final answer.\n"
        "The final answer should be just the answer itself - no 'Answer:', no explanation."
    )
    try:
        reply = (env.small(prompt, max_tokens=350) or "").strip()
    except Exception:
        return ""
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if not lines:
        return ""
    # The last line is the answer
    ans = lines[-1]
    # Strip common prefixes
    for prefix in ("Answer:", "answer:", "The answer is", "Final answer:", "answer is"):
        if ans.lower().startswith(prefix.lower()):
            ans = ans[len(prefix):].strip()
            break
    return ans


def _looks_computational(task):
    """Heuristic: does this task need computation?"""
    t = task.lower()
    keywords = [
        "count", "calculate", "probability", "sum", "product", "swap",
        "algorithm", "string", "binary", "list", "reverse", "sort",
        "decrypt", "encrypt", "cipher", "legs", "total", "many",
        "minimum", "maximum", "number of", "how many", "what is",
        "solve", "given", "return", "determine", "compute",
    ]
    return any(k in t for k in keywords)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Direct answer (often best for reasoning tasks)
    ans = _direct_answer(task, env)
    if ans and len(ans) < 500:
        return ans

    # Strategy 2: Python program (best for computational tasks)
    ans = _try_python(task, env, 0)
    if ans:
        return ans

    # Strategy 3: Python with different prompt
    ans = _try_python(task, env, 1)
    if ans:
        return ans

    return ans or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] +
        "\nEXPECTED: " + r["expected"] +
        "\nGOT: " + str(r["got"]) +
        (("\nERROR: " + str(r.get("error", ""))) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on unseen task types, so improve the general method.\n"
        "Keep both solve() and improve() functions with their arguments.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
