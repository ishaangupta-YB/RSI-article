
"""Version 1, self-improved. Focus: use small model to write Python code for computation, then execute it."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply. Try fenced blocks first, then the whole reply."""
    # Try fenced code blocks
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        blocks = []
        for p in parts[1:]:
            # Remove trailing fence
            if FENCE in p:
                b = p.split(FENCE, 1)[0]
            else:
                b = p
            blocks.append(b.strip())
        # Also try the whole thing between first ```python and last ```
        if FENCE + "python" in reply:
            idx = reply.index(FENCE + "python") + len(FENCE + "python")
            if FENCE in reply[idx:]:
                end_idx = reply[idx:].index(FENCE)
                whole = reply[idx:idx + end_idx].strip()
                if whole:
                    blocks.insert(0, whole)
        for b in blocks:
            try:
                compile(b, "code.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
        return blocks[0] if blocks else None
    
    # No fence, try to find a code-like section
    # Look for lines that look like Python
    lines = reply.strip().split('\n')
    code_lines = []
    in_code = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(('print(', 'import ', 'from ', 'def ', 'class ', 'x =', 'y =', 'z =', 'result', 'answer', 'return')):
            in_code = True
        if in_code:
            code_lines.append(line)
    if code_lines:
        code = '\n'.join(code_lines)
        try:
            compile(code, "code.py", "exec")
            return code
        except (SyntaxError, ValueError):
            pass
    
    return reply.strip()


def solve(task, env):
    """Answer one task. Use small model to write Python, then execute it."""
    # First, try to get the small model to write Python code that solves the task
    prompt = (
        "You are a helpful assistant that solves tasks by writing Python code.\n"
        "Given the task below, write a short Python program that computes the answer and prints ONLY the final answer (no extra text).\n"
        "The program should be self-contained and use only the standard library.\n"
        "If the task is a simple question that can be answered directly without computation, just print the answer.\n\n"
        "Task: " + task + "\n\n"
        "Write the Python code:"
    )
    
    code = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(code)
    
    # Execute the code
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")
        if stdout and not stderr:
            # Return just the last line of stdout as the answer
            lines = stdout.split('\n')
            answer = lines[-1].strip()
            if answer:
                return answer
        elif stdout:
            # Even with stderr, try to use stdout
            lines = stdout.split('\n')
            answer = lines[-1].strip()
            if answer:
                return answer
    except Exception:
        pass
    
    # Fallback: ask the small model directly for the answer
    direct = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=100)
    return direct.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "KEY INSIGHT: The small model is bad at mental math but decent at writing Python. "
        "So solve() should ask the small model to write Python code that computes the answer, then execute that code with env.python().\n"
        "Make sure the Python code prints ONLY the final answer.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    return extract_code(reply)
