
"""Version 2: Robust multi-strategy solver with better code generation, verification, and answer extraction."""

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


def get_code(reply):
    """Extract Python code from a model reply."""
    if "```python" in reply:
        return reply.split("```python")[1].split("```")[0]
    elif "```" in reply:
        return reply.split("```")[1].split("```")[0]
    return reply


def try_code(task, env):
    """Ask the small model to write a Python program, run it, and check output."""
    prompt = (
        "Write a Python program that solves this problem. "
        "The problem text will be provided on stdin.\n"
        "Read the entire stdin as a string, parse it, compute the answer, and print ONLY the final answer.\n\n"
        "Problem:\n" + task + "\n\n"
        "Reply with ONLY the Python code in a ```python block, no explanation."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        code = get_code(reply)
        result = env.python(code, stdin=task)
        out = result["stdout"].strip()
        if out:
            lines = [l for l in out.split("\n") if l.strip()]
            if lines:
                return lines[-1].strip()
    except Exception:
        pass
    return None


def structured_answer(task, env):
    """Ask the small model with a structured reasoning prompt."""
    prompt = (
        "Problem: " + task + "\n\n"
        "Think step by step, then give ONLY the final answer on the last line.\n"
        "Format:\n"
        "Reasoning: <brief steps>\n"
        "Answer: <final answer>"
    )
    try:
        reply = env.small(prompt, max_tokens=350)
        for line in reversed(reply.strip().split("\n")):
            if line.strip().lower().startswith("answer:"):
                return line.strip()[7:].strip()
        lines = [l for l in reply.strip().split("\n") if l.strip()]
        if lines:
            return lines[-1].strip()
    except Exception:
        pass
    return None


def direct_answer(task, env):
    """Simple direct question to the small model."""
    try:
        return env.small(task + "\n\nReply with only the final answer.", max_tokens=350).strip()
    except Exception:
        return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Try code execution for computational tasks
    computational_keywords = [
        "swap", "count", "calculate", "sum", "total", "minimum", "maximum",
        "binary string", "legs", "how many", "number of", "integer",
        "sequence", "array", "list of", "given a", "string", "return the",
        "hex", "decrypt", "caesar", "backward", "spell", "odds", "probability",
        "dice", "bits", "representation", "solve this problem"
    ]
    is_computational = any(kw in task.lower() for kw in computational_keywords)

    if is_computational:
        ans = try_code(task, env)
        if ans:
            return ans

    # Strategy 2: Structured reasoning
    ans = structured_answer(task, env)
    if ans:
        return ans

    # Strategy 3: Direct answer
    ans = direct_answer(task, env)
    if ans:
        return ans

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) +
        ("\nERROR: " + str(r["error"]) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nHISTORY:\n" + str(report.get("history", "")) +
        "\n\nKEY INSIGHTS:\n"
        "- The small model is unreliable at mental arithmetic and spelling\n"
        "- Use env.python() to compute answers programmatically whenever possible\n"
        "- For logic/word problems, use structured Chain-of-Thought prompting\n"
        "- Try multiple strategies and pick the best answer\n"
        "- Ask the small model to WRITE code that solves the problem, then execute it\n"
        "- For string manipulation tasks (reverse, caesar cipher), ask the small model to write code\n"
        "- For arithmetic tasks, ALWAYS use code execution\n"
        "- For logic puzzles, use structured reasoning with explicit steps\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
