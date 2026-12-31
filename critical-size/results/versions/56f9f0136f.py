
"""Version 1: A more robust self-improving agent."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try without the language tag
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    if blocks:
        return blocks[0]
    raise ValueError("no file in the reply")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, try to have the small model write a Python program to solve the task.
    # This is more reliable for arithmetic, counting, and algorithmic tasks.
    prompt = (
        "You are a helpful assistant that writes short Python programs to solve problems.\n"
        "Write a Python program that reads the problem and prints the answer.\n"
        "The program should not read from stdin; all data is in the problem statement.\n"
        "Print only the final answer, no extra text.\n\n"
        "Problem:\n" + task
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract Python code from the reply
    code = None
    # Try to find code in markdown blocks
    if "```" in reply:
        parts = reply.split("```")
        for i, part in enumerate(parts):
            if part.strip().startswith("python"):
                if i + 1 < len(parts):
                    code = parts[i + 1].strip()
                    break
            elif part.strip() and not part.strip().startswith("python"):
                # Check if it looks like Python code
                if any(kw in part for kw in ["print(", "def ", "import ", "for ", "if "]):
                    code = part.strip()
                    break
    
    if code is None:
        # If no code block found, try to extract code-like content
        lines = reply.split("\n")
        code_lines = []
        in_code = False
        for line in lines:
            if "```" in line:
                in_code = not in_code
                continue
            if in_code or (any(kw in line for kw in ["print(", "def ", "import "])):
                code_lines.append(line)
        if code_lines:
            code = "\n".join(code_lines)
    
    if code:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "")
            if stdout and not stderr:
                return stdout
            elif stdout:
                # There was an error, but there's some output
                # Try to extract the last line or a number
                lines = stdout.split("\n")
                if lines:
                    return lines[-1].strip()
        except Exception:
            pass
    
    # Fallback: ask the small model directly for the answer
    direct_prompt = task + "\n\nReply with only the final answer. No explanation."
    answer = env.small(direct_prompt, temperature=0.0, max_tokens=100)
    return answer.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "IMPORTANT PRINCIPLES:\n"
        "1. For any task involving computation, counting, arithmetic, or algorithmic logic, "
        "have the small model write a Python program and run it with env.python(). "
        "The small model is bad at mental math but decent at writing short Python code.\n"
        "2. For simple tasks (reversing a string, etc.), the small model can answer directly, "
        "but prefer writing a one-line Python program when possible.\n"
        "3. Always extract code from the small model's reply carefully.\n"
        "4. If the Python program fails, fall back to asking the small model directly.\n"
        "5. Keep solve() efficient: at most 3 small model calls, at most 6 python runs.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt, temperature=0.7)
    return extract(reply)
