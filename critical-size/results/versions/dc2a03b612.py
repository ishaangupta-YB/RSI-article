
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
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


def _try_python_solve(task, env):
    """Ask the small model to write a Python program that solves the task, run it, return the result."""
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer (no explanation, no extra text).\n"
        "The program must be self-contained and use only the standard library.\n"
        "Wrap your entire response in a ```python code block containing only the program.\n\n"
        "TASK:\n" + task + "\n\n"
        "Remember: print exactly one line that is the answer."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    # Extract code block
    code = None
    for block in reply.split("```"):
        if block.strip().startswith("python"):
            code = block.strip()[6:].strip()
            break
    if code is None:
        # Try without language tag
        for block in reply.split("```"):
            if block.strip() and "def " not in block and "import" in block or "print" in block:
                code = block.strip()
                break
    if code is None:
        return None
    try:
        result = env.python(code)
        if result.get("stdout") and not result.get("stderr"):
            return result["stdout"].strip()
        if result.get("stdout"):
            return result["stdout"].strip()
    except Exception:
        pass
    return None


def _direct_answer(task, env):
    """Ask the small model for a direct answer with careful formatting instructions."""
    prompt = (
        "Answer this task. Reply with ONLY the final answer, nothing else.\n"
        "Do not add explanations, labels, or punctuation unless part of the answer.\n"
        "Preserve the exact case of any words.\n\n"
        "TASK:\n" + task
    )
    return env.small(prompt, temperature=0.0, max_tokens=100).strip()


def _looks_computational(task):
    """Heuristic: does this task need computation rather than just language manipulation?"""
    t = task.lower()
    computational_keywords = [
        "how many", "calculate", "compute", "probability", "what is the",
        "minimum number", "maximum number", "sum of", "product of",
        "bits", "binary representation", "swap", "sort", "count",
        "how long", "what number", "evaluate", "simplify",
        "gcd", "lcm", "factorial", "prime", "modulo", "mod ",
        "probability of", "expected value", "average",
    ]
    for kw in computational_keywords:
        if kw in t:
            return True
    # Check if it involves numbers and math operations
    import re
    if re.search(r'\d+\s*[-+*/^%]\s*\d+', task):
        return True
    if re.search(r'\d{3,}', task):  # large numbers likely need computation
        return True
    return False


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, try the Python approach for computational tasks
    if _looks_computational(task):
        py_answer = _try_python_solve(task, env)
        if py_answer is not None and py_answer.strip():
            return py_answer.strip()
    
    # Fall back to direct answer
    return _direct_answer(task, env)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey improvements to consider:\n"
        "1. Use env.python() for any task involving arithmetic, counting, probability, or algorithms.\n"
        "2. For language tasks (reversing words, spelling, etc.), preserve exact case and use direct answer.\n"
        "3. The small model is bad at mental math but good at writing short Python programs.\n"
        "4. Always try the Python approach first for computational tasks.\n"
        "5. Make the _looks_computational heuristic more robust.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
