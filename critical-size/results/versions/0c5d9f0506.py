
"""Version 1: solve() detects computational tasks and answers them by running
a small-model-written Python program, falling back to a direct answer."""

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


def extract_code(reply):
    """Extract a Python program from a model reply."""
    if FENCE + "python" in reply:
        try:
            return reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
        except (IndexError, ValueError):
            pass
    stripped = reply.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`")
        if stripped.startswith("python"):
            stripped = stripped[len("python"):]
    try:
        compile(stripped, "prog.py", "exec")
        return stripped
    except (SyntaxError, ValueError):
        return None


COMPUTATIONAL_KEYWORDS = (
    "how many", "count", "calculate", "compute", "convert", "sum", "product",
    "difference", "total", "cost", "money", "price", "minimum", "maximum",
    "smallest", "largest", "swap", "swaps", "base", "binary", "hexadecimal",
    "probability", "percent", "average", "mean", "modulo", "remainder",
    "equation", "solve for", "bits", "digit", "number of", "how much",
    "distance", "speed", "area", "volume", "perimeter", "ratio", "fraction",
    "arithmetic", "evaluate", "simplify", "factorial", "prime", "fibonacci",
    "sort", "reverse", "palindrome", "anagram", "permutation", "combination",
    "gcd", "lcm", "median", "swapped", "alternating", "missing", "left", "remain",
)


def looks_computational(task):
    """Heuristic: does this task look like it needs computation over language knowledge?"""
    has_digit = any(c.isdigit() for c in task)
    lowered = task.lower()
    if not has_digit:
        return False
    if any(k in lowered for k in COMPUTATIONAL_KEYWORDS):
        return True
    if any(sym in task for sym in ("+", "-", "*", "/", "=", "^", "%")):
        return True
    return False


def program_prompt(task):
    return (
        "Write a complete Python 3 program (standard library only, no input()) that "
        "computes the answer to the task below and prints exactly the final answer as "
        "its only output: just the value itself, with no units, no labels, no words, "
        "and no explanation.\n\n"
        "TASK: " + task + "\n\n"
        "Think about the task carefully, then reply with the program in one "
        + FENCE + "python code block."
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    if looks_computational(task):
        reply = env.small(program_prompt(task), max_tokens=400)
        code = extract_code(reply)
        if code:
            run = env.python(code)
            out = (run.get("stdout") or "").strip()
            err = (run.get("stderr") or "").strip()
            if out and not err:
                answer = out.splitlines()[-1].strip().rstrip(".")
                if answer:
                    return answer
    # Fallback: direct answer from the small model.
    return env.small(task + "\n\nReply with only the final answer.").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The small model is unreliable at arithmetic but decent at writing short Python programs, so solve() should make it write a program and run it for computational tasks, and only answer directly otherwise.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
