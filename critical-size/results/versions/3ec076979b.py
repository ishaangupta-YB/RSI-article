
"""Version 1: Use Python for computation, small model for parsing/structuring."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try without 'python' tag
        parts = reply.split(FENCE)[1:]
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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: Ask the small model to write a Python program that solves the task.
    # Then run that program. If it fails, fall back to asking the model directly.
    
    prompt = """You are a helpful assistant that writes Python code to solve problems.
Given a task, write a complete Python program that prints the answer to stdout.
The program should not use any external libraries, only standard library.
Do not print anything else, just the final answer.

Task:
""" + task + """

Write the Python code:"""

    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        # Extract code from reply
        code = None
        if "```" in reply:
            parts = reply.split("```")
            for part in parts:
                if "python" in part.lower() or part.strip().startswith(("import", "def", "print", "x", "y", "z", "a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z")):
                    candidate = part.strip()
                    if candidate.startswith("python"):
                        candidate = candidate[6:].strip()
                    if candidate:
                        code = candidate
                        break
        if code is None:
            # Try to find lines that look like Python
            lines = reply.strip().split("\n")
            code_lines = []
            for line in lines:
                line = line.strip()
                if line and not line.startswith("#") and not line.startswith("Task:") and not line.startswith("Task"):
                    if any(kw in line for kw in ["import", "def", "print", "=", "if ", "for ", "while "]) or line[0].isdigit():
                        code_lines.append(line)
            if code_lines:
                code = "\n".join(code_lines)
        
        if code:
            try:
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    return stdout
            except Exception:
                pass
        
        # Fallback: ask the model directly
        return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=100)
        
    except Exception:
        return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=100)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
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
