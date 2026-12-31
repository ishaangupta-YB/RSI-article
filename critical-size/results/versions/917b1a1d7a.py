
"""Version 2: More robust code extraction and direct computation for math tasks."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, handling various formats."""
    # Try to find code blocks
    if "```python" in reply:
        parts = reply.split("```python")
        for part in parts[1:]:
            if "```" in part:
                code = part.split("```")[0].strip()
                if code:
                    return code
    elif "```" in reply:
        parts = reply.split("```")
        for i in range(1, len(parts), 2):
            code = parts[i].strip()
            if code and any(kw in code for kw in ["import", "def", "print", "=", "if ", "for ", "while "]):
                return code
    
    # If no code block, try to find lines that look like Python
    lines = reply.strip().split("\n")
    code_lines = []
    in_code = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code or (stripped and not stripped.startswith("#") and not stripped.startswith("Task") and not stripped.startswith("Reply")):
            if any(kw in stripped for kw in ["import", "def", "print", "=", "if ", "for ", "while ", "return"]):
                code_lines.append(stripped)
    
    if code_lines:
        return "\n".join(code_lines)
    
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy: Ask the small model to write a Python program that solves the task.
    # Then run that program. If it fails, fall back to asking the model directly.
    
    prompt = """You are a helpful assistant that writes Python code to solve problems.
Given a task, write a complete Python program that prints ONLY the final answer to stdout.
The program should not use any external libraries, only standard library.
Do not print anything else, just the final answer on a single line.

Task:
""" + task + """

Write the Python code:"""

    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
        
        if code:
            try:
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    return stdout
            except Exception:
                pass
        
        # Fallback: ask the model directly for the answer
        fallback_prompt = task + "\n\nReply with ONLY the final answer, no explanation."
        return env.small(fallback_prompt, temperature=0.0, max_tokens=100)
        
    except Exception:
        fallback_prompt = task + "\n\nReply with ONLY the final answer, no explanation."
        return env.small(fallback_prompt, temperature=0.0, max_tokens=100)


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
    
    reply = env.big(prompt)
    
    # Extract the new source code
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")
        for part in parts[1:]:
            if FENCE in part:
                new_source = part.split(FENCE)[0].strip()
                if "def solve" in new_source and "def improve" in new_source:
                    return new_source
    
    # Fallback: try to find any code block
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            candidate = parts[i].strip()
            if "def solve" in candidate and "def improve" in candidate:
                return candidate
    
    # If all else fails, return the current source
    return source
