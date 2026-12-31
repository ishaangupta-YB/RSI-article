
"""Version 2: Multi-strategy with robust code execution, string ops, and better extraction."""

FENCE = "`" * 3


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def run_code(code, stdin, env):
    try:
        r = env.python(code, stdin=stdin)
        out = r.get("stdout", "").strip()
        err = r.get("stderr", "").strip()
        if out:
            lines = [l for l in out.split("\n") if l.strip()]
            return lines[-1].strip() if lines else None
    except Exception:
        pass
    return None


def try_code(task, env):
    """Ask small model to write code, run it with task as stdin."""
    prompt = (
        "Write a complete Python program that reads a problem from stdin and prints ONLY the final answer.\n"
        "Problem:\n" + task + "\n\n"
        "The program must:\n"
        "- Read all of stdin\n"
        "- Compute the answer\n"
        "- Print ONLY the answer, no extra text\n\n"
        "Reply with ONLY Python code in a ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0]
        elif "```" in reply:
            code = reply.split("```")[1].split("```")[0]
        else:
            code = reply
        ans = run_code(code, task, env)
        if ans: return ans
    except Exception:
        pass
    return None


def structured_answer(task, env):
    prompt = (
        "Problem:\n" + task + "\n\n"
        "Think step by step. Then give ONLY the final answer.\n"
        "Format:\n"
        "Reasoning: <steps>\n"
        "Answer: <final>"
    )
    try:
        reply = env.small(prompt, max_tokens=350)
        for line in reversed(reply.strip().split("\n")):
            s = line.strip()
            if s.lower().startswith("answer:"):
                return s[7:].strip()
        lines = [l for l in reply.strip().split("\n") if l.strip()]
        if lines: return lines[-1].strip()
    except Exception:
        pass
    return None


def direct_answer(task, env):
    try:
        return env.small(task + "\n\nReply with only the final answer.", max_tokens=350).strip()
    except Exception:
        return None


def solve(task, env):
    t = task.lower()

    # String reversal tasks - handle directly
    if "backward" in t or "reverse" in t:
        # Try code first
        ans = try_code(task, env)
        if ans: return ans
        ans = structured_answer(task, env)
        if ans: return ans

    # Hex/arithmetic - definitely need code
    if "0x" in t or "hex" in t or "<<" in t or ">>" in t:
        ans = try_code(task, env)
        if ans: return ans

    # Counting/computational
    if any(kw in t for kw in ["how many", "count", "total", "sum", "legs", "odds", "probability", "swaps"]):
        ans = try_code(task, env)
        if ans: return ans

    # General: try code first, then structured, then direct
    ans = try_code(task, env)
    if ans: return ans

    ans = structured_answer(task, env)
    if ans: return ans

    ans = direct_answer(task, env)
    if ans: return ans

    return ""


def improve(source, report, env):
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
        "- Handle string manipulation tasks (reverse, etc) carefully\n"
        "- For hex tasks, ensure proper 0x prefix formatting\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
