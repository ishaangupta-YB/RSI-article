
"""Version 1, improved to use Python for computation and better task handling."""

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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, try to use Python to solve the task directly
    # Ask the small model to write a Python program that solves the task
    prompt = (
        "Write a short Python program that solves this task and prints only the final answer.\n"
        "Do not print any explanation, just the answer.\n"
        "Task: " + task
    )
    
    code_response = env.small(prompt, max_tokens=350)
    
    # Try to extract and run the Python code
    # Look for code blocks or just try to run the whole thing
    import re
    code_match = re.search(r'```(?:python)?\s*(.*?)```', code_response, re.DOTALL)
    if code_match:
        code = code_match.group(1).strip()
    else:
        # Try to find lines that look like Python code
        lines = code_response.strip().split('\n')
        # Filter out non-code lines
        code_lines = []
        for line in lines:
            line_stripped = line.strip()
            if line_stripped and not line_stripped.startswith('#') and not line_stripped.startswith('```'):
                code_lines.append(line_stripped)
        code = '\n'.join(code_lines)
    
    # Try to run the code
    result = env.python(code)
    stdout = result.get("stdout", "").strip()
    stderr = result.get("stderr", "")
    
    if stdout and not stderr:
        return stdout
    
    # If Python failed, try a different approach
    # Ask the small model to solve it directly with a more explicit prompt
    prompt2 = (
        "Solve this task step by step, then give only the final answer on the last line.\n"
        "Task: " + task + "\n\n"
        "Show your work, then end with: ANSWER: [your answer]"
    )
    
    response2 = env.small(prompt2, max_tokens=350)
    
    # Try to extract the answer
    lines = response2.strip().split('\n')
    for line in reversed(lines):
        if "ANSWER:" in line:
            answer = line.split("ANSWER:")[-1].strip()
            return answer
    
    # If no ANSWER: found, try to get the last non-empty line
    for line in reversed(lines):
        line_stripped = line.strip()
        if line_stripped and not line_stripped.startswith('#') and not line_stripped.startswith('```'):
            return line_stripped
    
    return response2.strip()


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
