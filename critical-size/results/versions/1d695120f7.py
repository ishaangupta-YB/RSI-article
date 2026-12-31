
"""Version 1: Solve tasks by writing Python code, not by trusting the small model's arithmetic."""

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
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, ask the small model to write a Python program that solves the task.
    prompt = (
        "Write a Python program that prints the answer to this task. "
        "The program should only use the Python standard library. "
        "Print exactly the final answer and nothing else.\n\n"
        "Task: " + task
    )
    code = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract the code from the response
    code = code.strip()
    # Try to find code in the response
    if "```" in code:
        # Extract from code block
        parts = code.split("```")
        for i, part in enumerate(parts):
            if part.strip().startswith("python"):
                code = parts[i + 1] if i + 1 < len(parts) else ""
                break
            elif "import" in part or "def " in part or "print(" in part:
                code = part
                break
        else:
            # No clear code block, take the whole thing
            pass
    
    # Clean up the code
    lines = []
    for line in code.strip().split("\n"):
        line = line.strip()
        if line and not line.startswith("#") and not line.startswith("```"):
            lines.append(line)
    code = "\n".join(lines)
    
    # Try to run the code
    if code:
        result = env.python(code)
        if "stdout" in result and result["stdout"].strip():
            answer = result["stdout"].strip()
            # Verify the answer looks reasonable
            if answer:
                return answer
    
    # Fallback: ask the small model directly
    return env.small(task + "\n\nReply with only the final answer.")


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
