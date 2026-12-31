
"""Version 1: Improved with Python execution for computable tasks."""

FENCE = "`" * "python"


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


def is_computable(task):
    """Detect tasks that can be solved with Python execution."""
    t = task.lower()
    # Arithmetic, hex, binary, string reversal, counting
    patterns = [
        "how many", "binary", "hex", "decimal", "bits", "1 bits", "0 bits",
        "reverse", "backward", "spell", "palindrome",
        "calculate", "compute", "solve", "what is", "result",
        "+", "-", "*", "/", "%", "0x", "<<", ">>",
        "bits in", "representation", "value of",
        "sum of", "product", "factorial", "power",
    ]
    return any(p in t for p in patterns)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Try Python execution for computable tasks
    if is_computable(task):
        try:
            # Ask small model to write Python code
            code_prompt = task + "\n\nWrite a Python 3 program that prints ONLY the final answer (no extra text). Use print() to output the answer."
            code = env.small(code_prompt, max_tokens=400)
            # Extract code from reply
            if "```python" in code:
                code = code.split("```python")[1].split("```")[0]
            elif "```" in code:
                code = code.split("```")[1].split("```")[0]
            # Run it
            result = env.python(code, stdin="")
            if result["stdout"].strip():
                return result["stdout"].strip().split("\n")[0]
        except Exception:
            pass
    
    # Strategy 2: Ask small model directly with better prompting
    prompt = task + "\n\nThink step by step, then reply with ONLY the final answer (no explanation, no units unless asked)."
    return env.small(prompt, max_tokens=350).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r.get("got") or "") + "\nERROR: " + (r.get("error") or "none")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
