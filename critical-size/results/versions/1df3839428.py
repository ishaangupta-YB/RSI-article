
"""Version 2: Better prompting, smarter Python use, answer extraction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply."""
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


def looks_computational(task):
    """Heuristic: does this task need computation?"""
    t = task.lower()
    keywords = [
        "0x", "hex", "binary", "sum", "product", "multiply", "divide",
        "calculate", "compute", "factorial", "fibonacci", "prime",
        "convert", "decimal", "bit", "xor", "and ", "or ", "modulo",
        "power", "square", "cube", "root", "log", "gcd", "lcm",
        "arithmetic", "equation", "solve for", "how many", "count",
        "length of", "number of", "total", "average", "mean",
        "probability", "percent", "ratio", "digit",
    ]
    return any(k in t for k in keywords)


def try_python_answer(task, env):
    """Generate and run Python code to solve."""
    prompt = (
        "Write a Python 3 program that computes the answer to this task and prints it.\n"
        "Print ONLY the answer string, nothing else. No input needed - hardcode everything.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with just the Python code in a ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        if not parts:
            return None
        code = parts[0].split(FENCE, 1)[0]
        result = env.python(code)
        out = result.get("stdout", "").strip()
        if not out:
            return None
        lines = [l for l in out.splitlines() if l.strip()]
        return lines[-1].strip() if lines else None
    except Exception:
        return None


def direct_answer(task, env):
    """Ask the small model directly with strong instructions."""
    prompt = (
        task.strip() + "\n\n"
        "IMPORTANT: Give ONLY the final answer. No explanation, no reasoning, "
        "no restating the question. Just the answer itself on its own.\n"
        "Answer:"
    )
    reply = env.small(prompt, temperature=0.3, max_tokens=350)
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if not lines:
        return reply.strip()
    # Filter out lines that look like echoes of the question
    ans = lines[-1]
    # If last line seems like a restatement, try earlier lines
    for line in reversed(lines):
        if len(line) < 300 and not line.lower().startswith(("task", "question", "the answer")):
            ans = line
            break
    return ans


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Python for computational tasks
    if looks_computational(task):
        py_answer = try_python_answer(task, env)
        if py_answer and 0 < len(py_answer) < 500:
            return py_answer

    # Strategy 2: Direct answer
    ans = direct_answer(task, env)
    if ans:
        return ans

    # Strategy 3: Fallback to Python even if not obviously computational
    py_answer = try_python_answer(task, env)
    if py_answer and 0 < len(py_answer) < 500:
        return py_answer

    return ans or task.strip()


def improve(source, report, env):
    """Write a better version. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"]
        + "\nEXPECTED: " + str(r["expected"])
        + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
