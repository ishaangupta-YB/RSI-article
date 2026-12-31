
"""Version 1: Use small model to write Python code for computation tasks, with fallback to direct answer."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, handling various fence formats."""
    # Try to find code blocks
    import re
    # Look for ```python ... ``` blocks
    blocks = re.findall(r'```(?:python)?\s*\n(.*?)```', reply, re.DOTALL)
    for b in blocks:
        b = b.strip()
        if b:
            try:
                compile(b, "code.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    # Try the old method
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        for p in parts:
            b = p.split(FENCE, 1)[0].strip()
            if b:
                try:
                    compile(b, "code.py", "exec")
                    return b
                except (SyntaxError, ValueError):
                    continue
    # If no code found, return the whole reply stripped
    return reply.strip()


def solve(task, env):
    """Answer one task. Use small model to write Python code that computes the answer."""
    # First, try to get the small model to write Python code that solves the task
    prompt = (
        "You are a coding assistant. Write a short Python program that reads the following task, "
        "computes the answer, and prints ONLY the final answer (no explanation, no extra text).\n"
        "The program should use only standard library. Keep it under 50 lines.\n"
        "The task:\n" + task + "\n\n"
        "Write the Python code. Start with #!/usr/bin/env python3 if needed. "
        "The code should print exactly the answer."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    # Try to run the code
    result = env.python(code)
    stdout = result.get("stdout", "").strip()
    stderr = result.get("stderr", "")
    
    if stdout and not stderr:
        # Clean up the output - take the last non-empty line if multiple lines
        lines = [l.strip() for l in stdout.split("\n") if l.strip()]
        if lines:
            return lines[-1]
    
    # Fallback: ask small model directly for the answer
    direct_prompt = task + "\n\nReply with only the final answer, no explanation."
    answer = env.small(direct_prompt, temperature=0.0, max_tokens=100)
    answer = answer.strip()
    # Remove any leading/trailing quotes or extra text
    if answer.startswith('"') and answer.endswith('"'):
        answer = answer[1:-1]
    return answer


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
    return extract_code(env.big(prompt))
